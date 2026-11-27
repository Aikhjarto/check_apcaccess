#!/usr/bin/python3
# Nagios/Icinga plugin to check a value that apcupsd reports via apcaccess,
# e.g. the battery charge or the remaining runtime of an APC UPS.
#
# Copyright (C) 2023-2026 Thomas Wagner <wagner-thomas@gmx.at>
# SPDX-License-Identifier: GPL-2.0-or-later

import argparse
import os
import shutil
import subprocess
import sys

VERSION = '0.1'

OK, WARNING, CRITICAL, UNKNOWN = range(4)
STATE_NAMES = ('OK', 'WARNING', 'CRITICAL', 'UNKNOWN')

# units of apcaccess that have a perfdata unit of measurement
UOM = {'Percent': '%', 'Seconds': 's'}


def finish(state, msg):
    print(f'APCUPSD {STATE_NAMES[state]} - {msg}')
    sys.exit(state)


class Parser(argparse.ArgumentParser):
    # argparse exits with 2 (CRITICAL) on a usage error; a plugin must
    # report it as UNKNOWN
    def error(self, message):
        self.print_usage(sys.stderr)
        finish(UNKNOWN, message)


def setup_parser():
    parser = Parser(
        prog='check_apcaccess.py',
        description='Checks a field of the status that apcupsd reports via '
                    'apcaccess, e.g. BCHARGE, TIMELEFT or LOADPCT.',
        epilog='By default, lower values are worse (BCHARGE, TIMELEFT): the '
               'check alerts below the thresholds, and -c must not be above '
               '-w. With --high, or when -c is above -w, higher values are '
               'worse (LOADPCT, ITEMP): the check alerts above the '
               'thresholds.')
    parser.add_argument('-H', '--host', default='localhost',
                        help='host that runs apcupsd (default: localhost)')
    parser.add_argument('-p', '--port', default=3551, type=int,
                        help='port of apcupsd (default: 3551)')
    parser.add_argument('-f', '--field', required=True,
                        help='the field of the apcaccess output to check')
    parser.add_argument('-w', '--warning', type=float,
                        help='WARNING threshold')
    parser.add_argument('-c', '--critical', type=float,
                        help='CRITICAL threshold')
    parser.add_argument('--high', action='store_true',
                        help='higher values are worse')
    parser.add_argument('-e', '--apcaccess',
                        help='the apcaccess binary; by default from PATH, '
                             '/usr/sbin or /sbin')
    parser.add_argument('-t', '--timeout', type=int, default=10,
                        help='give up after this many seconds (default: 10)')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='print the apcaccess output to stderr')
    parser.add_argument('-V', '--version', action='version',
                        version=f'%(prog)s {VERSION}')
    return parser


def find_apcaccess():
    path = shutil.which('apcaccess')
    if path:
        return path
    for path in ('/usr/sbin/apcaccess', '/sbin/apcaccess'):
        if os.access(path, os.X_OK):
            return path
    return None


def parse_status(text):
    """Parse the "FIELD : value" lines of apcaccess into a dict."""
    data = {}
    for line in text.splitlines():
        if ':' not in line:
            continue
        field, value = line.split(':', 1)
        data[field.strip()] = value.strip()
    return data


def main():
    args = setup_parser().parse_args()
    w, c = args.warning, args.critical

    high = args.high or (w is not None and c is not None and c > w)
    if w is not None and c is not None:
        if high and w > c:
            finish(UNKNOWN, 'with --high, -w must not be above -c')
        if not high and c > w:
            finish(UNKNOWN, '-c must not be above -w')
    if args.timeout < 1:
        finish(UNKNOWN, 'the timeout must be at least 1 second')

    apcaccess = args.apcaccess or find_apcaccess()
    if not apcaccess:
        finish(UNKNOWN, 'apcaccess not found')
    cmd = [apcaccess, '-h', f'{args.host}:{args.port}', 'status']
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, timeout=args.timeout)
    except OSError as e:
        finish(UNKNOWN, f'cannot run {apcaccess}: {e.strerror}')
    except subprocess.TimeoutExpired:
        finish(UNKNOWN, f'apcaccess did not finish within {args.timeout} '
                        f'seconds')

    if args.verbose:
        print(p.stdout, p.stderr, file=sys.stderr, sep='')
    if p.returncode != 0:
        err = ' '.join(p.stderr.split())
        finish(UNKNOWN, f'apcaccess exited with {p.returncode}'
                        + (f': {err}' if err else ''))

    data = parse_status(p.stdout)
    if args.field not in data:
        finish(UNKNOWN, f'field {args.field} not found in the apcaccess '
                        f'output; available: {", ".join(data) or "none"}')

    text = data[args.field]
    parts = text.split()
    try:
        value = float(parts[0])
    except (IndexError, ValueError):
        if w is not None or c is not None:
            finish(UNKNOWN, f'{args.field} is not a number: {text}')
        finish(OK, f'{args.field}={text}')
    unit = ' '.join(parts[1:])
    shown = f'{value:g}' + (f' {unit}' if unit else '')

    # a threshold N means the range N: when lower is worse, and ~:N when
    # higher is worse
    def perf_range(t):
        if t is None:
            return ''
        return f'~:{t:g}' if high else f'{t:g}:'
    perfdata = (f"'{args.field}'={value:g}{UOM.get(unit, '')};"
                f"{perf_range(w)};{perf_range(c)};;")

    def beyond(t):
        return t is not None and (value > t if high else value < t)
    cmp = '>' if high else '<'
    if beyond(c):
        finish(CRITICAL, f'{args.field}: {shown} {cmp} {c:g}|{perfdata}')
    if beyond(w):
        finish(WARNING, f'{args.field}: {shown} {cmp} {w:g}|{perfdata}')
    finish(OK, f'{args.field}: {shown}|{perfdata}')


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        finish(UNKNOWN, f'{type(e).__name__}: {e}')
