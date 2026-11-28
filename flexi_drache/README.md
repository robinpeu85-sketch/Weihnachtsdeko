# Flexi-Kristalldrache für den Anycubic Kobra Max

Komplett beweglicher Print-in-Place-Drache (Schwanz, Rücken, Hals, 4 Beine, Maul).
Erzeugt per Blender-Python (`bpy`), parametrisch in `dragon.py`.

| Datei | Inhalt |
|---|---|
| `flexi_drache_kobra_max.stl` | Der ganze Drache, bereits 45° gedreht und flach auf dem Bett |
| `testkette_3_segmente.stl` | 3 Rückensegmente zum Testen des Gelenkspiels (ca. 20 Min.) |
| `vorschau_*.png` | Renders (oben: Lage auf dem 400×400-Bett) |
| `dragon.py` / `render.py` | Generator und Vorschau (`python3 -I dragon.py`) |

## Maße
- Bounding-Box gedreht: **390 × 390 mm**, Höhe **72 mm** (Bett 400 × 400 × 450)
- Länge entlang der Achse ca. 547 mm
- Volumen massiv 356 cm³, das sind höchstens 442 g PLA bei 100 % Füllung.
  Mit 2–3 Wänden und 10–15 % Infill sind es grob 200 g, also weit unter 1 kg.

## Beweglichkeit (per Kollisionstest im Modell geprüft)
- Rückengelenke: 15–20° Biegung je Gelenk nach oben/unten/seitlich, ±40° Verdrehung
- Beine: Hüfte und Knie je ca. 17–20°
- Maul: ca. 37° Öffnung
- Kugelgelenke mit **0,4 mm** Spiel, Scharnier mit 0,4 mm Spiel

## Druck-Empfehlung (0,4er Düse, 0,2 mm Schicht)
- Flach auf den Bauch, so wie die STL liegt, **ohne Stützen**
- Brim 5–8 mm (viele kleine Auflageflächen), langsam beim ersten Layer
- 2–3 Wände, Infill 10–15 %, Geschwindigkeit ca. 40–60 mm/s, Brücken langsam
- Erst `testkette_3_segmente.stl` drucken: Gelenke müssen sich nach leichtem
  Biegen lösen. Sind sie zu fest, `CL=0.5` setzen und neu erzeugen, sind sie zu lose, `CL=0.35`.
- Zum Lösen der Gelenke nach dem Druck jedes Gelenk einmal kräftig durchbiegen.
