import numpy as np
import pytest

from ferry import ranges

RANGES = {lead: [[0.2, 0.8]] * 99 for lead in range(1, 8)}


def test_build_takes_the_middle_of_where_similar_predictions_ended_up():
    # 1,000 predictions near 30% that ended up evenly spread from 0% to 50%, and 1,000 near 90% that never moved.
    early = np.concatenate([np.linspace(0.29, 0.31, 1000), np.full(1000, 0.9)])
    final = np.concatenate([np.tile(np.linspace(0, 0.5, 100), 10), np.full(1000, 0.9)])

    built = ranges.build({0: final, 5: early})

    assert built.keys() == {5}
    assert built[5][30 - 1] == pytest.approx([0.05, 0.45], abs=0.01)
    assert built[5][95 - 1] == [0.9, 0.9]


@pytest.mark.parametrize('lead, chance, expected', [
    pytest.param(3, 0.5, [0.2, 0.8], id='range for its days ahead'),
    pytest.param(3, 0.9, [0.2, 0.9], id='always includes the chance itself'),
    pytest.param(9, 0.5, [0.2, 0.8], id='beyond a week uses the longest'),
    pytest.param(0, 0.5, None, id='nothing left to move on the day'),
])
def test_lookup(lead, chance, expected):
    assert ranges.lookup(RANGES, lead, chance) == expected


def test_ranges_survive_saving(tmp_path):
    ranges.save(RANGES, tmp_path / 'ranges.json')

    assert ranges.load(tmp_path / 'ranges.json') == RANGES
