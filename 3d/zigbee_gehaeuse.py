# Erzeugt STEP-Dateien (Fusion 360 öffnet sie direkt). Aufruf: python3 zigbee_gehaeuse.py
import cadquery as cq

B, L, T = 70.0, 40.0, 17.0   # Controller: breit, lang (geschätzt!), tief
SPIEL, WAND, BODEN = 0.4, 1.6, 1.6
KB, KH = 14.0, 8.0           # Kabelöffnung
LOCH, SENK = 4.0, 8.0        # Schraubenloch / Senkung

ib, il, it = B + SPIEL, L + SPIEL, T + SPIEL
ab, al = ib + 2 * WAND, il + 2 * WAND

# Boden: Wanne mit Schraubenohren oben/unten
korpus = cq.Workplane("XY").box(ab, al, BODEN + it, centered=(True, True, False))
korpus = korpus.cut(cq.Workplane("XY").workplane(offset=BODEN).box(ib, il, it + 1, centered=(True, True, False)))
for sx in (-1, 1):  # Kabelöffnungen links/rechts
    korpus = korpus.cut(cq.Workplane("XY").box(WAND + 2, KB, KH, centered=(True, True, False))
                        .translate((sx * (ab / 2 - WAND / 2), 0, BODEN + 1)))
for sy in (-1, 1):  # Ohren mit Senkschraubenloch
    ohr = (cq.Workplane("XY").slot2D(14, 10, 90).extrude(BODEN)
           .translate((0, sy * (al / 2 + 2), 0)))
    korpus = korpus.union(ohr)
    y = sy * (al / 2 + 4)
    korpus = korpus.cut(cq.Workplane("XY").circle(LOCH / 2).extrude(BODEN + 1).translate((0, y, -0.5)))
    korpus = korpus.cut(cq.Workplane("XY").workplane(offset=BODEN - 1.8).circle(LOCH / 2)
                        .workplane(offset=1.8).circle(SENK / 2).loft().translate((0, y, 0)))

# Deckel mit Lippe
deckel = cq.Workplane("XY").box(ab, al, 1.6, centered=(True, True, False))
lippe = (cq.Workplane("XY").workplane(offset=1.6).box(ib - 0.3, il - 0.3, 3, centered=(True, True, False))
         .cut(cq.Workplane("XY").workplane(offset=1.6).box(ib - 3.5, il - 3.5, 3, centered=(True, True, False))))
deckel = deckel.union(lippe)

cq.exporters.export(korpus, "gehaeuse_boden.step")
cq.exporters.export(deckel, "gehaeuse_deckel.step")
cq.exporters.export(korpus, "gehaeuse_boden.stl")
cq.exporters.export(deckel, "gehaeuse_deckel.stl")
for n, s in (("boden", korpus), ("deckel", deckel)):
    bb = s.val().BoundingBox(); print(n, round(bb.xlen,1), round(bb.ylen,1), round(bb.zlen,1), "valid", s.val().isValid(), "vol", round(s.val().Volume()))
