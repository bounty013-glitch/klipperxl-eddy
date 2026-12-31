"""The BED_MESH_CALIBRATE macro of config/xl_eddy.cfg, rendered as Klipper does."""
import configparser, pathlib, types
import jinja2
import pytest

CFG = pathlib.Path(__file__).resolve().parent.parent / 'config/xl_eddy.cfg'
BED_MESH = types.SimpleNamespace(mesh_min=(30., 30.), mesh_max=(330., 330.))


def render(**params):
    cp = configparser.RawConfigParser(strict=False)
    cp.read(CFG)
    env = jinja2.Environment('{%', '%}', '{', '}')
    printer = types.SimpleNamespace(configfile=types.SimpleNamespace(
        settings=types.SimpleNamespace(bed_mesh=BED_MESH)))
    text = env.from_string(cp['gcode_macro BED_MESH_CALIBRATE']['gcode'])
    lines = [l.strip() for l in text.render(
        printer=printer, params=params).splitlines() if l.strip()]
    assert len(lines) == 1
    cmd, *rest = lines[0].split()
    assert cmd == '_KXL_EDDY_BED_MESH_CALIBRATE'
    return dict(r.split('=', 1) for r in rest)


def test_plain_call_scans_the_configured_area():
    assert render() == {'METHOD': 'scan'}

def test_other_parameters_pass_through():
    assert render(PROFILE='x', METHOD='rapid_scan', ADAPTIVE='1') == {
        'PROFILE': 'x', 'METHOD': 'rapid_scan', 'ADAPTIVE': '1'}

@pytest.mark.parametrize('lo,hi,want_lo,want_hi', [
    ('100,100', '200,250', '100.00,100.00', '200.00,250.00'),
    ('0,0', '360,360', '30.00,30.00', '330.00,330.00'),
    ('340,2', '358,20', '270.00,30.00', '330.00,90.00'),
    ('150,150', '155,151', '150.00,150.00', '210.00,210.00'),
])
def test_area_stays_reachable(lo, hi, want_lo, want_hi):
    out = render(MESH_MIN=lo, MESH_MAX=hi, PROBE_COUNT='4,4')
    assert out == {'MESH_MIN': want_lo, 'MESH_MAX': want_hi,
                   'PROBE_COUNT': '4,4', 'METHOD': 'scan'}
