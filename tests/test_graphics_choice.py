"""V23.4 (expert review GFX-9): the graphics back end can be chosen (--graphics=... or WWB_GRAPHICS), for a PC where
the default one flickers or is slow. Nothing is changed when it is not asked for."""
import pytest

from wwb_scanner.ui.pyside import graphics_choice as gc


def test_nothing_asked_nothing_changed():
    env = {}
    assert gc.apply(['prog'], env) is None and env == {}


@pytest.mark.parametrize('arg,key,value', [('d3d11', 'QSG_RHI_BACKEND', 'd3d11'), ('opengl', 'QSG_RHI_BACKEND', 'opengl'),
                                           ('software', 'QT_QUICK_BACKEND', 'software'),
                                           ('warp', 'QSG_RHI_PREFER_SOFT_RENDERER', '1')])
def test_a_choice_sets_what_qt_reads(arg, key, value):
    env = {}
    assert gc.apply(['prog', '--graphics=' + arg], env) == arg
    assert env[key] == value


def test_warp_is_direct3d_on_the_soft_renderer():
    env = {}
    gc.apply(['prog', '--graphics=warp'], env)
    assert env['QSG_RHI_BACKEND'] == 'd3d11'


def test_the_environment_variable_works_and_the_argument_wins():
    env = {'WWB_GRAPHICS': 'opengl'}
    assert gc.apply(['prog'], env) == 'opengl' and env['QSG_RHI_BACKEND'] == 'opengl'
    env = {'WWB_GRAPHICS': 'opengl'}
    assert gc.apply(['prog', '--graphics=d3d11'], env) == 'd3d11' and env['QSG_RHI_BACKEND'] == 'd3d11'


def test_auto_and_nonsense_change_nothing():
    for word in ('auto', 'banana', ''):
        env = {}
        assert gc.apply(['prog', '--graphics=' + word], env) is None and env == {}


def test_a_back_end_chosen_with_qt_variables_is_left_alone():
    env = {'QSG_RHI_BACKEND': 'vulkan'}
    assert gc.apply(['prog', '--graphics=opengl'], env) is None and env['QSG_RHI_BACKEND'] == 'vulkan'


def test_main_applies_it_before_the_application_is_made():
    import inspect
    from wwb_scanner.ui.pyside import main
    src = inspect.getsource(main.run)
    assert src.index('graphics_choice.apply(') < src.index('QApplication(argv)')
