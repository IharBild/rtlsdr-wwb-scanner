"""The experiment with fewer samples dropped after a retune
(sample_processing.RETUNE_SAMPLES_DISCARDED, tools/settle_experiment.py):
off by default; only the read after the retune of a scan tile changes."""
import os
import subprocess
import sys

import pytest

from wwb_scanner.scanner import sample_processing as sp

import sim

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, 'tools', 'settle_experiment.py')


def _tool():
    import importlib.util
    spec = importlib.util.spec_from_file_location('settle_experiment', TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _reads(monkeypatch, tmpdir):
    """A scan with a clipped carrier (tiles measured again with less gain)."""
    air = sim.Air(noise=0.004).tone(480e6, 1.4)
    sc, sdr, _ = sim.run_scan(monkeypatch, tmpdir, 470., 490., auto_gain=True,
                              sdr_kwargs={'air': air, 'gain_affects': True})
    assert sc.error is None
    return sdr


def test_off_by_default(monkeypatch, tmpdir):
    assert sp.RETUNE_SAMPLES_DISCARDED is None
    sdr = _reads(monkeypatch, tmpdir)
    tile = max(sdr.reads)
    # V23.6 item 7 (owner's decision of 22.12.2026): the default read after a retune is 4096, not 16384
    assert set(sdr.reads) == {sp.NUM_SAMPLES_DISCARDED, sp.RETUNE_SETTLE_DEFAULT, tile}


def test_only_the_read_after_a_retune_changes(monkeypatch, tmpdir, caplog):
    plain = _reads(monkeypatch, tmpdir.mkdir('a'))
    monkeypatch.setattr(sp, 'RETUNE_SAMPLES_DISCARDED', 4096)
    sdr = _reads(monkeypatch, tmpdir.mkdir('b'))
    assert len(sdr.reads) == len(plain.reads)
    assert 4096 in sdr.reads
    # reads after a change of the gain were not measured: they keep the full number
    full = sp.NUM_SAMPLES_DISCARDED
    assert full in sdr.reads
    # V23.6 item 7: the plain run already drops 4096 after a retune, so both kinds of read are counted together
    assert sdr.reads.count(4096) + sdr.reads.count(full) == plain.reads.count(4096) + plain.reads.count(full)
    assert '4096 samples dropped after a retune' in caplog.text


@pytest.mark.parametrize('bad', ['0', '100', '32768', 'x'])
def test_tool_refuses_a_bad_number(bad):
    with pytest.raises(SystemExit):
        _tool().main([bad], run=lambda: pytest.fail('the window was started'))


def test_tool_sets_the_number_and_starts_the_window(monkeypatch):
    monkeypatch.setattr(sp, 'RETUNE_SAMPLES_DISCARDED', None)
    seen = []
    _tool().main([], run=lambda: seen.append(sp.RETUNE_SAMPLES_DISCARDED))
    assert seen == [4096]
    _tool().main(['2048'], run=lambda: seen.append(sp.RETUNE_SAMPLES_DISCARDED))
    assert seen[-1] == 2048


def test_tool_refuses_an_older_program(monkeypatch):
    monkeypatch.delattr(sp, 'RETUNE_SAMPLES_DISCARDED')
    with pytest.raises(SystemExit) as e:
        _tool().main([], run=lambda: pytest.fail('the window was started'))
    assert 'older' in str(e.value)


def test_tool_runs_as_a_script():
    p = subprocess.run([sys.executable, TOOL, 'x'], capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, PYTHONPATH=ROOT))
    assert p.returncode != 0 and 'multiple of 512' in p.stderr
