"""XL_PROBE_Z against a simulated bed, with faults.

    KLIPPER_DIR=~/klipper pytest tests/test_xl_eddy_probe.py

Uses Klipper's own extras.probe.  The printer, toolhead and sensor are fakes;
`pressed` is how far the nozzle ever went past the real bed surface.
"""
import importlib.util, os, sys, types
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
KLIPPER = os.path.expanduser(os.environ.get('KLIPPER_DIR', '~/klipper'))
sys.path.insert(0, os.path.join(KLIPPER, 'klippy'))
import extras.probe    # noqa: E402  (Klipper's)


def load(name):
    path = os.path.join(HERE, '..', 'klippy', 'extras', name + '.py')
    spec = importlib.util.spec_from_file_location('extras.' + name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules['extras.' + name] = mod
    spec.loader.exec_module(mod)
    return mod

xep = load('xl_eddy_probe')
standin = load('xl_load_cell_probe')


class CommandError(Exception):
    pass

class ConfigError(Exception):
    pass


class GCmd:
    error = CommandError
    def __init__(self, name, params, log):
        self.name, self.params, self.log = name, params, log
    def get_command(self):
        return self.name
    def get(self, k, default=None):
        return self.params.get(k, default)
    def get_float(self, k, default=None, **kw):
        return float(self.params.get(k, default))
    def get_int(self, k, default=None, **kw):
        return int(self.params.get(k, default))
    def respond_info(self, msg):
        self.log.append(msg)


class GCode:
    def __init__(self):
        self.commands, self.log = {}, []
    def register_command(self, cmd, func, desc=None, when_not_ready=False):
        if func is None:
            return self.commands.pop(cmd, None)
        assert cmd not in self.commands
        self.commands[cmd] = func
    def create_gcode_command(self, name, line, params):
        return GCmd(name, params, self.log)
    def run(self, name, **params):
        self.commands[name](GCmd(name, params, self.log))


class Reactor:
    NEVER = 9e9
    def __init__(self):
        self.now, self.on_pause = 0., None
    def monotonic(self):
        return self.now
    def pause(self, until):
        self.now = max(self.now, until)
        if self.on_pause:
            self.on_pause()


class Sim:
    """A bed `gap` mm under the nozzle, and an eddy sensor over it."""
    Z_MIN, Z_MAX = -2., 360.
    def __init__(self, gap=200., **faults):
        self.gap = gap                  # real nozzle to bed distance
        self.z = 0.                     # toolhead position
        self.homed = 'xyz'
        self.pressed = 0.
        self.moves = 0
        self.sensor_error = 0.          # eddy height minus real height
        self.descend_triggers = True
        self.coarse_reading_error = 0.
        self.tap_hits = [True] * 20     # a tap that detects contact
        self.tap_noise = [0.] * 20
        self.free_air = (3.0e6, 99.9)   # frequency, height far from metal
        self.samples = 100
        self.shutdown = False
        self.calibrated = True
        self.__dict__.update(faults)
    def travel(self, dz):
        self.moves += 1
        self.z += dz
        self.gap += dz
        self.pressed = max(self.pressed, -self.gap)
    # toolhead
    def get_position(self):
        return [180., 180., self.z, 0.]
    def set_position(self, pos, homing_axes=""):
        self.z = pos[2]
        self.homed = ''.join(sorted(set(self.homed + homing_axes)))
    def manual_move(self, coord, speed):
        z = coord[2]
        if z < self.Z_MIN or z > self.Z_MAX:
            raise CommandError("Move out of range")
        self.travel(z - self.z)
    def wait_moves(self):
        pass
    def get_status(self, eventtime):
        return {'homed_axes': self.homed}
    def get_kinematics(self):
        return self
    def clear_homing_state(self, axes):
        self.homed = ''.join(a for a in self.homed if a not in axes)


class Eddy:
    """Behaves as PrinterEddyProbe does towards xl_eddy_probe."""
    def __init__(self, sim, reactor, descend_z):
        self.sim, self.reactor, self.descend_z = sim, reactor, descend_z
        self.calibration = self
        self.sensor_helper = self
        self.taps = 0
        self.client = None
        reactor.on_pause = self._stream
    def _stream(self):
        n = self.sim.samples
        if self.client and n:
            f, z = self.sim.free_air
            if not self.client({'data': [(0., f, z)] * min(n, 40)}):
                self.client = None
    def add_client(self, cb):
        self.client = cb
    def get_mcu(self):
        return self
    def is_fileoutput(self):
        return False
    def freq_to_height(self, freq):
        return self.sim.free_air[1]
    def get_calibration(self):
        return ([3.0e6, 3.1e6, 3.3e6], [4., 1., 0.05])
    def verify_calibrated(self):
        if not self.sim.calibrated:
            raise CommandError("Must calibrate probe_eddy_current first")
    # probe session
    def start_probe_session(self, gcmd):
        self.results = []
        return self
    def run_probe(self, gcmd):
        sim = self.sim
        room = sim.z - sim.Z_MIN
        if gcmd.get('METHOD') == 'tap':
            i, self.taps = self.taps, self.taps + 1
            down = sim.gap + 0.10            # overshoot past contact
            if not sim.tap_hits[i] or down > room:
                sim.travel(-room)
                raise CommandError("No trigger on probe after full movement")
            sim.travel(-down)
            contact = sim.z - sim.gap
            sim.travel(float(gcmd.get('SAMPLE_RETRACT_DIST')))
            bed_z = contact + sim.tap_noise[i]
        else:
            down = sim.gap + sim.sensor_error - self.descend_z + 0.02
            if not sim.descend_triggers or down > room:
                sim.travel(-room)
                raise CommandError("No trigger on probe after full movement")
            sim.travel(-down)
            bed_z = (sim.z - sim.gap - sim.sensor_error
                     + sim.coarse_reading_error)
        self.results.append(types.SimpleNamespace(bed_z=bed_z))
    def pull_probed_results(self):
        return self.results
    def end_probe_session(self):
        pass


class Toolchanger:
    def __init__(self, active=0, installed=(0,)):
        self.active, self.installed = active, list(installed)
    def get_status(self, eventtime):
        return {'active_tool': self.active, 'installed_tools': self.installed}
    def park(self, gcmd):
        raise AssertionError("drove the head to a dock")


class Hall:
    def __init__(self):
        self.state = self.raw = None
        self.time = 0.
    def _update(self, value, t=0.):
        self.state = value > 1000


class Dock:
    def __init__(self):
        self.picked, self.parked = Hall(), Hall()


class Wizards:
    def __init__(self):
        self.started = []
    def start(self, name, tools, params=None):
        self.started.append(name)


class Printer:
    command_error = CommandError
    config_error = ConfigError
    def __init__(self, sim):
        self.sim, self.handlers = sim, {}
        self.reactor, self.gcode = Reactor(), GCode()
        self.objects = {'gcode': self.gcode, 'toolhead': sim,
                        'xl_toolchanger': Toolchanger(),
                        'xl_dock_sensors T0': Dock()}
    def get_reactor(self):
        return self.reactor
    def lookup_object(self, name, *default):
        if default:
            return self.objects.get(name, default[0])
        return self.objects[name]
    def load_object(self, config, name):
        if name not in self.objects:
            self.objects[name] = Eddy(self.sim, self.reactor, 0.5)
        return self.objects[name]
    def register_event_handler(self, event, cb):
        self.handlers.setdefault(event, []).append(cb)
    def is_shutdown(self):
        return self.sim.shutdown


class Config:
    error = ConfigError
    def __init__(self, printer, name, sections):
        self.printer, self.name, self.sections = printer, name, sections
        self.used = set()
    def get_printer(self):
        return self.printer
    def get_name(self):
        return self.name
    def has_section(self, name):
        return name in self.sections
    def getsection(self, name):
        return Config(self.printer, name, self.sections)
    def get(self, option, default=None, **kw):
        self.used.add(option)
        return self.sections.get(self.name, {}).get(option, default)
    def getfloat(self, option, default=None, **kw):
        return float(self.get(option, default))
    def getint(self, option, default=None, **kw):
        return int(self.get(option, default))
    def getboolean(self, option):
        value = self.get(option)
        if value is None:
            raise ConfigError("Option '%s' must be specified" % (option,))
        return value
    def get_prefix_options(self, prefix):
        return [o for o in self.sections[self.name] if o.startswith(prefix)]


def build(sim=None, tap_threshold=1500., connect=True, objects=(),
          position_min=-2., **opts):
    opts.setdefault('bolted_head', True)
    sim = sim or Sim()
    printer = Printer(sim)
    printer.objects.update(objects)
    for cmd in ('CALIBRATE_PA', 'CALIBRATE_TOOL_OFFSETS'):
        printer.gcode.commands[cmd] = lambda gcmd: sim.travel(-1.)
    config = Config(printer, 'xl_eddy_probe', {
        'xl_eddy_probe': opts,
        'probe_eddy_current xl_eddy': {'descend_z': 0.5,
                                       'tap_threshold': tap_threshold},
        'stepper_z': {'position_min': position_min, 'position_max': 360.}})
    obj = xep.XLEddyProbe(config)
    if connect:
        for cb in printer.handlers['klippy:connect']:
            cb()
    return sim, printer, obj


def fails(printer, match):
    with pytest.raises(CommandError, match=match):
        printer.gcode.run('XL_PROBE_Z')


# ---- working ---------------------------------------------------------------
@pytest.mark.parametrize('gap', [10., 60., 200., 359.])
def test_homes_from_any_bed_height(gap):
    sim, printer, obj = build(Sim(gap=gap))
    printer.gcode.run('XL_PROBE_Z')
    assert sim.z == pytest.approx(sim.gap, abs=1e-6)
    assert 'z' in sim.homed and sim.pressed < 0.11

@pytest.mark.parametrize('drift', [-0.35, -0.2, 0.2, 0.35])
def test_sensor_drift_does_not_move_the_datum(drift):
    sim, printer, obj = build(Sim(sensor_error=drift))
    printer.gcode.run('XL_PROBE_Z')
    assert sim.z == pytest.approx(sim.gap, abs=1e-6)
    assert obj.get_status(0.)['eddy_error'] == pytest.approx(drift, abs=0.001)

def test_retries_until_two_taps_agree():
    sim, printer, obj = build(Sim(tap_noise=[0.1, 0., 0.01, 0.]))
    printer.gcode.run('XL_PROBE_Z')
    assert obj.get_status(0.)['taps'] == 3
    assert sim.z == pytest.approx(sim.gap, abs=0.006)

# ---- refused before anything moves -----------------------------------------
@pytest.mark.parametrize('faults,match', [
    ({'homed': 'z'}, 'Home X and Y'),
    ({'calibrated': False}, 'Must calibrate'),
    ({'samples': 0}, 'readings'),
    ({'free_air': (1.0e6, 99.9)}, 'far under'),
    ({'free_air': (3.2e6, 0.7)}, 'already sees metal'),
    ({'free_air': (3.9e6, -99.9)}, 'already sees metal'),
])
def test_refused_without_motion(faults, match):
    sim, printer, obj = build(Sim(**faults))
    fails(printer, match)
    assert sim.moves == 0

def test_refused_when_tap_not_calibrated():
    sim, printer, obj = build(tap_threshold=0.)
    fails(printer, 'tap is not calibrated')
    assert sim.moves == 0

def test_refused_when_tool_not_picked():
    sim, printer, obj = build(
        objects={'xl_toolchanger': Toolchanger(active=-1)})
    fails(printer, 'not picked')
    assert sim.moves == 0

@pytest.mark.parametrize('cmd', ['CALIBRATE_PA', 'CALIBRATE_TOOL_OFFSETS',
                                 'PA_TUNE_T0', 'XL_LOAD_CELL_REFERENCE'])
def test_load_cell_commands_refused_without_motion(cmd):
    sim, printer, obj = build()
    with pytest.raises(CommandError, match='needs a load cell'):
        printer.gcode.run(cmd)
    assert sim.moves == 0

def test_load_cell_wizards_refused_others_run():
    wiz = Wizards()
    build(objects={'xl_wizards': wiz})
    for name in ('loadcell', 'offsets', 'pa'):
        with pytest.raises(CommandError, match='needs a load cell'):
            wiz.start(name, [0])
    wiz.start('pid', [0])
    assert wiz.started == ['pid']

# ---- bolted head -----------------------------------------------------------
def test_bolted_head_is_always_picked_and_never_parks():
    sim, printer, obj = build()
    dock = printer.objects['xl_dock_sensors T0']
    dock.picked._update(0, 5.)          # the sensors see no magnet at all
    dock.parked._update(4000, 5.)       # ... or claim it is docked
    assert dock.picked.state is True and dock.parked.state is False
    assert (dock.picked.time, dock.picked.raw) == (5., 0)
    printer.objects['xl_toolchanger'].park(GCmd('XL_PARK', {}, []))
    assert sim.moves == 0

def test_bolted_head_refuses_dock_calibration():
    wiz = Wizards()
    sim, printer, obj = build(objects={'xl_wizards': wiz})
    with pytest.raises(CommandError, match='needs a tool changer'):
        printer.gcode.run('DOCK_CALIBRATE')
    with pytest.raises(CommandError, match='needs a tool changer'):
        wiz.start('docks', [])

def test_docking_head_keeps_its_sensors_and_parking():
    sim, printer, obj = build(bolted_head=False)
    dock = printer.objects['xl_dock_sensors T0']
    dock.picked._update(0)
    assert dock.picked.state is False
    assert 'DOCK_CALIBRATE' not in printer.gcode.commands
    with pytest.raises(AssertionError, match='drove'):
        printer.objects['xl_toolchanger'].park(None)

def test_bolted_head_must_be_stated():
    with pytest.raises(ConfigError, match='bolted_head'):
        build(bolted_head=None)

# ---- faults while moving: bounded, backed off, Z not homed -----------------
@pytest.mark.parametrize('faults,match', [
    ({'tap_hits': [False]}, 'No trigger'),
    ({'tap_hits': [True, False]}, 'No trigger'),
    ({'tap_noise': [0., .1, 0., .1]}, 'did not agree'),
    ({'sensor_error': 0.45, 'tap_noise': [.1, .1]}, 'steel sheet'),
    ({'coarse_reading_error': 0.7}, 'expected about'),
])
@pytest.mark.parametrize('overtravel', [0.6, 0.8])
def test_fault_is_bounded(faults, match, overtravel):
    sim, printer, obj = build(Sim(**faults), max_overtravel=overtravel)
    fails(printer, match)
    drift = abs(faults.get('sensor_error', 0.))
    assert sim.pressed <= overtravel + drift + 1e-6
    assert sim.gap > 3.                     # backed off the bed
    assert 'z' not in sim.homed

def test_missed_tap_with_the_eddy_reading_high():
    # the eddy thinks the bed is 0.4 further away than it is
    sim, printer, obj = build(Sim(sensor_error=0.4, tap_hits=[False]))
    fails(printer, 'No trigger')
    assert sim.pressed <= 0.8 + 0.4 + 1e-6

def test_calibration_taps_are_bounded():
    sim, printer, obj = build(Sim(tap_hits=[False]), tap_threshold=0.)
    printer.gcode.run('XL_EDDY_APPROACH')
    assert sim.gap == pytest.approx(3., abs=0.001)
    # a missed tap, as PROBE_EDDY_CURRENT_TAP_CALIBRATE TAP=guess would do
    eddy = printer.objects['probe_eddy_current xl_eddy']
    with pytest.raises(CommandError, match='No trigger'):
        eddy.run_probe(GCmd('PROBE', {'METHOD': 'tap'}, []))
    assert 0.79 < sim.pressed < 0.81

def test_no_moves_after_a_shutdown():
    sim, printer, obj = build(Sim(shutdown=True, tap_hits=[False]))
    fails(printer, 'No trigger')
    assert sim.gap < 0.                     # still where it stopped

def test_known_limit_sensor_that_never_triggers():
    # NOT protected: a sensor that answers normally in free air but never
    # reacts to the bed (no steel sheet) travels the whole way.  This test
    # records the limit; docs/SAFETY.md tells the user.
    sim, printer, obj = build(Sim(gap=50., descend_triggers=False))
    fails(printer, 'No trigger')
    assert sim.pressed > 100.
    assert 'z' not in sim.homed

# ---- configuration ---------------------------------------------------------
def test_original_load_cell_module_is_detected():
    with pytest.raises(ConfigError, match='load cell probe is active'):
        build(objects={'xl_load_cell_probe_router': object()})

def test_more_than_one_tool_refused():
    with pytest.raises(ConfigError, match='one-tool'):
        build(objects={'xl_toolchanger': Toolchanger(installed=(0, 1))})

def test_nozzle_wiper_refused():
    with pytest.raises(ConfigError, match='wiper'):
        build(objects={'gcode_macro _KXL_NOZZLE_CLEAN': object()})

def test_wrong_include_order_refused():
    # KlipperXL-Plus's -9 won over xl_eddy.cfg's -2
    with pytest.raises(ConfigError, match='position_min'):
        build(position_min=-9.)

def test_standin_needs_the_eddy_config():
    printer = Printer(Sim())
    with pytest.raises(ConfigError, match='uninstall.sh'):
        standin.load_config(Config(printer, 'xl_load_cell_probe',
                                   {'xl_load_cell_probe': {}}))

def test_standin_reads_every_option():
    printer = Printer(Sim())
    name = 'xl_load_cell_probe T0'
    config = Config(printer, name, {
        name: {'dout_pin': 'x', 'counts_per_gram': '52.083'},
        'xl_eddy_probe': {}})
    standin.load_config_prefix(config)
    assert config.used == {'dout_pin', 'counts_per_gram'}
