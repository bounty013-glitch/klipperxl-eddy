#!/usr/bin/env python3
"""Eddy Duo mount for the Prusa Nextruder, and a sled for the bench test.

    python cad/mount.py [OUT_DIR]          (needs cadquery)

Frame: nozzle tip at 0,0,0; Z up; the 40 mm heatsink fan is on the -Y side.
On an XL the fan faces RIGHT, so here -Y is the printer's right (+X) and -X is
the printer's front, where the X beam is.  Nothing may stand out past the fan
on that side.

The mount goes under the heads of the fan's two screws, both on its front edge
(the holes on the other edge hide structural screws), and holds the Eddy in
front of the lower end of the fan with an air gap, coil side towards the
hotend and electronics away.

Nextruder dimensions were measured from Prusa's published CAD; NOZZLE_DROP is
an estimate, so the Eddy slides up and down in slots.
"""
import pathlib, sys
import cadquery as cq

# Nextruder
FAN_SCREW_X = -4.0               # the fan's two screws, one above the other
FAN_SCREWS_Z = (6.0, 38.0)       # above the bottom of the heatsink
FAN_FACE_Y = -15.5               # front face of the fan
FAN_T = 10.5
NOZZLE_DROP = 23.5               # heatsink bottom to nozzle tip (ESTIMATE)

# Eddy Duo (BTT manual and STEP)
EDDY_W, EDDY_H, EDDY_D = 18.1, 33.8, 18.3
EDDY_FOOT = 3.0                  # the foot stands out this far at the bottom
EDDY_FOOT_H = 7.0                # ... up to this height
EDDY_HOLES = 10.5
EDDY_HOLE_DROP = 10.9            # below the top
COIL_FROM_FOOT = 6.97            # coil centre behind the foot's face

# Mount
COIL_LIFT = 2.5                  # Eddy's bottom above the nozzle tip
ADJUST = 3.5                     # slots allow this much up and down
FAN_GAP = 10.5                   # room behind the plate for M3x25 ends, nuts
PLATE_T = 4.5
STRAP_T = 5.0                    # under the fan screws' heads: 5 mm longer screws
EDDY_X = 12.0                    # clear of the X beam and the lower fan screw
FAN_EDGE_X = -8.0

SLED_FACE_Y = 3.2                # the Eddy's body sits here

HOLE_Z = COIL_LIFT + EDDY_H - EDDY_HOLE_DROP
SCREWS_Z = [NOZZLE_DROP + z for z in FAN_SCREWS_Z]
PLATE_BACK = FAN_FACE_Y - FAN_GAP          # face towards the fan
PLATE_FRONT = PLATE_BACK - PLATE_T         # the Eddy's body sits here
STRAP_FRONT = FAN_FACE_Y - STRAP_T
COIL_Y = PLATE_FRONT + EDDY_FOOT - COIL_FROM_FOOT


def box(x0, x1, y0, y1, z0, z1):
    return (cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False)
            .translate((x0, y0, z0)))

def slot_y(x, z, d, travel, y0, y1):
    """A hole along Y, stretched `travel` up and down."""
    s = cq.Workplane("XZ", origin=(x, y1, z))
    s = s.slot2D(2 * travel + d, d, 90) if travel else s.circle(d / 2.)
    return s.extrude(y1 - y0)

def rounded(x0, x1, y0, y1, z0, z1, r):
    return box(x0, x1, y0, y1, z0, z1).edges("|Y").fillet(r)

def mount():
    low, high = SCREWS_Z
    bottom = HOLE_Z - ADJUST - 5.
    top = HOLE_Z + ADJUST + 4.7
    under_fan = low - 4.
    edge = FAN_EDGE_X
    # plate behind the Eddy
    part = rounded(EDDY_X - 11, EDDY_X + 11, PLATE_FRONT, PLATE_BACK,
                   bottom, top, 2.)
    # strap along the fan's front edge
    for z0, z1, x1 in ((bottom, low + 4., 0.), (high - 4., high + 3.5, 0.),
                       (bottom, high + 3.5, -3.)):
        part = part.union(rounded(edge, x1, STRAP_FRONT, FAN_FACE_Y,
                                  z0, z1, 1.4))
    # foot joining them below the fan screw and below the fan
    part = part.union(box(edge, EDDY_X - 8, PLATE_FRONT, STRAP_FRONT + .5,
                          bottom, under_fan))
    # ... and a rib that carries the foot's bending up the strap
    rib = (cq.Workplane("YZ", origin=(edge, 0, 0))
           .polyline([(PLATE_FRONT, bottom), (STRAP_FRONT + .5, bottom),
                      (STRAP_FRONT + .5, high - 4), (STRAP_FRONT - 1, high - 4),
                      (PLATE_FRONT, under_fan + 6)])
           .close().extrude(2.4))
    part = part.union(rib).clean()
    for z in SCREWS_Z:
        part = part.cut(slot_y(FAN_SCREW_X, z, 3.4, 0, STRAP_FRONT - 1,
                               FAN_FACE_Y + 1))
        # screw head and driver, past the rib
        part = part.cut(slot_y(FAN_SCREW_X, z, 6.4, 0, PLATE_FRONT - 1,
                               STRAP_FRONT))
    for s in (-1, 1):
        part = part.cut(slot_y(EDDY_X + s * EDDY_HOLES / 2., HOLE_Z, 3.4,
                               ADJUST, PLATE_FRONT - 1, PLATE_BACK + 1))
        # nuts
        part = part.cut(slot_y(EDDY_X + s * EDDY_HOLES / 2., HOLE_Z, 6.8,
                               ADJUST, PLATE_BACK, STRAP_FRONT + .5))
    return part

def sled():
    """Holds the Eddy at its working height on the steel sheet."""
    base = box(-20, 20, -24, 12, 0, 4)
    base = base.edges("|Z").fillet(4)
    base = base.cut(box(-9.6, 9.6, -19, 3.2, -1, 5))      # opening for the Eddy
    base = base.cut(box(-12, 12, -25, 13, -1, 0.8))       # runs on two rails
    wall = box(-12, 12, SLED_FACE_Y, 7.7, 0.8, HOLE_Z + 7)
    # room for the foot, through the base too
    part = base.union(wall).cut(
        box(-9.6, 9.6, 3.0, SLED_FACE_Y + EDDY_FOOT + .4, -1,
            COIL_LIFT + EDDY_FOOT_H + 1))
    for s in (-1, 1):
        rib = (cq.Workplane("YZ", origin=(s * 11 - 1.5, 0, 0))
               .polyline([(7.5, 3.5), (11.5, 3.5), (7.5, 18)]).close()
               .extrude(3))
        part = part.union(rib)
        part = part.cut(slot_y(s * EDDY_HOLES / 2., HOLE_Z, 3.4, 0, 0, 12))
    return part

def eddy_envelope(lift=0.):
    """The Eddy's outer size in the mount, for clearance checks."""
    z = COIL_LIFT + lift
    x0, x1 = EDDY_X - EDDY_W / 2., EDDY_X + EDDY_W / 2.
    back = PLATE_FRONT - (EDDY_D - EDDY_FOOT)
    return box(x0, x1, back, PLATE_FRONT, z, z + EDDY_H).union(
        box(x0, x1, back, PLATE_FRONT + EDDY_FOOT, z, z + EDDY_FOOT_H))


def check(name, part, eddies):
    """Refuse to export a broken part, or one the Eddy does not fit in."""
    if part.solids().size() != 1 or not part.val().isValid():
        raise SystemExit("%s: not one valid solid" % (name,))
    for eddy in eddies:
        clash = part.intersect(eddy)
        if clash.solids().size() and clash.val().Volume() > 0.001:
            raise SystemExit("%s: overlaps the Eddy by %.1f mm3" % (
                name, clash.val().Volume()))


if __name__ == '__main__':
    check('xl-eddy-mount', mount(),
          [eddy_envelope(lift) for lift in (-ADJUST, 0., ADJUST)])
    check('bench-sled', sled(),
          [eddy_envelope().translate((-EDDY_X, SLED_FACE_Y - PLATE_FRONT, 0))])
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                       pathlib.Path(__file__).parent)
    for name, part in (('xl-eddy-mount', mount()), ('bench-sled', sled())):
        cq.exporters.export(part, str(out / (name + '.step')))
        cq.exporters.export(part, str(out / (name + '.stl')),
                            tolerance=0.02, angularTolerance=0.1)
        b = part.val().BoundingBox()
        print("%s: %.1f x %.1f x %.1f mm, %.1f cm3, solids %d" % (
            name, b.xlen, b.ylen, b.zlen, part.val().Volume() / 1000.,
            part.solids().size()))
    # the printer's axes: X = -Y here, Y = X here
    print("x_offset: %.1f\ny_offset: %.1f" % (-COIL_Y, EDDY_X))
