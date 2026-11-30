"""V23, stage 7: the device list of the window holds RTL-SDR dongles and
Airspy receivers; the scan settings follow the chosen one (no device used)."""
from test_v181 import _isolated

SETUP = """
    try:
        import wwb_scanner.ui.pyside.qt
    except ImportError:
        print('NO_PYSIDE2'); raise SystemExit(0)
    from wwb_scanner.ui.pyside import device_config as DC

    class R(object):
        serials = ['A']
        def __init__(self, index=None, device_serial=None):
            self.gain_values = [0, 297]
        @classmethod
        def get_device_serial_addresses(cls):
            return list(cls.serials)
        def get_tuner_type(self):
            return 6
        def close(self):
            pass
    DC.RtlSdr = R
    AIR = ['35AC63DC2B1A5A9F']
    DC.airspy_serials = lambda: list(AIR)
    def devices(lst):
        return [(d.driver, d.device_index, d.device_serial) for d in lst._g_devices()]
"""


def run(code):
    import textwrap
    _isolated(textwrap.dedent(SETUP) + textwrap.dedent(code) + "\nprint('ALL_OK')\n")


def test_rtl_dongles_come_first_then_airspy():
    run("""
        lst = DC.DeviceInfoList()
        lst._on_update_devices()
        assert devices(lst) == [('rtlsdr', 0, 'A'), ('airspy', 0, AIR[0])], devices(lst)
        rtl, air = lst._g_devices()
        assert list(rtl.sample_rates) == [] and list(rtl.gains) == [0.0, 29.7]
        assert list(air.gains) == [float(g) for g in range(22)]
        assert list(air.sample_rates) == [3000.0, 6000.0]
        assert air.tuner_type == 'Airspy Mini' and str(air) == 'Airspy Mini - 0 (%s)' % AIR[0]
        AIR[:] = []
        lst._on_update_devices()
        assert devices(lst) == [('rtlsdr', 0, 'A')]
        AIR[:] = ['0000000000000001']
        R.serials = []
        lst._on_update_devices()
        assert devices(lst) == [('airspy', 0, '0000000000000001')]
    """)


def test_a_failing_list_does_not_hide_the_other_kind():
    run("""
        def broken(cls):
            raise IOError('usb error')
        R.get_device_serial_addresses = classmethod(broken)
        lst = DC.DeviceInfoList()
        lst._on_update_devices()
        assert devices(lst) == [('airspy', 0, AIR[0])]
        R.get_device_serial_addresses = classmethod(lambda cls: ['A'])
        def broken_air():
            raise RuntimeError('bad library')
        DC.airspy_serials = broken_air
        lst = DC.DeviceInfoList()
        lst._on_update_devices()
        assert devices(lst) == [('rtlsdr', 0, 'A')]
    """)


def test_scan_settings_follow_the_chosen_device():
    run("""
        from wwb_scanner.ui.pyside import scanner as S
        lst = DC.DeviceInfoList()
        lst._on_update_devices()
        rtl, air = lst._g_devices()
        si = S.ScannerInterface()
        si.scanConfig = S.ScanConfigData()
        si.deviceInfo = rtl
        si.gain, si.sampleRate = 29.7, 2400.
        conf = si.user_scan_config()
        assert 'profile' not in conf.device or conf.device.get('profile') is None
        si.deviceInfo = air
        si.gain, si.sampleRate = 12., 6000.
        conf = si.user_scan_config()
        assert conf.device.profile == 'airspy_mini' and conf.device.gain == 12
        assert conf.device.serial_number == AIR[0] and conf.sampling.sample_rate == 6e6
        assert conf.check() is None, conf.check()
        from wwb_scanner import dongles
        assert dongles.calibration_dir().endswith('sn-' + AIR[0]), dongles.calibration_dir()
        assert 'airspy_mini' in dongles.calibration_dir()
        from wwb_scanner import service
        assert si.start_problem() == '', si.start_problem()
        why = service.start_problem(conf, service.GAIN_CALIBRATION)
        assert why, 'the gain step calibration needs RTL-SDR gain steps'
        print('gain calibration:', why)
        text = si.calibrationInfo()['dongleText']
        assert text == 'Calibrations of the Airspy Mini %s' % AIR[0], text
        assert si.gainText(12., 'airspy') == 'index 12', si.gainText(12., 'airspy')
        assert si.gainText(33.8, 'rtlsdr') == '33.8 dB' and si.gainText(33.8, '') == '33.8 dB'
        info = si.calibrationInfo()
        assert info['floorText'] == 'none for index 12 - the floor is not levelled', info
        assert 'gain index 12' in info['floorTip'] and '12.0 dB' not in info['floorTip'], info
        g, text = si.suggestGain(False)
        assert g == -1. and 'not available for the Airspy Mini' in text, text
        si.deviceInfo = rtl
        assert 'airspy_mini' not in dongles.calibration_dir()
        assert si.calibrationInfo()['dongleText'] == 'Calibrations of the dongle A'
    """)
