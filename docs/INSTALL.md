# Install and calibrate

Before you start: the [bench test](BENCH-TEST.md) passed, the
[mount](MOUNT.md) is on, and you have read [Safety](SAFETY.md).

## Install

1. Install KlipperXL-Plus by its own instructions, up to the point where it
   wants to home Z or calibrate the load cell. Stop there. Its dock position
   steps do not apply to a bolted head.
2. Build and flash the Eddy as in the bench test, and plug it into the
   printer's Pi.
3. On the Pi:

   ```
   git clone https://github.com/bounty013-glitch/klipperxl-eddy ~/klipperxl-eddy
   ~/klipperxl-eddy/scripts/install.sh
   ```

   It changes nothing if it finds something it does not know, and says why.
4. In `xl_eddy.cfg` set `serial`, `x_offset`, `y_offset` and `bolted_head`.
5. In `printer.cfg` add `[include xl_eddy.cfg]` after the `kxlplus` lines.
6. Restart Klipper.

## Calibrate

Steel sheet on, nozzle clean, bed and nozzle cold. Stay at the power switch.

1. **Read the sensor.** `XL_EDDY_QUERY` moves nothing. Hold a piece of steel
   under the Eddy and run it again: the frequency must change.
2. **Bring the bed to 20 mm.** Klipper does not know where the bed is yet, so
   you tell it:
   - `G28 X Y`, then `G1 X180 Y180 F6000`.
   - Measure the gap between nozzle and sheet with a ruler. If it is 300 mm:
     `SET_KINEMATIC_POSITION Z=300`.
   - `G1 Z50 F600`. Measure again, and correct it with
     `SET_KINEMATIC_POSITION Z=<what you measure>`.
   - `G1 Z20 F600`.

   Every restart, so every `SAVE_CONFIG`, forgets this. Do it again when a step
   says so.
3. **Drive current.** With the bed at 20 mm:
   `LDC_CALIBRATE_DRIVE_CURRENT CHIP=xl_eddy`, then `SAVE_CONFIG`.
4. **Height.** Do step 2 again. Then
   `PROBE_EDDY_CURRENT_CALIBRATE CHIP=xl_eddy` and do the paper test with
   `TESTZ`. `ACCEPT`, then `SAVE_CONFIG`.
5. **Tap.** Do step 2 again. Then, one at a time, watching each:

   ```
   XL_EDDY_APPROACH
   PROBE_EDDY_CURRENT_TAP_CALIBRATE TAP=guess
   G91
   G1 Z3 F300
   G90
   PROBE_EDDY_CURRENT_TAP_CALIBRATE TAP=refine
   G91
   G1 Z3 F300
   G90
   PROBE_EDDY_CURRENT_TAP_CALIBRATE TAP=verify
   ```

   The 3 mm up matters: a tap that starts too close may not feel the bed.

   `XL_EDDY_APPROACH` limits these first taps to 0.8 mm past the bed. Never run
   the tap calibration without it. If a tap leaves a mark or ends in "No
   trigger", stop, and see "Tap calibration" in Klipper's `Eddy_Probe.md`. When it verifies, `SAVE_CONFIG`.
6. **Home.** `G28`, then check Z=0 with paper.
7. **Mesh.** `BED_MESH_CALIBRATE`. Compare it with the bench test: a pattern of
   4 x 4 tiles in the mesh is the sensor, not the bed.
8. **First print**: small, in the middle, watched.

Bed temperature changes the sensor. `[temperature_probe xl_eddy]` is there for
Klipper's drift calibration if the mesh turns out different hot and cold. Z=0
does not depend on it.

## After an update of KlipperXL-Plus

Its installer puts the load cell module back. Klipper then refuses to start and
says so. Run `scripts/install.sh` again and restart Klipper.

## Undo

`scripts/uninstall.sh`, then remove the lines it names from `printer.cfg` and
restart Klipper.

## Messages you can ignore

KlipperXL-Plus's macros still print "Z homed with T0 loadcell".
