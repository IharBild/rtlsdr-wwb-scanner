"""A receiver plugged in or swapped while the program runs is found without a
restart (owner, 08.12.2026): the list of receivers is read again when the
Receiver window or its list is opened and at Start, not only at program start.
No device is used."""
from test_v181 import _isolated

CODE = """
    import os, tempfile
    os.environ['HOME'] = os.environ['USERPROFILE'] = tempfile.mkdtemp(prefix='plug_')
    try:
        from wwb_scanner.ui.pyside import main as M
    except ImportError:
        print('NO_PYSIDE2'); raise SystemExit(0)
    from wwb_scanner.ui.pyside.qt import QtCore, QtQml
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
    AIR = []
    DC.airspy_serials = lambda: list(AIR)
    SERIAL = '35AC63DC2B1A5A9F'

    app = M.QApplication(['t'])
    app.setOrganizationName(M.ORG_NAME); app.setApplicationName(M.APP_NAME)
    M.setup_settings()
    engine = QtQml.QQmlApplicationEngine()
    engine.setBaseUrl(str(M.QML_PATH))
    engine.addImportPath(str(M.QML_PATH))
    engine.addImportPath(M.qt.compat_qml_dir(M.QML_PATH))
    M.register_qml_types()
    engine.load(str(M.QML_PATH / 'main.qml'))
    win = engine.rootObjects()[0]
    popup = win.findChild(QtCore.QObject, 'deviceConfigPopup')
    combo = win.findChild(QtCore.QObject, 'deviceSelect')

    def js(expr):
        e = QtQml.QQmlExpression(QtQml.qmlContext(popup), popup, expr)
        value = e.evaluate()
        value = value[0] if isinstance(value, tuple) else value
        assert not e.hasError(), e.error().toString()
        return value
    def pump():
        for _ in range(20):
            app.processEvents()
    def chosen():
        return js("device ? device.driver + ' ' + device.device_serial : ''")

    pump()
    assert combo.property('count') == 1 and chosen() == 'rtlsdr A', chosen()

    # a second receiver is plugged in: opening the Receiver window finds it
    AIR[:] = [SERIAL]
    js('open()'); pump()
    assert combo.property('count') == 2, combo.property('count')
    assert chosen() == 'rtlsdr A', 'the choice of the user stays'
    js('accept()'); pump()

    # the chosen one is pulled out: the other one is used, and the window says so
    R.serials = []
    js('refreshDevices()'); pump()
    assert combo.property('count') == 1 and chosen() == 'airspy ' + SERIAL, chosen()
    assert js('deviceDriver') == 'airspy' and js('airspy') is True

    # and back
    R.serials = ['A']
    AIR[:] = []
    js('refreshDevices()'); pump()
    assert chosen() == 'rtlsdr A' and js('deviceDriver') == 'rtlsdr', chosen()

    # while the receiver is in use nothing is listed or opened
    popup.setProperty('busy', True)
    AIR[:] = [SERIAL]
    js('refreshDevices()'); pump()
    assert combo.property('count') == 1, 'listed during a scan'
    popup.setProperty('busy', False)

    # the list is read when it is dropped down (plugged in while the window is open)
    AIR[:] = []
    js('open()'); pump()
    assert combo.property('count') == 1
    AIR[:] = [SERIAL]
    drop = QtQml.QQmlExpression(QtQml.qmlContext(combo), combo, 'popup.open()')
    drop.evaluate(); pump()
    assert not drop.hasError() and combo.property('count') == 2, combo.property('count')
    QtQml.QQmlExpression(QtQml.qmlContext(combo), combo, 'popup.close()').evaluate(); pump()
    js('accept()'); pump()

    # Cancel does not bring back a receiver that was pulled out meanwhile
    js('open()'); pump()
    R.serials = []
    js('refreshDevices()'); pump()
    js('reject()'); pump()
    assert chosen() == 'airspy ' + SERIAL, chosen()
    print('ALL_OK')
"""


def test_a_swapped_receiver_is_found_without_a_restart():
    _isolated(CODE)


def test_start_reads_the_list_again():
    import io, os
    import wwb_scanner
    qml = os.path.join(os.path.dirname(wwb_scanner.__file__), 'ui', 'pyside', 'qml', 'main.qml')
    src = io.open(qml, encoding='utf-8').read()
    start = src[src.index('onScannerState'):src.index('scanner.start();')]
    assert 'device_config.refreshDevices();' in start and '!device_config.device' not in start
    assert 'busy: scanControls.scanRunning || scanner.scaleChecking' in src
