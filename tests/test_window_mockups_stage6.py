"""Stitch mockups, stage 6: two themes only (dark and light), the colours of both from the design system."""
import pathlib
import re

QML = pathlib.Path(__file__).resolve().parent.parent / 'wwb_scanner' / 'ui' / 'pyside' / 'qml'


def _token(name):
    text = (QML / 'Theme.qml').read_text(encoding='utf-8')
    m = re.search(r'property color %s: dark \? "(#\w+)" : "(#\w+)"' % name, text)
    assert m, name
    return m.groups()


def test_the_nine_chart_themes_are_gone():
    popup = (QML / 'ThemeSelectPopup.qml').read_text(encoding='utf-8')
    for gone in ('ChartTheme', 'Cerulean', 'Brown Sand', 'High Contrast', 'chartThemeV15', 'combo'):
        assert gone not in popup, gone
    assert 'Dark window' in popup
    graph = (QML / 'Graph.qml').read_text(encoding='utf-8')
    main = (QML / 'main.qml').read_text(encoding='utf-8')
    assert 'chartTheme' not in graph and 'chartTheme' not in main


def test_both_themes_use_the_surfaces_of_the_design_system():
    # (dark, light): shell = surface, plot = surface-container-lowest, side and cards = -low,
    # raised = -high/-container, border = outline-variant, secondary text = on-surface-variant
    assert _token('panel') == ('#0f1418', '#f5faff')
    assert _token('bg') == ('#0a0f12', '#ffffff')
    assert _token('card') == ('#171c20', '#eff4f9')
    assert _token('line') == ('#3e484f', '#bdc8d1')
    assert _token('muted') == ('#bdc8d1', '#3e484f')


def test_the_window_switches_between_dark_and_light_and_back(tmpdir):
    from test_v2215_window import _child, _WINDOW
    _child(_WINDOW + r'''
with open('scan.csv', 'w') as f:
    for i in range(401):
        f.write('%.3f,%.1f\n' % (500 + 0.025 * i, -100))
js('chartWrapper.loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.0)
js('themeSelect.darkWindow = false')
pump(0.8)
assert js('window.darkUi') is False and js('chartWrapper.darkUi') is False
img = win.grabWindow()
assert img.pixelColor(img.width() - 5, img.height() // 2).name() in ('#f5faff', '#eff4f9'), img.pixelColor(img.width() - 5, img.height() // 2).name()
js('themeSelect.darkWindow = true')
pump(0.8)
assert js('window.darkUi') is True
print('child ok', flush=True)
''', tmpdir)
