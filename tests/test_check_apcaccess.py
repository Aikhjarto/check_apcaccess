# Tests for check_apcaccess.py with a fake apcaccess.
#
# Run with: python3 -m unittest discover -s tests -v

import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest

PLUGIN = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      '..', 'check_apcaccess.py')

STATUS = '''\
APC      : 001,036,0868
DATE     : 2026-11-27 10:00:00 +0100
HOSTNAME : ups-host
VERSION  : 3.14.14 (31 May 2016) suse
UPSNAME  : ups1
STATUS   : ONLINE
LINEV    : 230.0 Volts
LOADPCT  : 23.0 Percent
BCHARGE  : 100.0 Percent
TIMELEFT : 45.3 Minutes
ITEMP    : 29.2 C
SELFTEST : NO
END APC  : 2026-11-27 10:00:01 +0100
'''


class CheckApcaccessTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.apcaccess = os.path.join(self.tmp.name, 'apcaccess')
        self.argsfile = os.path.join(self.tmp.name, 'args')
        self.fake_apcaccess(f'cat <<"EOF"\n{STATUS}EOF\n')

    def tearDown(self):
        self.tmp.cleanup()

    def fake_apcaccess(self, body):
        # the fake apcaccess records its arguments, one per line
        with open(self.apcaccess, 'w') as f:
            f.write('#!/bin/sh\n'
                    f'printf "%s\\n" "$@" > "{self.argsfile}"\n'
                    + textwrap.dedent(body))
        os.chmod(self.apcaccess, stat.S_IRWXU)

    def run_plugin(self, *args):
        p = subprocess.run([sys.executable, PLUGIN, '-e', self.apcaccess]
                           + list(args),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, timeout=30)
        return p.returncode, p.stdout.strip(), p.stderr

    def test_low_ok(self):
        rc, out, _ = self.run_plugin('--field', 'BCHARGE', '-w', '50', '-c', '20')
        self.assertEqual(rc, 0, out)
        self.assertEqual(out, "APCUPSD OK - BCHARGE: 100 Percent"
                              "|'BCHARGE'=100%;50:;20:;;")

    def test_low_warning_and_critical(self):
        rc, out, _ = self.run_plugin('--field', 'TIMELEFT', '-w', '60', '-c', '20')
        self.assertEqual(rc, 1, out)
        self.assertEqual(out, "APCUPSD WARNING - TIMELEFT: 45.3 Minutes < 60"
                              "|'TIMELEFT'=45.3;60:;20:;;")
        rc, out, _ = self.run_plugin('--field', 'TIMELEFT', '-w', '60', '-c', '50')
        self.assertEqual(rc, 2, out)
        self.assertIn('CRITICAL - TIMELEFT: 45.3 Minutes < 50|', out)

    def test_high_inferred(self):
        rc, out, _ = self.run_plugin('--field', 'LOADPCT', '-w', '20', '-c', '90')
        self.assertEqual(rc, 1, out)
        self.assertEqual(out, "APCUPSD WARNING - LOADPCT: 23 Percent > 20"
                              "|'LOADPCT'=23%;~:20;~:90;;")

    def test_high_flag(self):
        rc, out, _ = self.run_plugin('--field', 'ITEMP', '--high', '-c', '25')
        self.assertEqual(rc, 2, out)
        self.assertEqual(out, "APCUPSD CRITICAL - ITEMP: 29.2 C > 25"
                              "|'ITEMP'=29.2;;~:25;;")
        rc, out, _ = self.run_plugin('--field', 'ITEMP', '--high', '-w', '40', '-c', '30')
        self.assertEqual(rc, 3, out)
        self.assertIn('with --high, -w must not be above -c', out)

    def test_no_thresholds(self):
        rc, out, _ = self.run_plugin('--field', 'LINEV')
        self.assertEqual(rc, 0, out)
        self.assertEqual(out, "APCUPSD OK - LINEV: 230 Volts|'LINEV'=230;;;;")

    def test_text_field(self):
        rc, out, _ = self.run_plugin('--field', 'STATUS')
        self.assertEqual(rc, 0, out)
        self.assertEqual(out, 'APCUPSD OK - STATUS=ONLINE')
        rc, out, _ = self.run_plugin('--field', 'STATUS', '-w', '1', '-c', '0')
        self.assertEqual(rc, 3, out)
        self.assertIn('STATUS is not a number: ONLINE', out)

    def test_missing_field(self):
        rc, out, _ = self.run_plugin('--field', 'NOPE')
        self.assertEqual(rc, 3, out)
        self.assertIn('field NOPE not found', out)
        self.assertIn('BCHARGE', out)

    def test_apcaccess_arguments(self):
        self.run_plugin('-H', 'ups-host', '-p', '3552', '--field', 'BCHARGE')
        with open(self.argsfile) as f:
            self.assertEqual(f.read().splitlines(),
                             ['-h', 'ups-host:3552', 'status'])

    def test_apcaccess_failure(self):
        self.fake_apcaccess('''\
            echo "Error contacting host localhost port 3551: Connection refused" >&2
            exit 1
            ''')
        rc, out, _ = self.run_plugin('--field', 'BCHARGE')
        self.assertEqual(rc, 3, out)
        self.assertEqual(out, 'APCUPSD UNKNOWN - apcaccess exited with 1: Error '
                              'contacting host localhost port 3551: Connection refused')

    def test_apcaccess_missing(self):
        os.unlink(self.apcaccess)
        rc, out, _ = self.run_plugin('--field', 'BCHARGE')
        self.assertEqual(rc, 3, out)
        self.assertIn('cannot run', out)

    def test_timeout(self):
        self.fake_apcaccess('exec sleep 5\n')
        rc, out, _ = self.run_plugin('--field', 'BCHARGE', '-t', '1')
        self.assertEqual(rc, 3, out)
        self.assertIn('did not finish within 1 seconds', out)

    def test_verbose_goes_to_stderr(self):
        rc, out, err = self.run_plugin('--field', 'BCHARGE', '-v')
        self.assertEqual(rc, 0, out)
        self.assertNotIn('UPSNAME', out)
        self.assertIn('UPSNAME  : ups1', err)

    def test_invalid_thresholds(self):
        rc, out, _ = self.run_plugin('--field', 'BCHARGE', '-w', 'x')
        self.assertEqual(rc, 3, out)
        rc, out, _ = self.run_plugin('--field', 'BCHARGE', '-w', '20', '-c', '50', '--high')
        self.assertEqual(rc, 2, out)

    def test_version(self):
        rc, out, _ = self.run_plugin('-V')
        self.assertEqual(rc, 0)
        self.assertRegex(out, r'^check_apcaccess\.py \d+\.\d+')


if __name__ == '__main__':
    unittest.main()
