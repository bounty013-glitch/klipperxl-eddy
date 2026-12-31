# Bench test

Can the Eddy read this bed? The XL's bed is 16 separate tiles with gaps and
magnets under a steel sheet. The sheet should hide all of that from the
sensor, but that is a calculation, not a measurement. This test measures it.

**The printer stays off and unchanged for the cold part.** You need the Eddy
Duo, a USB cable, a Raspberry Pi with Klipper and Moonraker, the printed
`cad/bench-sled.stl` and feeler gauges.

## Set up

1. On the Pi, build the sensor's firmware:
   `scripts/build_eddy_firmware.sh`. It does not flash anything.
2. Hold the Eddy's BOOT button while you plug it into USB. It shows up as a USB
   drive. Copy `eddy_duo_usb.uf2` to it.
3. Run `ls /dev/serial/by-id/` and put that name in `bench/printer.cfg`. Use
   that file as the Pi's `printer.cfg` and restart Klipper.
4. Print the sled in a plastic **without carbon fiber**: carbon conducts, and
   the coil is right next to it. Screw the Eddy on with its foot in the pocket.
   It then rides 2.5 mm above the sheet.
5. Hold the sled about 20 mm above the sheet, on a block that is not metal, and
   run `LDC_CALIBRATE_DRIVE_CURRENT CHIP=xl_eddy` in the Klipper console, then
   `SAVE_CONFIG`.

The sled follows the sheet, so its height is always the same. Any difference
between two spots comes from what is under the sheet, not from a bent bed.

## Readings

Let it sit plugged in for 15 minutes first, so the coil settles.

```
bench/eddy_log.py read "tile middle"
bench/eddy_log.py read "tile middle" --shim 0.1
bench/eddy_log.py read "tile middle" --shim 0.2
bench/eddy_log.py read "gap between tiles"
bench/eddy_log.py read "corner of 4 tiles"
bench/eddy_log.py read "over a magnet"
bench/eddy_log.py read "tile middle again"
bench/eddy_log.py report
```

The first reading and the shims must be at the same spot. Take at least ten
spots. The report turns the sensor's Hz into mm.

Then two more:

- **Sheet off, sled on the bare tiles** (`--file bare.csv`). This shows whether
  the sensor would stop at all without the sheet. See [Safety](SAFETY.md).
- **Bed warm.** Heat the bed with the printer's own firmware to your usual
  temperature, wait 15 minutes and do the spots again in a new file. Keep the
  sled well below the temperature where its plastic goes soft.

## Is it good enough?

These limits are a proposal, not experience:

| Spread over all spots | Meaning |
|---|---|
| under 0.03 mm | go ahead |
| 0.03 to 0.06 mm | usable, but the mesh will show the tiles; look at which spots stand out |
| over 0.06 mm | stop, the scanned mesh would print that error into the first layer |

"tile middle again" shows drift. Homing cancels slow drift, so it matters less
than the difference between tiles and gaps.
