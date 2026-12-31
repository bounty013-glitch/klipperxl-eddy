# Safety

**Untested on hardware.** Stand at the printer with a hand on the power switch
for every first: first home, first tap, first mesh, first print.

## The seal

KlipperXL-Plus needs the seal on the XL's main board broken. That cannot be
undone, and what it does to the warranty is between you and Prusa. Prusa's
firmware can be put back; the seal cannot. Finish the bench test before you
touch it.

## What stops the bed

On a stock XL the load cell stops the bed when the nozzle touches. With the
load cell gone, only the Eddy does. The code limits what can go wrong:

| What goes wrong | What happens |
|---|---|
| Sensor unplugged, or no signal in free air | Refused before any move |
| Metal already under the sensor | Refused before any move |
| Not calibrated | Refused before any move |
| The height it reads makes no sense | Stops, backs off 5 mm, Z not homed |
| A tap is not detected | Stops 0.8 mm past the expected bed (`max_overtravel`), backs off, Z not homed |
| Two taps never agree | Backs off, Z not homed |
| Any probe after homing misses | Cannot go more than 2 mm below Z=0 |

## What nothing stops

**If the sensor works in the air but never reacts to the bed, the bed keeps
coming until it hits the nozzle.** The likely way to get there is a missing
steel sheet. The sensor passes the free air check, because it is fine, and then
there is nothing for it to see.

- **Never home Z without the steel sheet on the bed.**
- The bench test measures what the bare bed tiles read. Do not assume they
  would stop it.
- A wrong calibration, or one from another mount height, can do the same.
  Calibrate again after moving the Eddy.

## The head and the frame

- The Eddy stands out 46 mm to the right of the nozzle. X is limited to 330 for
  that. Before the first X home, push the head by hand to all four corners and
  look for anything that touches, with the enclosure door closed too if you
  have one.
- `bolted_head: True` tells KlipperXL-Plus that the head is always on the
  carriage. If your XL has a tool changer, set it to `False`. If it is wrong on
  a printer without docks, the head can be sent to a dock that is not there.
- The Eddy must be higher than the nozzle. If it is the lowest point, it hits
  the print.
