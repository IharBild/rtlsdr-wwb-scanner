"""V23.6 item 7 (owner's decision of 22.12.2026): the RTL-SDR drops 4096 samples after the retune of a scan tile;
``sampling.retune_settle_samples`` changes it (4096-16384; 16384 is the old behaviour). Measured on the owner's RTL-SDR Blog V4 (21.12.2026, tools/qa_v236_hw.py V4):
4096 is 8 % faster and not worse than the noise between two scans. Only the read after a retune changes."""
import pytest

from wwb_scanner.scanner import sample_processing as sp

import sim


def _reads(monkeypatch, tmpdir, **cfg):
    air = sim.Air(noise=0.004).tone(480e6, 1.4)
    sc, sdr, _ = sim.run_scan(monkeypatch, tmpdir, 470., 490., auto_gain=True,
                              sdr_kwargs={'air': air, 'gain_affects': True}, **cfg)
    assert sc.error is None
    return sdr


def test_not_set_is_4096_for_the_rtl_sdr(monkeypatch, tmpdir):
    sdr = _reads(monkeypatch, tmpdir)
    assert sdr.reads.count(4096) >= 1
    assert sdr.reads.count(sp.NUM_SAMPLES_DISCARDED) >= 1      # after a change of the gain: unchanged


def test_16384_is_the_old_behaviour(monkeypatch, tmpdir):
    sdr = _reads(monkeypatch, tmpdir, retune_settle_samples=16384)
    assert 4096 not in sdr.reads
    assert sdr.reads.count(sp.NUM_SAMPLES_DISCARDED) >= 2


def test_an_other_receiver_keeps_the_old_number():
    class Other:
        key = 'airspy_mini'
    assert sp.retune_discard(None, Other()) == sp.NUM_SAMPLES_DISCARDED
    assert sp.retune_discard(None, None) == 4096
    assert sp.retune_discard({'retune_settle_samples': 8192}, Other()) == 8192


def test_set_changes_only_the_read_after_a_retune(monkeypatch, tmpdir):
    plain = _reads(monkeypatch, tmpdir.mkdir('a'), retune_settle_samples=16384)
    sdr = _reads(monkeypatch, tmpdir.mkdir('b'), retune_settle_samples=8192)
    full = sp.NUM_SAMPLES_DISCARDED
    assert len(sdr.reads) == len(plain.reads)
    assert 8192 in sdr.reads
    # reads after a change of the gain were not measured: they keep the full number
    assert full in sdr.reads
    assert sdr.reads.count(8192) + sdr.reads.count(full) == plain.reads.count(full)


@pytest.mark.parametrize('bad', [0, 100, 1023, 1024, 4095, 16385, 'x', True, -4096, 4096.5])
def test_a_bad_value_is_ignored_with_a_warning(monkeypatch, tmpdir, caplog, bad):
    monkeypatch.setattr(sp, '_bad_settle_seen', set())
    sdr = _reads(monkeypatch, tmpdir, retune_settle_samples=bad)
    assert 4096 in sdr.reads     # the default
    assert 'retune_settle_samples' in caplog.text and 'ignored' in caplog.text


def test_the_experiment_variable_wins(monkeypatch, tmpdir):
    monkeypatch.setattr(sp, 'RETUNE_SAMPLES_DISCARDED', 2048)
    sdr = _reads(monkeypatch, tmpdir, retune_settle_samples=8192)
    assert 2048 in sdr.reads and 8192 not in sdr.reads
