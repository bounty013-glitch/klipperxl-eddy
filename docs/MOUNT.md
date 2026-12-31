# Mount

`cad/xl-eddy-mount.stl` holds the Eddy Duo in front of the lower end of the
heatsink fan, on the right side of the head, with an air gap for the fan.

**Not printed or fitted yet.** The shape comes from Prusa's published CAD of
the CORE One's Nextruder. The XL's Nextruder is assumed to have the same
heatsink and fan. Measure before you print.

## Measure on your printer

1. **Bottom of the heatsink to the nozzle tip.** The design uses 23.5 mm, which
   is an estimate. The slots allow 3.5 mm either way. Outside 20 to 27 mm,
   change `NOZZLE_DROP` in `cad/mount.py`.
2. **The fan's two screws.** They should be on the front edge, 32 mm apart.
   Note their length: you need the same screws 5 mm longer. Prusa's guides
   show M3x20 on the one-tool XL, so M3x25.
3. **Is anything between the screw heads and the fan?** The strap must sit
   flat on the fan.
4. **Room to the X beam**, in front of the fan. The mount does not stand out
   past the fan there.
5. **Room at the right end** of X, and to the enclosure door.

The two screws on the fan's other edge hold the head together. Leave them.

## Print

- ABS, ASA or PC. The hotend is close, so not PLA. No carbon fiber near the
  coil.
- 4 walls, 40 % infill or more. Lay it with the strap's fan side down. Look at
  the slicer's preview: the foot may want supports.

## Fit

1. Take out the fan's two screws one at a time, put the strap under their heads
   and screw them in with the longer ones. Hand tight: they hold in aluminium
   and also hold the fan.
2. Fasten the Eddy with two M3x25 and nuts, foot towards the hotend,
   electronics away from it.
3. Set its height: the Eddy's bottom **2.5 mm above the nozzle tip**.
4. Turn the fan by hand. Nothing may touch it.
5. Run the USB cable up with the head's cable and move the head by hand to all
   corners. The cable must not pull.

The coil is then 34.5 mm to the right of the nozzle and 12.0 mm behind it.
Those are `x_offset` and `y_offset` in `xl_eddy.cfg`.

## Change it

`python cad/mount.py` (needs [cadquery](https://github.com/CadQuery/cadquery))
writes the STEP and STL files and prints the offsets.
