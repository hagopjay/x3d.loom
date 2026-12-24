// Crank knob for the hand-crank gearbox. It spins on a bolt and is held by a nut in a pocket.

/* [Size] */
// widest diameter in mm
d = 24; // [18:1:40]
// height in mm
h = 26; // [16:1:40]
/* [Grip] */
// finger grooves
grooves = 6; // [0:1:10]
// groove radius in mm
groove_r = 4; // [2:0.5:6]
/* [Bolt] */
// bolt hole diameter in mm
bolt = 6.4; // [4.2:0.1:8.4]
// nut across flats in mm
nut = 10.2; // [7.2:0.1:13.4]

$fn = 48;

difference() {
  union() {
    cylinder(d = d, h = h - d / 4);
    translate([0, 0, h - d / 4]) scale([1, 1, 1]) cylinder(d1 = d, d2 = d * 0.7, h = d / 4);
  }
  if (grooves > 0) for (i = [0 : grooves - 1])
    rotate(i * 360 / grooves) translate([d / 2 + groove_r * 0.55, 0, -1]) cylinder(r = groove_r, h = h + 2);
  translate([0, 0, -1]) cylinder(d = bolt, h = h + 2);
  translate([0, 0, h - 6]) cylinder(d = nut / cos(30), h = 7, $fn = 6);
}
