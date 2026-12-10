// Wandgehäuse für Zigbee 3.0 RGBCCT LED Controller (Modell C05Z)
// Maße des Controllers: 70 mm breit, 17 mm tief. Länge (Y) ist geschätzt -> nachmessen!
// Kabel gehen links (Eingang) und rechts (LED-Streifen) raus.
// Druck: Boden und Deckel getrennt, ohne Stützen, PLA/PETG.

ctrl_b = 70;    // Breite (X)
ctrl_l = 40;    // Länge (Y) – ANPASSEN
ctrl_t = 17;    // Tiefe/Dicke (Z)
spiel  = 0.4;   // Passungsspiel gesamt
wand   = 1.6;
boden  = 1.6;
kabel_b = 14;   // Breite der Kabelöffnungen
kabel_h = 8;    // Höhe der Kabelöffnungen
ohr_d  = 4;     // Schraubenloch (Wandmontage)
teil   = "boden"; // "boden", "deckel" oder "beide"

ib = ctrl_b + spiel;  // Innenmaße
il = ctrl_l + spiel;
it = ctrl_t + spiel;
ab = ib + 2*wand;     // Außenmaße
al = il + 2*wand;

module boden_teil() {
  difference() {
    union() {
      translate([-ab/2, -al/2, 0]) cube([ab, al, boden + it]);
      // Schraubohren oben/unten
      for (y = [-1, 1]) translate([0, y*(al/2 + 4), 0])
        hull() { cylinder(d = 10, h = boden);
                 translate([0, -y*3, 0]) cylinder(d = 10, h = boden); }
    }
    // Innenraum
    translate([-ib/2, -il/2, boden]) cube([ib, il, it + 1]);
    // Kabeldurchlässe links/rechts
    for (x = [-1, 1]) translate([x*(ab/2 - wand/2), 0, boden + kabel_h/2 + 1])
      cube([wand + 2, kabel_b, kabel_h], center = true);
    // Schraubenlöcher mit Senkung
    for (y = [-1, 1]) translate([0, y*(al/2 + 4), -0.01]) {
      cylinder(d = ohr_d, h = boden + 1);
      translate([0, 0, boden - 1.8]) cylinder(d1 = ohr_d, d2 = 8, h = 1.81);
    }
  }
}

module deckel_teil() {
  // Deckel mit umlaufender Lippe, rastet in den Boden ein
  cube_h = 1.6;
  translate([-ab/2, -al/2, 0]) cube([ab, al, cube_h]);
  difference() {
    translate([-ib/2 + 0.15, -il/2 + 0.15, cube_h]) cube([ib - 0.3, il - 0.3, 3]);
    translate([-ib/2 + 0.15 + 1.6, -il/2 + 0.15 + 1.6, cube_h - 0.01])
      cube([ib - 0.3 - 3.2, il - 0.3 - 3.2, 3.1]);
  }
}

if (teil == "boden") boden_teil();
else if (teil == "deckel") deckel_teil();
else { boden_teil(); translate([0, al + 20, 0]) deckel_teil(); }
