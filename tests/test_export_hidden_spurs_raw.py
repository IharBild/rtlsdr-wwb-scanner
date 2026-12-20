"""V23.5 (expert review DSP-1, decision of the owner 17.12.2026: variant A): what the clean scan hides on the
screen (the dongle's own spurs, lines, the comb of the kit) comes back in the files for WWB / WSM.

A quiet microphone on k x 14.4 MHz or 480 MHz looks like an own spur: the screen hides it (the owner decided that
on 12.11), but a file that says "free" there makes a coordinator put a second transmitter on it. The screen stays
clean; csv / sdb / sdb2 / sdb3 carry the level as measured (ripple and floor shape are still corrected)."""
import numpy as np

import sim
from wwb_scanner.file_handlers import exporters
from wwb_scanner.scan_objects import Spectrum

CLEAN = {'clean_ripple': True, 'clean_spurs': True, 'clean_floor': True, 'export_spurs_raw': True}


def _air():
    a = sim.Air(noise=0.01, seed=3)
    for k in (17, 18, 19):
        a.tone(28.8e6 * k, 0.003)            # own spurs 489.6 518.4 547.2
    a.tone(510.3e6, 0.05)
    return a


def _scan(monkeypatch, tmpdir, processing=None):
    clean = dict(CLEAN, **(processing or {}))
    scanner, _, _ = sim.run_scan(monkeypatch, tmpdir, 480, 560, gain=29.7, auto_gain=True, clean=clean,
                                 sdr_kwargs={'air': _air(), 'gain_affects': True})
    return scanner.spectrum


def _spectrum(levels, hidden):
    sp = Spectrum()
    f = 100.0 + np.arange(len(levels)) * 0.025
    sp.add_sample_set(frequency=f, dbFS=np.asarray(levels, dtype=np.float64))
    sp.cleanup_info = {'unhidden': [[float(f[i]), float(v)] for i, v in hidden]}
    return sp, f


def test_export_levels_bring_back_the_hidden_points_and_never_lower_a_level():
    sp, f = _spectrum([-100., -100., -100., -100., -100.], [(2, -70.), (3, -120.)])
    got = exporters.export_dbFS(sp)
    assert list(np.round(got, 1)) == [-100., -100., -70., -100., -100.]
    assert list(np.round(sp.sample_data['dbFS'], 1)) == [-100.] * 5          # the screen is not touched


def test_export_levels_without_a_record_are_the_points():
    sp = Spectrum()
    sp.add_sample_set(frequency=np.array([1.0, 1.025]), dbFS=np.array([-90., -91.]))
    assert np.allclose(exporters.export_dbFS(sp), [-90., -91.])


def test_the_grid_of_wwb_shows_the_hidden_point():
    sp, f = _spectrum([-100.] * 40, [(20, -60.)])
    grid, values = exporters.wwb_grid(sp)
    k = int(np.argmin(np.abs(grid - round(f[20] * 1000))))
    assert values[k] > -62. and np.median(values) < -99.


def test_a_scan_exports_its_own_spur_and_shows_it_hidden(monkeypatch, tmpdir):
    from wwb_scanner.file_handlers.importers import BaseImporter
    sp = _scan(monkeypatch, tmpdir)
    assert 518.4 in sp.cleanup_info['spurs_removed']
    f, y = np.asarray(sp.sample_data['frequency']), np.asarray(sp.sample_data['dbFS'])
    j = int(np.argmin(np.abs(f - 518.4)))
    assert y[j] < np.median(y) + 3                                  # on the screen: hidden
    raw = np.asarray(sp.raw_dbFS)
    assert raw[j] > np.median(raw) + 6                              # ... but it was there
    for ext in ('csv', 'sdb2', 'sdb3'):
        p = str(tmpdir.join('spur.' + ext))
        kw = {'frequency_format': 'khz'} if ext == 'csv' else {}
        sp.export_to_file(filename=p, **kw)
        back = BaseImporter.import_file(p)
        fb, yb = np.asarray(back.sample_data.frequency, float), np.asarray(back.sample_data['dbFS'], float)
        i = int(np.argmin(np.abs(fb - 518.4)))
        assert yb[i] > np.median(yb) + 6, (ext, yb[i], np.median(yb))   # in the file: there


def test_the_default_gives_the_clean_file(monkeypatch, tmpdir):
    from wwb_scanner.file_handlers.importers import BaseImporter
    sp = _scan(monkeypatch, tmpdir, {'export_spurs_raw': False})
    assert not sp.cleanup_info.get('unhidden')
    p = str(tmpdir.join('clean.sdb2'))
    sp.export_to_file(filename=p)
    back = BaseImporter.import_file(p)
    fb, yb = np.asarray(back.sample_data.frequency, float), np.asarray(back.sample_data['dbFS'], float)
    i = int(np.argmin(np.abs(fb - 518.4)))
    assert yb[i] < np.median(yb) + 3


def test_the_default_is_off():
    # owner, 20.12.2026: the files for WWB / WSM are as clean as the screen
    from wwb_scanner.scanner import config
    assert config.TESTED['export_spurs_raw'] is False
    assert config.ProcessingConfig.DEFAULTS['export_spurs_raw'] is False
