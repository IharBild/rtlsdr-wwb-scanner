"""21.12.2026: the portable build leaves out the Qt modules the program never loads (tools/portable/wwb_scanner.spec).
Measured in a full run of tools/qa_ui.py (57 checks) under LD_DEBUG: 27 of the 58 Qt libraries of the build were
loaded. This guards the other direction: nothing the program, or the Qt Quick pieces it uses, needs may be dropped."""
import ast
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, 'tools', 'portable', 'wwb_scanner.spec')
QML = os.path.join(ROOT, 'wwb_scanner', 'ui', 'pyside', 'qml')


def _spec_values():
    tree = ast.parse(open(SPEC, encoding='utf-8').read())
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) \
                and node.targets[0].id in ('UNUSED_QML', 'UNUSED_LIB'):
            code = compile(ast.Expression(node.value), SPEC, 'eval')
            found[node.targets[0].id] = eval(code, {'re': re})
    return found['UNUSED_QML'], found['UNUSED_LIB']


def test_the_program_imports_nothing_the_spec_drops():
    unused_qml, _ = _spec_values()
    dropped = [m.replace('/', '.') for m in unused_qml]
    imports = set()
    for name in os.listdir(QML):
        if name.endswith('.qml'):
            for line in open(os.path.join(QML, name), encoding='utf-8'):
                m = re.match(r'\s*import\s+([A-Za-z0-9_.]+)', line)
                if m:
                    imports.add(m.group(1))
    bad = sorted(i for i in imports for d in dropped if i == d or i.startswith(d + '.'))
    assert not bad, bad


def test_the_file_dialog_fallback_keeps_what_it_imports():
    """Qt Quick Dialogs (quickimpl FileDialog.qml / FolderDialog.qml) import Qt.labs.folderlistmodel when no native
    dialog is used."""
    unused_qml, unused_lib = _spec_values()
    assert not any('folderlistmodel' in m.lower() for m in unused_qml)
    for name in ('Qt6LabsFolderListModel.dll', 'libQt6LabsFolderListModel.so.6'):
        assert not unused_lib.search(name), name


def test_the_libraries_the_window_loads_stay():
    _, unused_lib = _spec_values()
    needed = ['Charts', 'ChartsQml', 'Core', 'DBus', 'Gui', 'Network', 'OpenGL', 'OpenGLWidgets', 'Qml', 'QmlCore',
              'QmlMeta', 'QmlModels', 'QmlWorkerScript', 'Quick', 'QuickControls2', 'QuickControls2Basic',
              'QuickControls2BasicStyleImpl', 'QuickControls2Fusion', 'QuickControls2FusionStyleImpl',
              'QuickControls2Impl', 'QuickDialogs2', 'QuickDialogs2QuickImpl', 'QuickDialogs2Utils', 'QuickLayouts',
              'QuickTemplates2', 'Svg', 'Widgets', 'LabsFolderListModel']
    assert not [n for n in needed if unused_lib.search('Qt6%s.dll' % n) or unused_lib.search('libQt6%s.so.6' % n)]


def test_the_libraries_the_run_never_loaded_are_dropped():
    _, unused_lib = _spec_values()
    for n in ('QuickShapes', 'QuickShapesDesignHelpers', 'QuickEffects', 'QuickVectorImage', 'QuickVectorImageHelpers',
              'QuickVectorImageGenerator', 'StateMachine', 'StateMachineQml', 'QuickTest', 'Sql', 'QmlXmlListModel',
              'QmlDesignSupport', 'LabsPlatform', 'LabsSettings', 'LabsQmlModels', 'LabsAnimation'):
        assert unused_lib.search('Qt6%s.dll' % n), n
