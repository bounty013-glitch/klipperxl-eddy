#!/bin/bash
# Put the eddy probe in place of KlipperXL-Plus's load cell probe.
#   scripts/install.sh            (run it again after KlipperXL-Plus's installer)
# Changes: two links in klippy/extras, and xl_eddy.cfg copied to the config
# folder if it is not there yet.  Restarts nothing, edits no config file.
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
KLIPPER_DIR="${KLIPPER_DIR:-$HOME/klipper}"
KXL_DIR="${KXL_DIR:-$HOME/KlipperXL-Plus}"
CONFIG_DIR="${CONFIG_DIR:-$HOME/printer_data/config}"
EXTRAS="$KLIPPER_DIR/klippy/extras"
LINK="$EXTRAS/xl_load_cell_probe.py"
ORIG="$KXL_DIR/klippy/extras/xl_load_cell_probe.py"
BASE="$CONFIG_DIR/kxlplus/xl_base.cfg"
die() { echo "REFUSING: $*" >&2; echo "Nothing was changed." >&2; exit 1; }

[ -f "$EXTRAS/probe_eddy_current.py" ] || die "no Klipper in $KLIPPER_DIR"
grep -q "'tap_threshold'" "$EXTRAS/probe_eddy_current.py" \
    || die "this Klipper's eddy probe has no tap support - update Klipper"
[ -f "$ORIG" ] || die "no KlipperXL-Plus in $KXL_DIR (set KXL_DIR)"
[ -f "$BASE" ] || die "no $BASE - run KlipperXL-Plus's installer first"
[ -L "$LINK" ] || die "$LINK is not a link KlipperXL-Plus's installer made"

# Would the stand-in still cover everything the load cell module does?
KNOWN="LOAD_CELL_TEST_TAP XL_LOAD_CELL_REFERENCE XL_PROBE_Z"
FOUND=$(grep -oE 'register_command\( *"[A-Z_]+"' "$ORIG" \
        | grep -oE '[A-Z_]{4,}' | sort | xargs)
[ "$FOUND" = "$KNOWN" ] || die "KlipperXL-Plus's load cell probe changed
  its commands ($FOUND), this version knows ($KNOWN)"
# ... and are the parts it takes over still there?
for want in "xl_toolchanger.py:    def park(self, gcmd):" \
            "xl_dock_sensors.py:    def _update(self, value, t=0.):" \
            "xl_wizards.py:    def start(self, name, "; do
    grep -qF "${want#*:}" "$KXL_DIR/klippy/extras/${want%%:*}" 2>/dev/null \
        || die "KlipperXL-Plus's ${want%%:*} changed; this version does not
  know it"
done
# The probe has to load before the tool changer
awk '/^\[xl_load_cell_probe\]/{p=NR} /^\[xl_toolchanger\]/{t=NR}
     END{exit !(p && t && p<t)}' "$BASE" \
    || die "[xl_load_cell_probe] is not before [xl_toolchanger] in $BASE"
TOOLS=$(ls "$CONFIG_DIR"/kxlplus/tools/t[0-9].cfg 2>/dev/null | wc -l)
[ "$TOOLS" = 1 ] || die "one-tool printers only, this one has $TOOLS"

for m in xl_load_cell_probe.py xl_eddy_probe.py; do
    ln -sfn "$HERE/klippy/extras/$m" "$EXTRAS/$m"
    x="$KLIPPER_DIR/.git/info/exclude"
    if [ -f "$x" ] && ! grep -qxF "klippy/extras/$m" "$x"; then
        echo "klippy/extras/$m" >> "$x"
    fi
    echo "linked $EXTRAS/$m"
done
if [ -e "$CONFIG_DIR/xl_eddy.cfg" ]; then
    echo "kept your $CONFIG_DIR/xl_eddy.cfg"
else
    cp "$HERE/config/xl_eddy.cfg" "$CONFIG_DIR/xl_eddy.cfg"
    echo "copied $CONFIG_DIR/xl_eddy.cfg - set serial, x_offset and y_offset"
fi
if ! grep -qE '^\[include xl_eddy\.cfg\]' "$CONFIG_DIR/printer.cfg"; then
    echo "TO DO: add this line to printer.cfg, after the kxlplus includes:"
    echo "    [include xl_eddy.cfg]"
fi
echo "Restart Klipper when the printer is idle.  Read docs/SAFETY.md first."
