"""tools/airspy_settle_run.py: the window with another number of buffers thrown
away after a retune of the Airspy, for an A/B on the hardware."""
import dataclasses
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import airspy_settle_run as tool                     # noqa: E402
from wwb_scanner.receivers import profile as prof   # noqa: E402


@pytest.fixture(autouse=True)
def restored():
    before = dataclasses.asdict(prof.AIRSPY_MINI)
    yield
    object.__setattr__(prof.AIRSPY_MINI, 'settle_samples', before['settle_samples'])


@pytest.mark.parametrize('buffers', [2, 3, 4, 9])
def test_sets_the_airspy_and_leaves_the_rtl(buffers):
    seen = []
    tool.main([str(buffers)], run=lambda: seen.append(prof.AIRSPY_MINI.settle_samples))
    assert seen == [buffers * 65536]
    assert prof.RTL_SDR.settle_samples == 16384


@pytest.mark.parametrize('argv', [[], ['0'], ['-1'], ['abc'], ['3', '4'], ['65']])
def test_a_wrong_number_starts_nothing(argv):
    seen = []
    with pytest.raises(SystemExit):
        tool.main(argv, run=lambda: seen.append(1))
    assert not seen and prof.AIRSPY_MINI.settle_samples == 3 * 65536


def test_a_new_receiver_uses_the_number():
    from fake_airspy import FakeAirspyLib
    from wwb_scanner.receivers.airspy import AirspyReceiver
    got = []

    def run():
        rx = AirspyReceiver(lib=FakeAirspyLib(auto=False))
        got.append(rx.profile.settle_samples)
        rx.close()
    tool.main(['3'], run=run)
    assert got == [3 * 65536]
