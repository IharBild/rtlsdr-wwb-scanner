"""scanner-v10 (audit S-2): a failed USB read must not switch the 4.5 V bias tee
on. The patched driver runs on the USB model; needs gcc, git and the sources of
tools/sandbox_setup.sh (DRV_V7_SRC, LIBUSB_SRC)."""
import glob
import os
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
V10 = os.path.join(os.path.dirname(HERE), 'drivers', 'rtlsdr-scanner-v10')
DRV = os.environ.get('DRV_V7_SRC', '')
LIBUSB = os.environ.get('LIBUSB_SRC', '')

pytestmark = pytest.mark.skipif(
    sys.platform == 'win32' or not (os.path.isdir(DRV) and os.path.isdir(LIBUSB)
                                    and shutil.which('gcc') and shutil.which('git') and os.path.isdir(V10)),
    reason='needs gcc, git, DRV_V7_SRC, LIBUSB_SRC and drivers/rtlsdr-scanner-v10')


@pytest.fixture(scope='module')
def lib(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('v10')
    src = str(tmp / 'drv')
    env = dict(os.environ, GIT_COMMITTER_NAME='rtlsdr-wwb-scanner', GIT_COMMITTER_EMAIL='noreply@example.invalid')
    subprocess.run(['git', 'clone', '-q', DRV, src], check=True, timeout=120)
    new = sorted(glob.glob(os.path.join(V10, 'source', 'patches', '001*.patch')))
    if new:
        subprocess.run(['git', '-C', src, 'am', '-q'] + new, check=True, env=env, timeout=120)
    out = str(tmp / 'librtlsdr.so')
    subprocess.run(['gcc', '-O2', '-w', '-shared', '-fPIC', '-Wl,-Bsymbolic', '-o', out,
                    '-I', os.path.join(src, 'include'), '-I', os.path.join(src, 'src'),
                    '-I', os.path.join(LIBUSB, 'libusb'), os.path.join(src, 'src', 'librtlsdr.c')]
                   + sorted(glob.glob(os.path.join(src, 'src', 'tuner_*.c')))
                   + [os.path.join(V10, 'source', 'model', 'mock_libusb.c'), '-lm'], check=True, timeout=300)
    return out


# one scenario per process: the model keeps its registers in globals
PRELUDE = r'''
import ctypes, sys
L = ctypes.CDLL(sys.argv[1])
def var(name):
    return ctypes.c_int.in_dll(L, name)
sys_reg = (ctypes.c_ubyte * 256).in_dll(L, 'mock_sys')
dev = ctypes.c_void_p()
def open_dev():
    assert L.rtlsdr_open(ctypes.byref(dev), 0) == 0
def bias():
    return bool(sys_reg[1] & 1 and sys_reg[3] & 1)     # GPO and GPOE, pin 0
def gpo(pin):
    return bool(sys_reg[1] & (1 << pin))
'''


def run(lib, body):
    r = subprocess.run([sys.executable, '-c', PRELUDE + body, lib], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, universal_newlines=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize('delivered, short', [(0, 0), (0, 1), (7, 0), (9, 0), (9, 1), (255, 0)])
def test_failed_eeprom_read_leaves_the_bias_tee_off(lib, delivered, short):
    # bytes delivered before the failure say "bias tee always on"
    run(lib, '''
var('mock_eeprom_fill').value = 0x00
var('mock_eeprom_ok').value = %d
var('mock_eeprom_short').value = %d
open_dev()
assert not bias(), 'bias tee on'
assert L.rtlsdr_set_bias_tee(dev, 0) == 0 and not bias()
''' % (delivered, short))


def test_eeprom_that_asks_for_the_bias_tee_still_gets_it(lib):
    run(lib, '''
var('mock_eeprom_fill').value = 0x00
open_dev()
assert bias()
assert L.rtlsdr_set_bias_tee(dev, 0) == 0 and bias()     # cannot be switched off, as before
''')


def test_default_eeprom_leaves_the_bias_tee_off(lib):
    run(lib, '''
open_dev()
assert not bias()
assert L.rtlsdr_set_bias_tee(dev, 1) == 0 and bias()
assert L.rtlsdr_set_bias_tee(dev, 0) == 0 and not bias()
''')


@pytest.mark.parametrize('call', ['L.rtlsdr_set_gpio_bit(dev, 5, 1)', 'L.rtlsdr_set_gpio_output(dev, 5)',
                                  'L.rtlsdr_set_gpio_input(dev, 5)', 'L.rtlsdr_set_bias_tee(dev, 0)',
                                  'L.rtlsdr_get_gpio_bit(dev, 0, ctypes.byref(ctypes.c_int()))',
                                  'L.rtlsdr_get_gpio_byte(dev, ctypes.byref(ctypes.c_int()))'])
def test_nothing_is_written_after_a_failed_gpio_read(lib, call):
    run(lib, '''
open_dev()
before = (var('mock_sys_writes').value, bytes(sys_reg))
var('mock_fail_sys_reads').value = 1
assert %s != 0, 'reported success'
assert (var('mock_sys_writes').value, bytes(sys_reg)) == before
''' % call)


@pytest.mark.parametrize('nth', [1, 2, 3])
def test_v4_input_switch_that_failed_is_reported_and_done_again(lib, nth):
    # the upconverter switch of the V4 is GPIO 5: on for UHF, off for HF
    run(lib, '''
open_dev()
freq = lambda f: L.rtlsdr_set_center_freq(dev, ctypes.c_uint32(f))
assert freq(500000000) == 0 and gpo(5)
# the %dth GPIO read of the switch fails, the ones before it pass
var('mock_skip_sys_reads').value = %d
var('mock_fail_sys_reads').value = 1
assert freq(10000000) != 0, 'the failed switch was reported as done'
assert freq(10000000) == 0
assert not gpo(5) and not bias()
''' % (nth, nth - 1))


# -- E-4: the driver does not check the register writes; scanner-v10 counts the failed ones

FAILURES = r'''
def failures():
    n = ctypes.c_uint32(999)
    assert L.rtlsdr_get_write_failures(dev, ctypes.byref(n)) == 0
    return n.value
'''


def test_a_clean_open_and_clean_settings_count_no_failed_write(lib):
    run(lib, FAILURES + '''
open_dev()
assert failures() == 0
assert L.rtlsdr_set_sample_rate(dev, ctypes.c_uint32(2400000)) == 0
assert L.rtlsdr_set_center_freq(dev, ctypes.c_uint32(500000000)) == 0
assert failures() == 0
''')


def test_every_failed_register_write_of_the_open_is_counted(lib):
    # register write 0 is the probe of the driver: it resets the dongle when that fails
    run(lib, FAILURES + '''
nth, missed, fired = var('mock_fail_nth_out'), [], var('mock_out_fired')
i = 0
while True:
    nth.value, fired.value = i, 0
    open_dev()
    hit, n = fired.value, failures()
    nth.value = -1
    L.rtlsdr_close(dev)
    ctypes.memset(sys_reg, 0, 256)
    if not hit:
        break
    if (n > 0) != (i > 0):
        missed.append((i, n))
    i += 1
assert i > 20, i
assert not missed, missed
''')


def test_a_failed_write_of_a_later_setting_is_counted(lib):
    run(lib, FAILURES + '''
open_dev()
var('mock_fail_nth_out').value = 0
L.rtlsdr_set_sample_rate(dev, ctypes.c_uint32(2400000))
assert failures() == 1, failures()
''')
