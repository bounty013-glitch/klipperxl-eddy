# Eddy current Z probe for a one-tool Prusa XL running KlipperXL-Plus
#
# Stands in for KlipperXL-Plus's load cell probe: provides XL_PROBE_Z (the
# command its [homing_override] calls) on top of Klipper's own
# [probe_eddy_current], and refuses the commands that need a load cell.
#
#   [xl_eddy_probe]
#   probe: xl_eddy             # the [probe_eddy_current <name>] section
#   tool: 0                    # the tool the sensor is mounted on
#   bolted_head: True          # no tool changer: the head never docks
#
# XL_PROBE_Z:
#  1. Free air check - the sensor must answer, and must not already see metal.
#  2. Coarse pass - descend until the eddy height is descend_z.  The height
#     it reads there drifts with temperature, so it is only an estimate.
#  3. Z is renumbered so position_min lies max_overtravel below the estimated
#     bed.  From here a tap that is never detected runs out of travel after
#     max_overtravel, instead of pushing the nozzle into the bed: with the
#     load cell gone, nothing else would stop it.
#  4. Taps (Klipper METHOD=tap, nozzle contact) until two in a row agree.
#     Z=0 is their mean.
# XL_EDDY_APPROACH does steps 1 to 3, for the tap calibration.
# bolted_head: a one-tool XL has its head screwed to the carriage (stock
# firmware: one Dwarf = no tool changer).  KlipperXL-Plus knows a picked tool
# only by its dock sensors, so without this it refuses to home Z, and a head
# it did take for picked would be driven to a dock at the end of a print.
# Any failure backs the nozzle off and leaves Z not homed.
#
# Copyright (C) 2026  klipperxl-eddy contributors
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging
from . import probe

SAMPLE_COUNT = 40        # free air samples (0.1 s at 400 per second)
SAMPLE_TIMEOUT = 2.0
MIN_FREQ_RATIO = 0.8     # below this share of the calibrated range = no coil

# Need the load cell: refused before they heat or move anything
LOAD_CELL_COMMANDS = [
    'LOAD_CELL_TEST_TAP', 'XL_LOAD_CELL_REFERENCE', 'CALIBRATE_TOOL_OFFSETS',
    'START_PA_RECORDING', 'PA_RECORD_TEST', 'CALIBRATE_PA',
    'CALIBRATE_PA_FINE', '_PA_TUNE_RUN', 'PA_TUNE_T0', 'PA_TUNE_T1',
    'PA_TUNE_T2', 'PA_TUNE_T3', 'PA_TUNE_T4']
DOCK_COMMANDS = ['DOCK_CALIBRATE']
LOAD_CELL_WIZARDS = ['loadcell', 'offsets', 'pa']


class XLEddyProbe:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        if self.printer.lookup_object('xl_load_cell_probe_router',
                                      None) is not None:
            raise config.error(
                "[xl_eddy_probe]: KlipperXL-Plus's load cell probe is active"
                " again (its installer puts it back on an update). Run"
                " klipperxl-eddy's scripts/install.sh and restart Klipper")
        self.probe_name = 'probe_eddy_current ' + config.get('probe',
                                                             'xl_eddy')
        if not config.has_section(self.probe_name):
            raise config.error("[xl_eddy_probe]: there is no [%s] section"
                               % (self.probe_name,))
        self.eddy = self.printer.load_object(config, self.probe_name)
        eddy_config = config.getsection(self.probe_name)
        self.descend_z = eddy_config.getfloat('descend_z', above=0.)
        self.tap_threshold = eddy_config.getfloat('tap_threshold', 0.)
        z_config = config.getsection('stepper_z')
        self.z_max = z_config.getfloat('position_max')
        self.z_min = probe.lookup_minimum_z(config)
        if self.z_min < -3.:
            raise config.error(
                "[xl_eddy_probe]: position_min of [stepper_z] is %.1f. It"
                " limits how far a missed probe can push the nozzle, so it"
                " must be -3 or higher: put [include xl_eddy.cfg] after"
                " [include kxlplus/xl_base.cfg] in printer.cfg"
                % (self.z_min,))
        self.tool = config.getint('tool', 0, minval=0, maxval=4)
        # no default: getting this wrong drives the head at a dock
        self.bolted_head = config.getboolean('bolted_head')
        # furthest the nozzle may travel past the estimated bed height
        self.max_overtravel = config.getfloat('max_overtravel', 0.8,
                                              minval=0.3, maxval=1.5)
        # largest believable gap between the eddy height and the tap
        self.max_disagreement = config.getfloat(
            'max_disagreement', 0.5, above=0., below=self.max_overtravel)
        self.tap_start_z = config.getfloat('tap_start_z', 3., minval=1.,
                                           maxval=10.)
        # the sensor must read at least this high before the coarse pass
        self.clear_height = config.getfloat('clear_height', 3., minval=1.,
                                            above=self.descend_z)
        self.backoff = config.getfloat('failure_backoff', 5., minval=1.,
                                       maxval=20.)
        self.last_result = {}
        self.gcode.register_command("XL_PROBE_Z", self.cmd_XL_PROBE_Z,
                                    desc="Z home: eddy approach, then taps")
        self.gcode.register_command("XL_EDDY_APPROACH",
                                    self.cmd_XL_EDDY_APPROACH,
                                    desc="Get into place for the tap"
                                    " calibration")
        self.gcode.register_command("XL_EDDY_QUERY", self.cmd_XL_EDDY_QUERY,
                                    desc="Read the eddy sensor (no motion)")
        self.printer.register_event_handler("klippy:connect", self._connect)
    def _connect(self):
        self.toolchanger = self.printer.lookup_object('xl_toolchanger')
        error = self.printer.config_error
        installed = self.toolchanger.get_status(0.)['installed_tools']
        if installed != [self.tool]:
            raise error("[xl_eddy_probe]: one-tool printers only. The sensor"
                        " is on T%d, this printer has %s" % (
                            self.tool, ", ".join("T%d" % t
                                                 for t in installed)))
        # The XL+ wiper macros press on a joint beside the bed that the sensor
        # cannot see: an eddy PROBE there would drive the nozzle into it.
        if self.printer.lookup_object('gcode_macro _KXL_NOZZLE_CLEAN',
                                      None) is not None:
            raise error("[xl_eddy_probe]: the XL+ nozzle wiper macros need the"
                        " load cell. Re-run KlipperXL-Plus's installer and"
                        " answer that no wiper is fitted")
        for cmd in LOAD_CELL_COMMANDS:
            self._refuse(cmd, "needs a load cell. This printer probes with an"
                         " eddy current sensor (klipperxl-eddy)")
        if self.bolted_head:
            self._bolt_head()
        wizards = self.printer.lookup_object('xl_wizards', None)
        if wizards is not None:
            self._guard_wizards(wizards)
    def _refuse(self, cmd, why):
        def handler(gcmd):
            raise gcmd.error("%s %s" % (cmd, why))
        self.gcode.register_command(cmd, None)
        self.gcode.register_command(cmd, handler,
                                    desc="Not available on this printer")
    def _bolt_head(self):
        """T<tool> is always on the carriage; it is never picked or parked."""
        for cmd in DOCK_COMMANDS:
            self._refuse(cmd, "needs a tool changer. This head is bolted on"
                         " (bolted_head in [xl_eddy_probe])")
        dock = self.printer.lookup_object('xl_dock_sensors T%d' % (self.tool,))
        def fix(sensor, state):
            # keep the reading and its time, whatever the hall sensor says
            def update(value, t=0.):
                sensor.time, sensor.raw, sensor.state = t, value, state
            sensor._update = update
        fix(dock.picked, True)
        fix(dock.parked, False)
        def park(gcmd):
            gcmd.respond_info("T%d is bolted on - nothing to park"
                              % (self.tool,))
        self.toolchanger.park = park
    def _guard_wizards(self, wizards):
        orig_start = wizards.start
        def start(name, *args, **kwargs):
            if name in LOAD_CELL_WIZARDS:
                raise self.printer.command_error(
                    "The '%s' wizard needs a load cell" % (name,))
            if name == 'docks' and self.bolted_head:
                raise self.printer.command_error(
                    "The 'docks' wizard needs a tool changer")
            return orig_start(name, *args, **kwargs)
        wizards.start = start
    def get_status(self, eventtime):
        return dict(self.last_result)
    # Sensor reading, no motion: (average frequency, height)
    def _read_sensor(self):
        calibration = self.eddy.calibration
        freqs = []
        done = [False]
        def handle_batch(msg):
            if done[0]:
                return False
            freqs.extend([s[1] for s in msg['data']])
            return True
        self.eddy.add_client(handle_batch)
        end_time = self.reactor.monotonic() + SAMPLE_TIMEOUT
        try:
            while len(freqs) < SAMPLE_COUNT:
                now = self.reactor.monotonic()
                if now > end_time:
                    raise self.printer.command_error(
                        "Eddy sensor: %d readings in %.0f s, needed %d. Check"
                        " its cable and mount; nothing was moved"
                        % (len(freqs), SAMPLE_TIMEOUT, SAMPLE_COUNT))
                self.reactor.pause(now + 0.050)
        finally:
            done[0] = True
        freq = sum(freqs) / len(freqs)
        return freq, calibration.freq_to_height(freq)
    def _is_fileoutput(self):
        return self.eddy.sensor_helper.get_mcu().is_fileoutput()
    def _check_ready(self, gcmd, need_tap=True):
        active = self.toolchanger.get_status(0.)['active_tool']
        if active != self.tool:
            raise gcmd.error("T%d carries the eddy sensor and is not picked"
                             " (XL_PICK TOOL=%d first)" % (self.tool,
                                                           self.tool))
        homed = self.printer.lookup_object('toolhead').get_status(
            self.reactor.monotonic())['homed_axes']
        if 'x' not in homed or 'y' not in homed:
            raise gcmd.error("Home X and Y first (G28 X Y)")
        self.eddy.calibration.verify_calibrated()
        if need_tap and not self.tap_threshold:
            raise gcmd.error("The eddy tap is not calibrated yet: run"
                             " XL_EDDY_APPROACH, then"
                             " PROBE_EDDY_CURRENT_TAP_CALIBRATE")
    def _check_free_air(self, gcmd):
        if self._is_fileoutput():
            return
        freq, height = self._read_sensor()
        cal_freqs, cal_zpos = self.eddy.calibration.get_calibration()
        if freq < min(cal_freqs) * MIN_FREQ_RATIO:
            raise gcmd.error(
                "Eddy sensor reads %.0f Hz, far under its calibrated range"
                " (%.0f Hz and up). Check the coil and"
                " reg_drive_current; nothing was moved" % (freq,
                                                           min(cal_freqs)))
        if height < self.clear_height:
            raise gcmd.error(
                "Eddy sensor already sees metal (%.0f Hz, height %.2f mm)"
                " with the bed lowered. Something is near the coil, or the"
                " calibration does not fit; nothing was moved"
                % (freq, height))
    # Klipper probe helpers
    def _probe(self, params):
        g = self.gcode.create_gcode_command("PROBE", "PROBE", params)
        return probe.run_single_probe(self.eddy, g).bed_z
    def _set_z(self, z):
        toolhead = self.printer.lookup_object('toolhead')
        pos = toolhead.get_position()
        pos[2] = z
        toolhead.set_position(pos, homing_axes="z")
    def _move_z(self, z, speed):
        toolhead = self.printer.lookup_object('toolhead')
        toolhead.manual_move([None, None, z], speed)
        toolhead.wait_moves()
    def cmd_XL_PROBE_Z(self, gcmd):
        speed = gcmd.get_float('SPEED', 5., above=0., maxval=10.)
        tolerance = gcmd.get_float('TOLERANCE', 0.030, above=0.)
        retries = gcmd.get_int('RETRIES', 3, minval=1, maxval=10)
        self._check_ready(gcmd)
        self._run(gcmd, lambda: self._home_z(gcmd, speed, tolerance, retries))
    def cmd_XL_EDDY_APPROACH(self, gcmd):
        # For PROBE_EDDY_CURRENT_TAP_CALIBRATE: its first taps are the ones
        # most likely to miss, so they get the same short travel.
        speed = gcmd.get_float('SPEED', 5., above=0., maxval=10.)
        self._check_ready(gcmd, need_tap=False)
        self._run(gcmd, lambda: self._approach(gcmd, speed))
        gcmd.respond_info(
            "Ready for tap calibration, about %.1f mm above the bed. Z reads"
            " %.1f low, so a missed tap stops %.1f mm past the bed. Raise the"
            " nozzle 3 mm before each further tap (G91, G1 Z3 F300, G90)."
            " G28 Z when finished" % (self.tap_start_z,
                           -(self.z_min + self.max_overtravel),
                           self.max_overtravel))
    def _run(self, gcmd, func):
        self.last_result = {}
        self._check_free_air(gcmd)
        self._near_bed = False
        try:
            func()
        except self.printer.command_error:
            self._abandon()
            raise
    def _abandon(self):
        # Never leave a made-up Z marked homed, or the nozzle on the bed
        if self.printer.is_shutdown():
            return
        toolhead = self.printer.lookup_object('toolhead')
        try:
            if self._near_bed:
                pos = toolhead.get_position()
                self._move_z(pos[2] + self.backoff, 5.)
        except self.printer.command_error:
            logging.exception("xl_eddy_probe: back off failed")
        finally:
            toolhead.get_kinematics().clear_homing_state("z")
    def _approach(self, gcmd, speed):
        """Coarse pass, then renumber Z.  Returns the estimated bed Z."""
        toolhead = self.printer.lookup_object('toolhead')
        # Coarse pass.  The bed height is unknown: allow the full travel.
        self._set_z(self.z_max)
        self._near_bed = True
        bed_z = self._probe({'PROBE_SPEED': "%.3f" % speed, 'SAMPLES': "1"})
        height = toolhead.get_position()[2] - bed_z
        if self._is_fileoutput():
            height = self.descend_z
        if abs(height - self.descend_z) > self.max_disagreement:
            raise gcmd.error(
                "Eddy approach stopped at %.3f mm, expected about %.3f:"
                " sensor or calibration problem" % (height, self.descend_z))
        gcmd.respond_info("Eddy approach: bed is about %.3f mm away"
                          % (height,))
        # Bound the taps: position_min is now max_overtravel under the bed
        bed_z = self.z_min + self.max_overtravel
        self._set_z(bed_z + height)
        self._move_z(bed_z + self.tap_start_z, speed)
        return bed_z
    def _home_z(self, gcmd, speed, tolerance, retries):
        toolhead = self.printer.lookup_object('toolhead')
        bed_z = self._approach(gcmd, speed)
        prev = contact = None
        for attempt in range(retries + 1):
            z = self._probe({
                'METHOD': "tap", 'SAMPLES': "1",
                'SAMPLE_RETRACT_DIST': "%.3f" % self.tap_start_z})
            if self._is_fileoutput():
                z = bed_z
            if abs(z - bed_z) > self.max_disagreement:
                raise gcmd.error(
                    "Tap found the bed %.3f mm %s the eddy estimate (limit"
                    " %.3f). Is the steel sheet on the bed, and the sensor"
                    " calibrated on it?" % (
                        abs(z - bed_z), "above" if z > bed_z else "below",
                        self.max_disagreement))
            gcmd.respond_info("Tap %d: contact %+.4f mm from the eddy estimate"
                              % (attempt + 1, z - bed_z))
            if prev is not None and abs(z - prev) <= tolerance:
                contact = .5 * (z + prev)
                break
            prev = z
        if contact is None:
            raise gcmd.error("Taps did not agree within %.3f mm after %d tries"
                             % (tolerance, retries + 1))
        z_now = toolhead.get_position()[2] - contact
        self._set_z(z_now)
        self.last_result = {'eddy_error': round(contact - bed_z, 4),
                            'taps': attempt + 1}
        gcmd.respond_info("Z homed by tap - nozzle now %.3f mm above the bed"
                          % (z_now,))
    def cmd_XL_EDDY_QUERY(self, gcmd):
        if self._is_fileoutput():
            return
        freq, height = self._read_sensor()
        if not self.eddy.calibration.get_calibration()[0]:
            desc = "not calibrated"
        elif abs(height) >= 99.:
            desc = "out of the calibrated range (%s)" % (
                "far" if height > 0. else "near")
        else:
            desc = "height %.3f mm" % (height,)
        gcmd.respond_info("Eddy sensor: %.1f Hz, %s" % (freq, desc))


def load_config(config):
    return XLEddyProbe(config)
