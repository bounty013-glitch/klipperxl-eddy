#!/bin/bash
# Give KlipperXL-Plus its load cell probe back.  Restarts nothing.
set -euo pipefail
KLIPPER_DIR="${KLIPPER_DIR:-$HOME/klipper}"
KXL_DIR="${KXL_DIR:-$HOME/KlipperXL-Plus}"
CONFIG_DIR="${CONFIG_DIR:-$HOME/printer_data/config}"
EXTRAS="$KLIPPER_DIR/klippy/extras"
ORIG="$KXL_DIR/klippy/extras/xl_load_cell_probe.py"
[ -f "$ORIG" ] || { echo "REFUSING: no KlipperXL-Plus in $KXL_DIR"; exit 1; }
for m in xl_load_cell_probe.py xl_eddy_probe.py; do
    [ ! -e "$EXTRAS/$m" ] || [ -L "$EXTRAS/$m" ] \
        || { echo "REFUSING: $EXTRAS/$m is not a link"; exit 1; }
done
ln -sfn "$ORIG" "$EXTRAS/xl_load_cell_probe.py"
rm -f "$EXTRAS/xl_eddy_probe.py"
echo "The load cell probe is back."
if grep -qE '^\[include xl_eddy\.cfg\]' "$CONFIG_DIR/printer.cfg"; then
    echo "TO DO: remove [include xl_eddy.cfg] from printer.cfg, and its"
    echo "[probe_eddy_current xl_eddy] lines from the SAVE_CONFIG block."
    echo "Klipper will not start until you do."
fi
