# klipperxl-eddy

An eddy current probe (BTT Eddy Duo) in place of the load cell on a **one-tool
Prusa XL** that runs Klipper through
[KlipperXL-Plus](https://github.com/racoutlaw/KlipperXL-Plus).

> **Untested on hardware.** So far this has run only in unit tests and in real
> Klipper without a printer (output to a file). The mount has not been printed.
> Expect to find problems, and keep a hand on the power switch.

It is meant for an XL whose load cell has failed. KlipperXL-Plus homes Z by
pressing the nozzle on the bed and reading the load cell. Here the Eddy finds
the bed instead, and nozzle contact is detected from the eddy signal
(Klipper's `METHOD=tap`).

![Mount and bench sled](docs/mount.png)

## What you get

- `G28` homes Z with two nozzle taps that must agree within 0.030 mm. Sensor
  drift with temperature does not move Z=0.
- The bed mesh is scanned without touching the bed.
- A tap that is missed can press at most 0.8 mm past the expected bed.
- None of KlipperXL-Plus's config files is changed. `scripts/uninstall.sh`
  gives the load cell back.

## What you lose

- Automatic pressure advance calibration, the tool offset calibration and the
  load cell wizards. They need a load cell and are refused before anything
  heats or moves.
- KlipperXL-Plus's nozzle wiper macros.
- About 31 mm of travel at the right side of the bed: the Eddy sits there.
- More than one tool is not supported.

KlipperXL-Plus itself needs the safety seal ("appendix") on Prusa's board
**broken for good**. Do the [bench test](docs/BENCH-TEST.md) first: it needs
only the Eddy and a Raspberry Pi, and the printer stays as it is.

## In this order

1. [Safety](docs/SAFETY.md) - read it all
2. [Bench test](docs/BENCH-TEST.md) - can the Eddy read this bed at all?
3. [Mount](docs/MOUNT.md) - measure first, then print
4. [Install and calibrate](docs/INSTALL.md)

## Versions it was checked against

- Klipper `ce7002bedf37e938bb483572949f3703ac6476cb`, the commit
  KlipperXL-Plus's firmware scripts use
- KlipperXL-Plus as of 2026-12-30. The installer refuses if the parts this
  relies on have changed.

Tests: `KLIPPER_DIR=~/klipper python -m pytest tests` (needs pytest and
Klipper's Python packages).

## Credits and licence

GPL-3.0, see [LICENSE](LICENSE). That covers the code, the config and the
mount.

- [Klipper](https://github.com/Klipper3d/klipper) by Kevin O'Connor and
  contributors: the eddy probe, the tap and the scan are Klipper's.
- [KlipperXL-Plus](https://github.com/racoutlaw/KlipperXL-Plus) by Richard
  Crook: makes the XL run Klipper. This project replaces one module of it and
  copies none of its files.

The mount was drawn from scratch around dimensions taken from CAD that Prusa
and BTT publish. None of their files are included. Not affiliated with Prusa
Research, BIGTREETECH, Klipper or KlipperXL-Plus.
