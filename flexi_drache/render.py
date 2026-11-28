#!/usr/bin/env python3
"""Rendert Vorschaubilder aus _parts_final.npz (Blender/Cycles, CPU)."""
import os, sys, math
import numpy as np, bpy
D = os.path.dirname(os.path.abspath(__file__))
Z = np.load(os.path.join(D, '_parts_final.npz'))
names = [k for k in Z.files if not k.endswith('_T')]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

def mat(name, col, rough=0.28, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    return m

def lerp(a, b, t): return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))
nb = len([n for n in names if n.startswith('body')])
for n in names:
    V, T = Z[n], Z[n + '_T']
    me = bpy.data.meshes.new(n); me.from_pydata(V.tolist(), [], T.tolist()); me.update()
    ob = bpy.data.objects.new(n, me); sc.collection.objects.link(ob)
    for p in me.polygons: p.use_smooth = False
    if n.startswith('body'):
        t = int(n[4:]) / max(nb - 1, 1)
        col = lerp((0.30, 0.04, 0.55), (0.85, 0.20, 0.62), t)
    elif n.startswith('leg'):
        col = (0.08, 0.14, 0.80)
    elif n == 'jaw':
        col = (0.08, 0.14, 0.80)
    else:
        col = (0.60, 0.12, 0.62)
    ob.data.materials.append(mat(n, col, 0.25, 0.1))
# Druckbett 400x400
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, -0.3))
bed = bpy.context.object
bed.data.materials.append(mat('bed', (0.10, 0.10, 0.11), 0.6))
# Licht
bpy.ops.object.light_add(type='SUN', location=(0, 0, 500)); L = bpy.context.object
L.data.energy = 3.0; L.rotation_euler = (math.radians(35), math.radians(10), math.radians(-30))
bpy.ops.object.light_add(type='AREA', location=(-200, -300, 400)); A = bpy.context.object
A.data.energy = 40000; A.data.size = 400
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.55, 0.57, 0.62, 1)
w.node_tree.nodes['Background'].inputs[1].default_value = 0.8
sc.render.engine = 'CYCLES'; sc.cycles.samples = 40; sc.cycles.device = 'CPU'
try: sc.cycles.use_denoising = True
except Exception: pass
def shot(name, loc, target, res, ortho=None, lens=35):
    bpy.ops.object.camera_add(location=loc); c = bpy.context.object
    if ortho: c.data.type = 'ORTHO'; c.data.ortho_scale = ortho
    else: c.data.lens = lens
    d = np.array(target) - np.array(loc)
    c.rotation_euler = (math.atan2(math.hypot(d[0], d[1]), -d[2]), 0, math.atan2(d[1], d[0]) - math.pi / 2) if False else \
        __import__('mathutils').Vector(d).to_track_quat('-Z', 'Y').to_euler()
    sc.camera = c
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.filepath = os.path.join(D, name)
    bpy.ops.render.render(write_still=True)
shot('vorschau_oben.png', (0, 0, 800), (0, 0, 0), (1000, 1000), ortho=440)
shot('vorschau_schraeg.png', (-120, -430, 330), (0, 0, 15), (1500, 950), lens=40)
