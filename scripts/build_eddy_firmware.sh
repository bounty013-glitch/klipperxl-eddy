#!/bin/bash
# Build Klipper for the BTT Eddy Duo (RP2040, USB).  Does not flash anything.
#   scripts/build_eddy_firmware.sh [OUT_DIR]      -> OUT_DIR/eddy_duo_usb.uf2
# Uses its own .config and output folder, not the ones in ~/klipper.
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
KLIPPER_DIR="${KLIPPER_DIR:-$HOME/klipper}"
OUT=${1:-$HOME/klipperxl-eddy-build}
command -v arm-none-eabi-gcc >/dev/null \
    || { echo "ERROR: arm-none-eabi-gcc is not installed"; exit 1; }
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
cp "$HERE/firmware/eddy_duo_usb.config" "$OUT/.config"
cd "$KLIPPER_DIR"
MK=(make "KCONFIG_CONFIG=$OUT/.config" "OUT=$OUT/out/")
"${MK[@]}" olddefconfig >/dev/null
for want in CONFIG_MACH_RP2040=y CONFIG_RP2040_STAGE2_CLKDIV=4 \
            CONFIG_USBSERIAL=y CONFIG_RPXXXX_FLASH_START_0100=y; do
    grep -qx "$want" "$OUT/.config" \
        || { echo "REFUSING: $want is not set in this Klipper version"; exit 1; }
done
"${MK[@]}" -j"$(nproc)"
cp "$OUT/out/klipper.uf2" "$OUT/eddy_duo_usb.uf2"
echo "OK: $OUT/eddy_duo_usb.uf2"
