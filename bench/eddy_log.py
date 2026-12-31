#!/usr/bin/env python3
"""Bench test logger for the eddy sensor.  Reads only; moves nothing.

    eddy_log.py read LABEL [--shim MM]     average the sensor for 3 s
    eddy_log.py report                     what the readings mean

Take readings over several spots with the sled flat on the sheet, and at one
spot with feeler gauges under the sled (--shim 0.1, --shim 0.2, --shim 0.5).
The shims turn Hz into mm, so the report can say how flat the bed looks.
"""
import argparse, csv, json, os, socket, statistics, sys, time

SOCKET = os.path.expanduser('~/printer_data/comms/klippy.sock')
FIELDS = ['time', 'label', 'shim_mm', 'freq_hz', 'noise_hz', 'samples',
          'coil_c']


class Klippy:
    def __init__(self, path):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5.)
        self.sock.connect(path)
        self.buf = b''
    def send(self, msg_id, method, params):
        self.sock.sendall(json.dumps({'id': msg_id, 'method': method,
                                      'params': params}).encode() + b'\x03')
    def recv(self):
        while b'\x03' not in self.buf:
            data = self.sock.recv(65536)
            if not data:
                raise SystemExit("Klipper closed the connection")
            self.buf += data
        msg, self.buf = self.buf.split(b'\x03', 1)
        msg = json.loads(msg)
        if 'error' in msg:
            raise SystemExit("Klipper: %s" % (msg['error'].get('message'),))
        return msg


def measure(path, seconds):
    k = Klippy(path)
    k.send(1, 'objects/query',
           {'objects': {'temperature_sensor coil': ['temperature']}})
    temp = k.recv()['result']['status']['temperature_sensor coil'][
        'temperature']
    k.send(2, 'ldc1612/dump_ldc1612',
           {'sensor': 'xl_eddy', 'response_template': {'eddy': 1}})
    freqs, errors, end = [], 0, None
    while end is None or time.monotonic() < end:
        msg = k.recv()
        if msg.get('eddy') != 1:
            continue
        end = end or time.monotonic() + seconds
        freqs += [s[1] for s in msg['params']['data']]
        errors = msg['params'].get('errors', 0)
    if errors:
        raise SystemExit("%d sensor errors while reading - not saved" % errors)
    if len(freqs) < 100:
        raise SystemExit("only %d readings - not saved" % len(freqs))
    return (statistics.fmean(freqs), statistics.stdev(freqs), len(freqs),
            temp)


def report(rows):
    flat = [r for r in rows if r['shim_mm'] == 0.]
    shims = sorted((r['shim_mm'], r['freq_hz']) for r in rows
                   if r['shim_mm'] > 0.)
    if len(flat) < 2 or not shims:
        return ("Need at least two spots without a shim, and one reading with"
                " a shim (same spot as the first reading).")
    # slope from the first flat reading to the thinnest shim, same spot
    shim, freq = shims[0]
    slope = (freq - flat[0]['freq_hz']) / shim
    if slope >= 0.:
        return ("The frequency did not fall with the sensor %.2f mm further"
                " away: something is wrong with the set-up." % shim)
    out = ["%.0f Hz per mm at this height" % slope]
    for r in flat:
        out.append("%-24s %+.3f mm  noise %.4f mm  coil %.1f C" % (
            r['label'], (r['freq_hz'] - flat[0]['freq_hz']) / slope,
            abs(r['noise_hz'] / slope), r['coil_c']))
    mm = [(r['freq_hz'] - flat[0]['freq_hz']) / slope for r in flat]
    out.append("Spread over all spots: %.3f mm" % (max(mm) - min(mm)))
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--file', default='eddy_bench.csv')
    p.add_argument('--socket', default=SOCKET)
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('read')
    r.add_argument('label')
    r.add_argument('--shim', type=float, default=0.)
    r.add_argument('--seconds', type=float, default=3.)
    sub.add_parser('report')
    a = p.parse_args(argv)
    if a.cmd == 'read':
        freq, noise, n, temp = measure(a.socket, a.seconds)
        new = not os.path.exists(a.file)
        with open(a.file, 'a', newline='') as f:
            w = csv.writer(f)
            if new:
                w.writerow(FIELDS)
            w.writerow([time.strftime('%Y-%m-%d %H:%M:%S'), a.label, a.shim,
                        "%.1f" % freq, "%.1f" % noise, n, "%.1f" % temp])
        print("%s: %.1f Hz, noise %.1f Hz, coil %.1f C" % (a.label, freq,
                                                           noise, temp))
        return
    with open(a.file, newline='') as f:
        rows = [dict(row, **{k: float(row[k]) for k in FIELDS[2:]})
                for row in csv.DictReader(f)]
    print(report(rows))


if __name__ == '__main__':
    main()
