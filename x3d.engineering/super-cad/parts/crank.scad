// Crank arm: a flat bar between two eyes. One eye clamps the input shaft, the other carries the knob.

/* [Size] */
// distance between the two holes in mm
arm = 60; // [40:1:90]
// thickness in mm
t = 8; // [5:0.5:12]
// eye diameter in mm
eye = 22; // [16:1:30]
/* [Holes] */
// input shaft diameter in mm
shaft = 11; // [6:0.5:14]
// flat on the shaft, distance from its centre in mm
flat = 4.5; // [2.5:0.1:6]
// knob bolt hole in mm
bolt = 6; // [4:0.1:8]

$fn = 64;

difference() {
  union() {
    hull() { cylinder(d = eye, h = t); translate([arm, 0, 0]) cylinder(d = eye, h = t); }
    cylinder(d = eye + 4, h = t + 4);
  }
  translate([0, 0, -1]) intersection() {
    cylinder(d = shaft, h = t + 6);
    translate([-shaft, -shaft, 0]) cube([shaft + flat, shaft * 2, t + 6]);
  }
  translate([arm, 0, -1]) cylinder(d = bolt, h = t + 2);
  // a window that saves weight
  translate([arm * 0.3, 0, -1]) hull() { cylinder(d = eye * 0.35, h = t + 2); translate([arm * 0.38, 0, 0]) cylinder(d = eye * 0.35, h = t + 2); }
}
