"""install.sh / uninstall.sh on throw-away folders, and the bench logger."""
import importlib.util, json, os, pathlib, socket, subprocess, threading
import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
ORIG = '''
gcode.register_command("LOAD_CELL_TEST_TAP", self.a)
gcode.register_command("XL_PROBE_Z", self.b)
gcode.register_command("XL_LOAD_CELL_REFERENCE",
                       self.c)
'''


@pytest.fixture
def box(tmp_path):
    k, x, c = tmp_path / 'klipper', tmp_path / 'kxl', tmp_path / 'config'
    (k / 'klippy/extras').mkdir(parents=True)
    (k / '.git/info').mkdir(parents=True)
    (k / '.git/info/exclude').write_text('')
    (k / 'klippy/extras/probe_eddy_current.py').write_text("'tap_threshold'")
    (x / 'klippy/extras').mkdir(parents=True)
    orig = x / 'klippy/extras/xl_load_cell_probe.py'
    orig.write_text(ORIG)
    for name, line in (('xl_toolchanger', 'def park(self, gcmd):'),
                       ('xl_dock_sensors', 'def _update(self, value, t=0.):'),
                       ('xl_wizards', 'def start(self, name, tools):')):
        (x / 'klippy/extras' / (name + '.py')).write_text('    ' + line)
    (k / 'klippy/extras/xl_load_cell_probe.py').symlink_to(orig)
    (c / 'kxlplus/tools').mkdir(parents=True)
    (c / 'kxlplus/xl_base.cfg').write_text(
        '[xl_load_cell_probe]\n[xl_toolchanger]\n')
    (c / 'kxlplus/tools/t0.cfg').write_text('')
    (c / 'printer.cfg').write_text('[include kxlplus/xl_base.cfg]\n')
    return tmp_path


def run(box, script):
    env = dict(os.environ, KLIPPER_DIR=str(box / 'klipper'),
               KXL_DIR=str(box / 'kxl'), CONFIG_DIR=str(box / 'config'))
    return subprocess.run(['bash', str(REPO / 'scripts' / script)], env=env,
                          capture_output=True, text=True)

def state(box):
    return {str(p.relative_to(box)): (os.readlink(p) if p.is_symlink()
                                      else p.read_text())
            for p in box.rglob('*') if p.is_symlink() or p.is_file()}


def test_install_twice_then_uninstall(box):
    before = state(box)
    first = run(box, 'install.sh')
    assert first.returncode == 0 and '[include xl_eddy.cfg]' in first.stdout
    link = box / 'klipper/klippy/extras/xl_load_cell_probe.py'
    assert link.resolve() == REPO / 'klippy/extras/xl_load_cell_probe.py'
    mine = box / 'config/xl_eddy.cfg'
    mine.write_text('my own values')
    after = state(box)
    assert run(box, 'install.sh').returncode == 0
    assert state(box) == after and mine.read_text() == 'my own values'
    assert run(box, 'uninstall.sh').returncode == 0
    end = state(box)
    del end['config/xl_eddy.cfg']
    before.pop('klipper/.git/info/exclude')
    end.pop('klipper/.git/info/exclude')
    assert end == before

def test_reinstalls_after_a_kxlplus_update(box):
    run(box, 'install.sh')
    link = box / 'klipper/klippy/extras/xl_load_cell_probe.py'
    link.unlink()
    link.symlink_to(box / 'kxl/klippy/extras/xl_load_cell_probe.py')
    assert run(box, 'install.sh').returncode == 0
    assert link.resolve().is_relative_to(REPO)

def changed_module(box):
    p = box / 'kxl/klippy/extras/xl_load_cell_probe.py'
    p.write_text(ORIG + 'gcode.register_command("XL_PROBE_NEW", self.d)\n')
def changed_toolchanger(box):
    (box / 'kxl/klippy/extras/xl_toolchanger.py').write_text('')
def wrong_order(box):
    (box / 'config/kxlplus/xl_base.cfg').write_text(
        '[xl_toolchanger]\n[xl_load_cell_probe]\n')
def two_tools(box):
    (box / 'config/kxlplus/tools/t1.cfg').write_text('')
def old_klipper(box):
    (box / 'klipper/klippy/extras/probe_eddy_current.py').write_text('')
def not_a_link(box):
    p = box / 'klipper/klippy/extras/xl_load_cell_probe.py'
    p.unlink()
    p.write_text('somebody edited this')

@pytest.mark.parametrize('spoil', [changed_module, changed_toolchanger,
                                   wrong_order, two_tools,
                                   old_klipper, not_a_link])
def test_install_refuses_and_changes_nothing(box, spoil):
    spoil(box)
    before = state(box)
    res = run(box, 'install.sh')
    assert res.returncode != 0 and 'REFUSING' in res.stderr
    assert state(box) == before


# ---- bench logger ----------------------------------------------------------
spec = importlib.util.spec_from_file_location('eddy_log',
                                              REPO / 'bench/eddy_log.py')
eddy_log = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eddy_log)

def serve(path, freq, errors=0):
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(path)
    srv.listen(1)
    def loop():
        conn, _ = srv.accept()
        send = lambda m: conn.sendall(json.dumps(m).encode() + b'\x03')
        try:
            conn.recv(4096)
            send({'id': 1, 'result': {'status': {
                'temperature_sensor coil': {'temperature': 24.5}}}})
            conn.recv(4096)
            send({'id': 2, 'result': {'header': ['time', 'frequency', 'z']}})
            while True:
                send({'eddy': 1, 'params': {
                    'data': [[0., freq + d, 0.] for d in (-5., 5.)] * 20,
                    'errors': errors}})
                threading.Event().wait(0.02)
        except OSError:
            pass
    threading.Thread(target=loop, daemon=True).start()

def test_logger_and_report(tmp_path, capsys):
    csv = str(tmp_path / 'b.csv')
    for label, shim, freq in [('tile middle', 0., 3.2e6),
                              ('tile gap', 0., 3.2e6 - 800.),
                              ('shim', 0.2, 3.2e6 - 8000.)]:
        sock = str(tmp_path / (label[-3:] + '.sock'))
        serve(sock, freq)
        eddy_log.main(['--file', csv, '--socket', sock, 'read', label,
                       '--shim', str(shim), '--seconds', '0.3'])
    eddy_log.main(['--file', csv, 'report'])
    out = capsys.readouterr().out
    assert '-40000 Hz per mm' in out and 'Spread over all spots: 0.020' in out

def test_logger_saves_nothing_on_sensor_errors(tmp_path):
    sock, csv = str(tmp_path / 's'), tmp_path / 'b.csv'
    serve(sock, 3.2e6, errors=3)
    with pytest.raises(SystemExit, match='not saved'):
        eddy_log.main(['--file', str(csv), '--socket', sock, 'read', 'x',
                       '--seconds', '0.2'])
    assert not csv.exists()
