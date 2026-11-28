#!/usr/bin/env python3
"""
Flexi-Kristalldrache (Print-in-Place) - Blender/bpy Generator
=============================================================
Erzeugt einen komplett beweglichen Drachen (Schwanz, Ruecken, Hals, 4 Beine,
Kiefer) als Print-in-Place-Modell fuer ein 400x400 mm Druckbett
(Anycubic Kobra Max), 0,4er Duese, 0,2 mm Schichthoehe.

Aufruf:   python3 -I dragon.py            (volle Version mit Booleans)
          FAST=1 python3 -I dragon.py     (Schnelltest ohne Booleans)
Umgebungsvariablen: N_TAIL, PSI, RB0, CL, OUT, FAST, RENDER
"""
import os, sys, math, time, json, struct
import numpy as np
import bpy, bmesh
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from scipy.spatial import ConvexHull

# ----------------------------------------------------------------- Parameter
OUT = os.environ.get('OUT', os.path.dirname(os.path.abspath(__file__)))
FAST = os.environ.get('FAST', '0') == '1'
RENDER = os.environ.get('RENDER', '1') == '1'
RB0 = float(os.environ.get('RB0', 10.8))      # Kugelradius Hauptkoerper (mm)
CL = float(os.environ.get('CL', 0.40))       # Spiel Kugel/Pfanne (mm)
WALL = 2.8                                   # Wandstaerke um die Pfanne
N_TAIL = int(os.environ.get('N_TAIL', 8))   # Segmente Schwanz (ohne Spitze)
N_BODY = 4
N_NECK = 4
PSI = math.radians(float(os.environ.get('PSI', 35)))  # Beine nach hinten gewinkelt
BED = float(os.environ.get('BED', 392))      # nutzbare Bettkante (mm)
NR = 40                                      # Umfangsaufloesung Drehteile
GROUND_K = 0.92                              # Achshoehe = K * Aussenradius

T0 = time.time()
def log(*a):
    print('[%6.1fs]' % (time.time() - T0), *a, flush=True)

# ------------------------------------------------------------- Mathe-Helfer
def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)

def mat4(O, heading=0.0, beta=0.0):
    M = Matrix.Translation(Vector(O)) @ Matrix.Rotation(heading, 4, 'Z') @ Matrix.Rotation(-beta, 4, 'Y')
    return np.array(M)

def tf(V, M):
    return V @ M[:3, :3].T + M[:3, 3]

def tri(F):
    out = []
    for f in F:
        for k in range(1, len(f) - 1):
            out.append((f[0], f[k], f[k + 1]))
    return np.array(out, dtype=np.int64)

def join(meshes):
    Vs, Fs, off = [], [], 0
    for V, F in meshes:
        Vs.append(np.asarray(V, float))
        Fs.extend([[i + off for i in f] for f in F])
        off += len(V)
    return np.vstack(Vs), Fs

def hull_mesh(pts):
    pts = np.asarray(pts, float)
    h = ConvexHull(pts)
    idx = np.unique(h.simplices)
    remap = {int(o): i for i, o in enumerate(idx)}
    F = [[remap[int(a)] for a in s] for s in h.simplices]
    return pts[idx], F

def spike(anchor, d, hw, hl, h, depth=1.2, xref=(1, 0, 0)):
    """Kristallspitze: Prisma (eingebettet) + Pyramide."""
    anchor = np.asarray(anchor, float)
    d = unit(d)
    xr = np.asarray(xref, float)
    xr = unit(xr - d * np.dot(xr, d))
    yr = np.cross(d, xr)
    pts = []
    for z in (-depth, 0.0):
        for sx, sy in ((1, 1), (1, -1), (-1, -1), (-1, 1)):
            pts.append(anchor + z * d + sx * hl * xr + sy * hw * yr)
    pts.append(anchor + h * d)
    return hull_mesh(pts)

# ---------------------------------------------------- Drehteil (Lathe) Mesh
def lathe(pts, n=NR):
    pts = np.asarray(pts, float)
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    verts, ring = [], []
    for x, r in pts:
        if r < 1e-9:
            ring.append([len(verts)] * n)
            verts.append((x, 0.0, 0.0))
        else:
            base = len(verts)
            ring.append([base + m for m in range(n)])
            for t in th:
                verts.append((x, r * math.cos(t), r * math.sin(t)))
    faces = []
    for i in range(len(pts) - 1):
        for m in range(n):
            m2 = (m + 1) % n
            q = [ring[i][m], ring[i][m2], ring[i + 1][m2], ring[i + 1][m]]
            u = []
            for v in q:
                if not u or u[-1] != v:
                    u.append(v)
            if len(u) > 1 and u[0] == u[-1]:
                u.pop()
            if len(u) >= 3:
                faces.append(u)
    return np.array(verts), faces

def arc(cx, cy, R, a0, a1, n):
    t = np.linspace(a0, a1, n)
    return np.stack([cx + R * np.cos(t), cy + R * np.sin(t)], 1)

def sphere_mesh(c, R, n=24):
    pts = arc(0, 0, R, math.pi, 0, n)
    V, F = lathe(pts, 24)
    return V + np.asarray(c, float), F

def cyl_y(cx, cz, r, y0, y1):
    V, F = lathe([(y0, 0), (y0, r), (y1, r), (y1, 0)], 32)
    W = np.stack([cx + V[:, 1], V[:, 0], cz + V[:, 2]], 1)
    return W, F

def loft(secs, n=28):
    """secs: (x, halbbreite, z_unten, z_oben, exponent) -> geschlossenes Mesh"""
    V, F = [], []
    phi = np.linspace(0, 2 * np.pi, n, endpoint=False)
    for (x, hw, zb, zt, e) in secs:
        zc, hh = 0.5 * (zb + zt), 0.5 * (zt - zb)
        for p in phi:
            c, s = math.cos(p), math.sin(p)
            V.append((x, hw * np.sign(c) * abs(c) ** (2 / e), zc + hh * np.sign(s) * abs(s) ** (2 / e)))
    k = len(secs)
    for i in range(k - 1):
        for m in range(n):
            m2 = (m + 1) % n
            F.append([i * n + m, i * n + m2, (i + 1) * n + m2, (i + 1) * n + m])
    c0 = len(V); V.append((secs[0][0], 0.0, 0.5 * (secs[0][2] + secs[0][3])))
    c1 = len(V); V.append((secs[-1][0], 0.0, 0.5 * (secs[-1][2] + secs[-1][3])))
    for m in range(n):
        m2 = (m + 1) % n
        F.append([c0, m2, m])
        F.append([c1, (k - 1) * n + m, (k - 1) * n + m2])
    return np.array(V), F

# ------------------------------------------------------------- Gelenk-Masse
def jd(s):
    Rb = max(RB0 * s, 4.2)
    Rc = Rb + CL
    ro = 0.70 * Rb
    rn = max(0.38 * Rb, 1.7)
    a_in = math.sqrt(Rc * Rc - ro * ro)
    a_out = a_in + 1.6
    rf = ro + 1.6
    gap = 2.2 + 1.2 * s
    return dict(Rb=Rb, Rc=Rc, ro=ro, rn=rn, a_in=a_in, a_out=a_out, rf=rf,
                b=a_out + gap, R=Rb + CL + WALL)

def R_of(s):
    return jd(s)['R']

def seg_profile(sc, sb, mode):
    """Profil (x, r) eines Segments. Ursprung = Mittelpunkt der Pfanne."""
    Jb = jd(sb)
    R, Rb, rn = Jb['R'], Jb['Rb'], Jb['rn']
    Cr = 1.8
    if mode == 'tail':
        xf = 7.0
    else:
        Jc = jd(sc)
        xf = Jc['Rc'] + 2.8
    P = xf + Jb['b']
    pts = []
    if mode != 'end':
        an = math.pi - math.asin(rn / Rb)
        pts += [tuple(p) for p in arc(P, 0, Rb, 0, an, 18)]
        pts.append((xf, rn))
    else:
        pts.append((xf, 0.0))
    pts.append((xf, R - 2.2))
    pts += [tuple(p) for p in arc(xf - 2.2, R - 2.2, 2.2, 0, math.pi / 2, 6)[1:]]
    if mode == 'tail':
        x_lo = -1.0
        Lt = 3.6 * R
        pts.append((x_lo, R))
        pts.append((-Lt * 0.5, R * 0.60))
        pts.append((-Lt, 0.0))
    else:
        a_out, a_in, rf, ro, Rc = Jc['a_out'], Jc['a_in'], Jc['rf'], Jc['ro'], Jc['Rc']
        x_lo = -a_out + Cr
        pts.append((x_lo, R))
        pts += [tuple(p) for p in arc(-a_out + Cr, R - Cr, Cr, math.pi / 2, math.pi, 6)[1:]]
        pts.append((-a_out, rf))
        pts.append((-a_in, ro))
        g0 = math.pi - math.asin(ro / Rc)
        pts += [tuple(p) for p in arc(0, 0, Rc, g0, 0, 22)[1:]]
    return np.array(pts), P, xf, dict(R=R, x_lo=x_lo, x_hi=xf - 2.2)

KS = RB0 / 8.4   # Skalierung der Stachelgroessen mit der Segmentgroesse

def crown(sb, R, x_lo, x_hi, k=1.0):
    """Dichte Kristall-Stacheln auf dem Ruecken eines Segments (lokale Koordinaten)."""
    kk = sb * k * KS
    def sp(xa, u, lean, hw, hl, h):
        u, lean = math.radians(u), math.radians(lean)
        # Basisebene liegt (R-0.7) vom Pfannenmittelpunkt entfernt, Unterkante der
        # Einbettung (R-2.0) bleibt ausserhalb der Pfanne (Rc+0.8)
        rho = ((R - 0.7) + xa * math.sin(lean)) / math.cos(lean)
        A = (xa, rho * math.sin(u), rho * math.cos(u))
        d = (-math.sin(lean), math.cos(lean) * math.sin(u), math.cos(lean) * math.cos(u))
        return spike(A, d, hw * kk, hl * kk, h * kk, depth=1.3)
    span = x_hi - x_lo
    xf_ = x_hi - 3.4 * kk                      # vordere Stachelreihe
    xr_ = x_lo + 3.2 * kk                      # hintere, kleinere Reihe
    xm = x_lo + 0.5 * span
    out = [sp(xm, 0, 22, 3.6, 4.8, 25.0)]
    for u in (26, -26):
        out.append(sp(xf_, u, 15, 3.0, 3.8, 18.0))
    for u in (44, -44):
        out.append(sp(xf_ - 1.0, u, 10, 2.2, 3.0, 12.0))
    out.append(sp(xr_, 0, 26, 2.8, 3.2, 14.0))
    for u in (34, -34):
        out.append(sp(xr_, u, 20, 2.1, 2.6, 10.0))
    return out

# -------------------------------------------------------- Kettenplatzierung
def place_chain(origin, heading, specs):
    """specs: [(sc, sb, mode)]  ->  Liste dicts mit Matrix, Kugelzentrum ..."""
    out = []
    O = np.array(origin, float)
    tz = [GROUND_K * R_of(sb) for (_, sb, _) in specs]
    for j, (sc, sb, mode) in enumerate(specs):
        prof, P, xf, info = seg_profile(sc, sb, mode)
        if j + 1 < len(specs):
            beta = math.asin(np.clip((tz[j + 1] - O[2]) / P, -0.14, 0.14))
        else:
            beta = out[-1]['beta'] if out else 0.0
        M = mat4(O, heading, beta)
        C = tf(np.array([[P, 0, 0]]), M)[0]
        out.append(dict(sc=sc, sb=sb, mode=mode, prof=prof, P=P, xf=xf, info=info,
                        M=M, O=O.copy(), beta=beta, C=C, heading=heading))
        O = C
    return out

# ------------------------------------------------------------------ Blender
def mk(V, F, name='m'):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in V], [], [list(map(int, f)) for f in F])
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob

def arrays(ob):
    me = ob.data
    me.calc_loop_triangles()
    V = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', V)
    T = np.empty(len(me.loop_triangles) * 3, dtype=np.int64); me.loop_triangles.foreach_get('vertices', T)
    return V.reshape(-1, 3), T.reshape(-1, 3)

def bool_apply(ob, other, op):
    mod = ob.modifiers.new('b', 'BOOLEAN')
    mod.object = other
    mod.operation = op
    mod.solver = 'EXACT'
    mod.use_self = True
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    ob.modifiers.remove(mod)
    old = ob.data
    ob.data = me
    bpy.data.meshes.remove(old)

FLOOR = None
def floor_box():
    L = 3000.0
    V = np.array([(-L, -L, -50), (L, -L, -50), (L, L, -50), (-L, L, -50),
                  (-L, -L, 0), (L, -L, 0), (L, L, 0), (-L, L, 0)], float)
    F = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    return V, F

def combine(base, unions=(), cuts=(), floor=True, name='part'):
    """base=(V,F); unions/cuts: Listen von (V,F). Gibt (V,T) zurueck."""
    if FAST:
        parts = [base] + list(unions)
        V, F = join(parts)
        return V, tri(F)
    ob = mk(*base, name)
    junk = []
    if unions:
        u = mk(*join(unions), 'u'); junk.append(u)
        bool_apply(ob, u, 'UNION')
    if cuts:
        c = mk(*join(cuts), 'c'); junk.append(c)
        bool_apply(ob, c, 'DIFFERENCE')
    if floor:
        fb = mk(*floor_box(), 'floor'); junk.append(fb)
        bool_apply(ob, fb, 'DIFFERENCE')
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-4)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=bm.edges)
    bm.to_mesh(ob.data); bm.free()
    V, T = arrays(ob)
    for o in junk + [ob]:
        me = o.data
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(me)
    return V, T

# ---------------------------------------------------------------- Aufbau
def seg_mesh(sg, spikes=True, extra=()):
    V, F = lathe(sg['prof'])
    base = (tf(V, sg['M']), F)
    ups = []
    if spikes and sg['mode'] != 'end' or (spikes and sg.get('foot')):
        info = sg['info']
        for (sv, sf) in crown(sg['sb'], info['R'], info['x_lo'], info['x_hi'], sg.get('k', 1.0)):
            ups.append((tf(sv, sg['M']), sf))
    ups += list(extra)
    return combine(base, ups, name='seg')

def hip_neck(Sxy, z, heading, Lneck, s_h):
    J = jd(s_h)
    Rb, rn = J['Rb'], J['rn']
    an = math.pi - math.asin(rn / Rb)
    pts = [tuple(p) for p in arc(Lneck, 0, Rb, 0, an, 18)]
    pts += [(0.0, rn), (0.0, 0.0)]
    V, F = lathe(pts)
    M = mat4((Sxy[0], Sxy[1], z), heading, 0.0)
    return tf(V, M), F

def toe(base, heading, length, hw, th, deg):
    """flache Kralle, liegt auf dem Druckbett. base=(x,y) Mitte der Basis"""
    a = heading + math.radians(deg)
    u = np.array([math.cos(a), math.sin(a), 0.0])
    v = np.array([-math.sin(a), math.cos(a), 0.0])
    B = np.array([base[0], base[1], 0.0])
    pts = []
    for back in (-1.2, 0.0):
        for sy in (1, -1):
            for z in (-1.0, th):
                pts.append(B + back * u + sy * hw * v + np.array([0, 0, z]))
    pts.append(B + length * u + np.array([0, 0, th * 0.22]))
    return hull_mesh(pts)

def build_body():
    parts = {}
    meta = {'joints': []}
    # Skalenverlauf Schwanzspitze -> Hals
    sc_list = []
    for j in range(N_TAIL):
        t = (j + 1) / N_TAIL
        sc_list.append(0.50 + 0.50 * (t * t * (3 - 2 * t) * 0.5 + t * 0.5))
    sc_list += [1.0] * N_BODY
    for j in range(N_NECK):
        sc_list.append(1.0 - 0.14 * (j + 1) / N_NECK)
    n = len(sc_list)
    specs = [(None, 0.50, 'tail')] + [(sc_list[j - 1] if j > 0 else 0.50, sc_list[j], 'mid') for j in range(n)]
    specs[1] = (0.50, sc_list[0], 'mid')
    chain = place_chain((0, 0, GROUND_K * R_of(0.5)), 0.0, specs)
    return chain, sc_list

def build_head(Oh, s_neck):
    """Kopf + Unterkiefer (Scharnier). Oh = Kugelzentrum des letzten Halsgelenks."""
    hs = 1.0 + (RB0 / 8.5 - 1.0) * 0.5
    ox = Oh[0]
    prof, P, xf, info = seg_profile(s_neck, s_neck, 'end')
    V, F = lathe(prof)
    base = (tf(V, mat4(Oh, 0, 0)), F)
    X = lambda x: ox + hs * x
    def L(secs):
        return loft([(X(x), hs * hw, hs * zb, hs * zt, e) for (x, hw, zb, zt, e) in secs])
    xh, zhn = 22.0, 16.2           # Scharnierachse (Entwurfskoordinaten)
    rp = 3.4 * hs                  # Stiftradius
    skull_bot = 10.6 * hs
    hwS = 15.5 * hs
    rear = loft([(ox + xf - 1.2, 10.5 * hs, -1.0, 24 * hs, 2.4), (ox + xf + 6, 13.5 * hs, -1.0, 29 * hs, 2.4),
                 (X(18), hwS - 0.4, -1.0, 31.4 * hs, 2.6)])
    upper = L([(14, 15.5, 10.6, 32, 2.6), (26, 15.5, 10.6, 34, 2.6), (40, 13.5, 10.6, 30, 2.6),
               (56, 11.5, 10.6, 25, 2.4), (72, 9.5, 10.6, 21, 2.4), (86, 7.5, 11.5, 19, 2.3),
               (96, 4.5, 13.0, 17.5, 2.0)])
    ups = [rear, upper]
    def sp(x, y, z, d, hw, hl, h):
        ups.append(spike((X(x), hs * y, hs * z), d, hw * hs, hl * hs, h * hs, depth=2.0 * hs))
    for sgn in (1, -1):
        d = np.array([-math.sin(math.radians(36)), sgn * math.sin(math.radians(14)), math.cos(math.radians(36))])
        sp(16, sgn * 9.0, 29, d, 5.5, 6.5, 44)
        d2 = np.array([-math.sin(math.radians(30)), sgn * math.sin(math.radians(32)), math.cos(math.radians(30))])
        sp(34, sgn * 12.0, 27, d2, 3.2, 4.2, 17)
        d3 = np.array([-math.sin(math.radians(28)), sgn * math.sin(math.radians(34)), math.cos(math.radians(28))])
        sp(50, sgn * 9.0, 21.5, d3, 2.4, 3.4, 12)
        d4 = np.array([-math.sin(math.radians(30)), sgn * math.sin(math.radians(30)), math.cos(math.radians(30))])
        sp(30, sgn * 14.0, 27.0, d4, 2.8, 3.6, 14)       # Wangenstachel
    for (x, z, h) in ((36, 31.5, 18), (52, 25.0, 14), (68, 20.0, 11), (22, 33, 20)):
        sp(x, 0, z, np.array([-math.sin(math.radians(25)), 0, math.cos(math.radians(25))]), 3.0, 4.2, h)
    sp(90, 0, 16.5, np.array([-0.2, 0, 1.0]), 2.2, 2.6, 5.5)    # Nasenhoecker

    cuts = [cyl_y(X(xh), hs * zhn, rp + CL, -hs * 17.0, hs * 17.0)]   # Scharnierbohrung
    for sgn in (1, -1):                                                # Augen + Nasenloecher
        cuts.append(sphere_mesh((X(62), sgn * hs * 10.4, hs * 18.5), 3.0 * hs))
        cuts.append(sphere_mesh((X(92), sgn * hs * 2.0, hs * 17.2), 1.1 * hs, 12))
    if FAST:
        hV, hT = combine(base, ups, floor=False)
    else:
        hV, hT = combine(base, ups, cuts, floor=True, name='head')
    # Unterkiefer
    jtop = skull_bot - 0.55
    jaw = loft([(X(29), hs * 19.0, -1.0, jtop, 3.0), (X(40), hs * 15.5, -1.0, jtop, 3.0), (X(56), hs * 12.0, -1.0, jtop - 0.8, 3.0),
                (X(72), hs * 9.0, -1.0, jtop - 1.6, 3.0), (X(86), hs * 6.5, -1.0, jtop - 2.0, 2.6), (X(94), hs * 4.0, -1.0, jtop - 2.4, 2.2)])
    jups = [cyl_y(X(xh), hs * zhn, rp, -(hwS + 0.5 + 3 * hs), hwS + 0.5 + 3 * hs)]
    for sgn in (1, -1):
        pts = []
        for y in (hwS + 0.5, hwS + 0.5 + 3 * hs):
            for th in np.linspace(0, 2 * np.pi, 16, endpoint=False):
                pts.append((X(xh) + (rp + 1.0) * math.cos(th), sgn * y, hs * zhn + (rp + 1.0) * math.sin(th)))
            for (x, z) in ((37, -1.0 / hs), (30, -1.0 / hs), (37, jtop / hs), (30, jtop / hs)):
                pts.append((X(x), sgn * y, hs * z))
        jups.append(hull_mesh(pts))
    if FAST:
        jV, jT = combine(jaw, jups, floor=False)
    else:
        jV, jT = combine(jaw, jups, floor=True, name='jaw')
    meta = dict(pin=np.array([X(xh), 0.0, hs * zhn]), hs=hs)
    return (hV, hT), (jV, jT), meta

# ----------------------------------------------------------- Pruefroutinen
def bvh(V, T):
    return BVHTree.FromPolygons([tuple(v) for v in V], [tuple(map(int, t)) for t in T])

def rotV(V, C, axis, deg):
    R = np.array(Matrix.Rotation(math.radians(deg), 3, Vector(axis)))
    return (np.asarray(V) - C) @ R.T + C

def max_angle(partA, partB, C, axis, limit=40, step=2.5):
    """groesster kollisionsfreier Winkel (+/-) bei Drehung von B um C."""
    tA = bvh(*partA)
    res = []
    for sign in (1, -1):
        ang = 0.0
        ok = 0.0
        while ang < limit:
            ang += step
            tB = bvh(rotV(partB[0], C, axis, sign * ang), partB[1])
            if tA.overlap(tB):
                break
            ok = ang
        res.append(ok)
    return res

def write_stl(path, V, T):
    V = np.asarray(V, np.float32)
    tri_v = V[T]
    n = np.cross(tri_v[:, 1] - tri_v[:, 0], tri_v[:, 2] - tri_v[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True); ln[ln == 0] = 1
    n = (n / ln).astype(np.float32)
    rec = np.zeros(len(T), dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    rec['n'] = n; rec['v'] = tri_v
    with open(path, 'wb') as f:
        f.write(b'Flexi Kristalldrache'.ljust(80, b' '))
        f.write(struct.pack('<I', len(T)))
        f.write(rec.tobytes())

def mesh_volume(V, T):
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    return abs(np.einsum('ij,ij->i', a, np.cross(b, c)).sum() / 6.0)

# ---------------------------------------------------------------------- main
def main():
    log('Kette aufbauen ...')
    chain, sc_list = build_body()
    nseg = len(chain)
    parts = {}          # name -> (V,T)
    groups = {}         # name -> Farbgruppe
    # Beinansatz-Segmente
    idx_full = [i for i, sg in enumerate(chain) if sg['sb'] >= 0.999 and sg['mode'] == 'mid']
    hind_i, front_i = idx_full[0] + 1, idx_full[-1]
    hips = {hind_i: 'h', front_i: 'v'}
    legs_meta = []
    log('Segmente:', nseg, ' Hinterbein-Segment', hind_i, ' Vorderbein-Segment', front_i)

    # Beine planen
    leg_specs = [(0.70, 0.64, 'mid'), (0.64, 0.58, 'mid'), (0.58, 0.58, 'end')]
    extras = {i: [] for i in range(nseg)}
    leg_chains = []
    for i, tag in hips.items():
        sg = chain[i]
        Jh = jd(0.70)
        Rseg = sg['info']['R']
        r_disc = R_of(0.64) - 1.8
        Dr = (Rseg + 1.8 + r_disc * math.sin(PSI)) / math.cos(PSI)
        Dc = Dr + Jh['a_out']
        rho0 = Rseg - 1.6
        Rcav = Rseg - WALL
        xhip = sg['info']['x_hi'] - 0.5
        A = tf(np.array([[xhip, 0, 0]]), sg['M'])[0]
        zleg = GROUND_K * R_of(0.64)
        for sgn in (1, -1):
            h = sgn * (math.pi / 2 + PSI)
            d = np.array([math.cos(h), math.sin(h), 0.0])
            # Ansatzkappe des Huefthalses muss ausserhalb der Pfanne des Segments liegen
            rho_s = rho0
            vperp = np.array([-d[1], d[0], 0.0])
            for _ in range(40):
                S3 = np.array([A[0] + rho_s * d[0], A[1] + rho_s * d[1], zleg])
                cap = [S3 + jd(0.70)['rn'] * (math.cos(t) * vperp + math.sin(t) * np.array([0, 0, 1.0]))
                       for t in np.linspace(0, 2 * np.pi, 24, endpoint=False)]
                if min(np.linalg.norm(c - sg['O']) for c in cap) >= Rcav + 0.7:
                    break
                rho_s += 0.25
            rho0 = rho_s
            S = A[:2] + rho0 * d[:2]
            Cc = A[:2] + Dc * d[:2]
            extras[i].append(hip_neck(S, zleg, h, Dc - rho0, 0.70))
            lc = place_chain((Cc[0], Cc[1], zleg), h, leg_specs)
            leg_chains.append((tag, sgn, i, lc, Cc))
    # Koerper-Segmente bauen
    seg_parts = []
    for j, sg in enumerate(chain):
        V, T = seg_mesh(sg, extra=extras[j])
        parts['body%02d' % j] = (V, T)
        groups['body%02d' % j] = ('body', j / max(nseg - 1, 1))
        seg_parts.append((V, T))
    log('Koerper fertig')
    # Beine bauen
    leg_parts = []
    for (tag, sgn, bi, lc, Cc) in leg_chains:
        names = []
        for k, sg in enumerate(lc):
            ex = []
            sg['k'] = 0.9
            if sg['mode'] == 'end':
                sg['foot'] = True
                u = np.array([math.cos(sg['heading']), math.sin(sg['heading'])])
                bx = sg['O'][:2] + (sg['xf'] - 0.3) * u
                for deg, off in ((-40, -0.30), (0, 0.0), (40, 0.30)):
                    ex.append(toe(bx, sg['heading'], (19.0 + (3 if deg == 0 else 0)) * KS, 3.1 * KS, 5.6 * KS, deg))
            V, T = seg_mesh(sg, extra=ex)
            nm = 'leg_%s%s_%d' % (tag, 'L' if sgn > 0 else 'R', k)
            parts[nm] = (V, T)
            groups[nm] = ('leg', 0)
            names.append(nm)
        leg_parts.append((tag, sgn, bi, lc, Cc, names))
    log('Beine fertig')
    # Kopf
    Oh = chain[-1]['C']
    s_neck = chain[-1]['sb']
    head, jaw, hmeta = build_head(Oh, s_neck)
    parts['head'] = head
    parts['jaw'] = jaw
    groups['head'] = ('head', 0)
    groups['jaw'] = ('jaw', 0)
    log('Kopf fertig')

    # ---------------------------------------------------- Gelenk-Pruefung
    report = {}
    if os.environ.get('CHECK', '1') == '1':
        log('Gelenkpruefung ...')
        res = {'pitch': [], 'yaw': [], 'roll': []}
        for j in range(nseg - 1):
            A = parts['body%02d' % j]
            B = parts['body%02d' % (j + 1)]
            ov = bvh(*A).overlap(bvh(*B))
            if ov:
                Mi = np.linalg.inv(chain[j + 1]['M'])
                loc = [np.round(tf(B[0][B[1][q]].mean(0)[None], Mi)[0], 1).tolist() for p, q in ov[:4]]
                loc2 = [np.round(tf(A[0][A[1][p]].mean(0)[None], Mi)[0], 1).tolist() for p, q in ov[:4]]
                log('  KOLLISION in Ruhelage Segment', j, j + 1, len(ov), 'B(lokal j+1):', loc, 'A:', loc2)
            C = chain[j]['C']
            M = chain[j]['M'][:3, :3]
            for nm, ax in (('pitch', M[:, 1]), ('yaw', M[:, 2]), ('roll', M[:, 0])):
                res[nm].append(min(max_angle(A, B, C, ax)))
        A = parts['body%02d' % (nseg - 1)]
        log('  Ruhelage Hals/Kopf:', len(bvh(*A).overlap(bvh(*parts['head']))), ' Kopf/Kiefer:', len(bvh(*parts['head']).overlap(bvh(*parts['jaw']))))
        for nm, ax in (('pitch', chain[-1]['M'][:3, 1]), ('yaw', chain[-1]['M'][:3, 2])):
            res.setdefault('neck-head-' + nm, []).append(min(max_angle(A, parts['head'], Oh, ax)))
        for k in res:
            report['joint_' + k] = (min(res[k]), res[k])
            log('  Gelenk %-10s min %.1f deg  alle: %s' % (k, min(res[k]), res[k]))
        # Kiefer
        jawmax = max_angle(parts['head'], parts['jaw'], hmeta['pin'], (0, 1, 0), limit=60)
        # Drehsinn: Maul auf = Schnauze nach unten (positive Drehung um y bewegt +x nach -z)
        log('  Kiefer um y:', jawmax)
        report['jaw'] = jawmax
        # Beine
        for (tag, sgn, bi, lc, Cc, names) in leg_parts:
            A = parts['body%02d' % bi]
            B = parts[names[0]]
            if bvh(*A).overlap(bvh(*B)):
                log('  KOLLISION Hueftgelenk', tag, sgn)
            h = lc[0]['heading']
            Mz = lc[0]['M'][:3, :3]
            r = []
            for ax in (Mz[:, 1], Mz[:, 2], Mz[:, 0]):
                r.append(min(max_angle(A, B, lc[0]['O'], ax)))
            # Rest des Beins
            lr = []
            for k in range(len(lc) - 1):
                A2, B2 = parts[names[k]], parts[names[k + 1]]
                if bvh(*A2).overlap(bvh(*B2)):
                    log('  KOLLISION Bein-Gelenk', names[k])
                M2 = lc[k]['M'][:3, :3]
                lr.append([min(max_angle(A2, B2, lc[k]['C'], ax)) for ax in (M2[:, 1], M2[:, 2], M2[:, 0])])
            log('  Bein %s%s Hueft[pitch,yaw,roll]=%s  Knie/Fuss=%s' % (tag, 'L' if sgn > 0 else 'R', r, lr))
            report['leg_%s%s' % (tag, sgn)] = dict(hip=r, joints=lr)

    # ----------------------------------------- Einpassen aufs Druckbett
    allV = np.vstack([V for V, T in parts.values()])
    xy = allV[:, :2]
    hull = xy[ConvexHull(xy).vertices]
    best = None
    for deg in np.arange(0, 180.0, 0.5):
        a = math.radians(deg)
        R2 = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        p = hull @ R2.T
        w, h = np.ptp(p[:, 0]), np.ptp(p[:, 1])
        m = max(w, h)
        if best is None or m < best[0]:
            best = (m, deg, w, h)
    m, deg, w, h = best
    log('Bestes Einpassen: Drehung %.1f deg -> %.1f x %.1f mm (Bett %g)' % (deg, w, h, BED))
    zmax = allV[:, 2].max()
    log('Hoehe: %.1f mm, Laenge (Achse): %.1f mm' % (zmax, np.ptp(allV[:, 0])))
    a = math.radians(deg)
    Rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    cen = np.array([(hull @ Rz[:2, :2].T)[:, 0].mean() * 0, 0, 0])
    pr = allV @ Rz.T
    mn, mx = pr.min(0), pr.max(0)
    shift = np.array([-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, 0.0])
    fin = {}
    for k, (V, T) in parts.items():
        fin[k] = (V @ Rz.T + shift, T)
    vol = sum(mesh_volume(V, T) for V, T in fin.values())
    log('Volumen massiv: %.0f cm3 -> %.0f g PLA bei 100%% Fuellung' % (vol / 1000, vol / 1000 * 1.24))
    info = dict(rot_deg=float(deg), bbox_x=float(w), bbox_y=float(h), height=float(zmax),
                volume_cm3=float(vol / 1000), n_segments=nseg, report={k: str(v) for k, v in report.items()},
                tris=int(sum(len(T) for V, T in fin.values())))
    return fin, groups, chain, leg_parts, info

if __name__ == '__main__':
    fin, groups, chain, leg_parts, info = main()
    os.makedirs(OUT, exist_ok=True)
    V, T = [], []
    off = 0
    for k, (v, t) in fin.items():
        V.append(v); T.append(t + off); off += len(v)
    V = np.vstack(V); T = np.vstack(T)
    tag = 'fast' if FAST else 'final'
    write_stl(os.path.join(OUT, 'flexi_drache_kobra_max.stl' if not FAST else 'drache_fast.stl'), V, T)
    json.dump(info, open(os.path.join(OUT, 'info_%s.json' % tag), 'w'), indent=1)
    np.savez_compressed(os.path.join(OUT, '_parts_%s.npz' % tag),
                        **{k: np.hstack([v, np.zeros((len(v), 0))]) for k, (v, t) in fin.items()},
                        **{k + '_T': t for k, (v, t) in fin.items()})
    log('STL geschrieben', info)
