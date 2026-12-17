"""Choice of the graphics back end of the window (17.12.2026, expert review GFX-9).

``--graphics=d3d11|opengl|software|warp`` or the variable ``WWB_GRAPHICS`` (the argument wins). ``auto``, nothing, or an
unknown word leave Qt's own choice. A back end that was chosen with Qt's variables (QSG_RHI_BACKEND, QT_QUICK_BACKEND)
is not overridden. Must run before the QApplication is made. ``warp`` is Direct3D 11 on the software renderer of Windows.
"""
import os

_BACKENDS = {
    'd3d11': {'QSG_RHI_BACKEND': 'd3d11'},
    'opengl': {'QSG_RHI_BACKEND': 'opengl'},
    'software': {'QT_QUICK_BACKEND': 'software'},
    'warp': {'QSG_RHI_BACKEND': 'd3d11', 'QSG_RHI_PREFER_SOFT_RENDERER': '1'},
}
_OWN = ('QSG_RHI_BACKEND', 'QT_QUICK_BACKEND')


def apply(argv, environ=None):
    """Returns the name that was applied, or None."""
    env = os.environ if environ is None else environ
    word = str(env.get('WWB_GRAPHICS', '')).strip().lower()
    for a in argv[1:]:
        if str(a).lower().startswith('--graphics='):
            word = str(a).split('=', 1)[1].strip().lower()
    if word not in _BACKENDS or any(env.get(k) for k in _OWN):
        return None
    env.update(_BACKENDS[word])
    return word
