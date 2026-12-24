"""How far a prediction tends to move before the day of sailing, looked up from where similar past predictions ended up."""
import json
from pathlib import Path

import numpy as np

PERCENTS = np.arange(1, 100)
# How many past predictions, the closest in chance, each range is taken from.
SIMILAR = 300
# The range leaves out a tenth of them at each end, so 8 in 10 ended up inside it.
ENDS = [0.1, 0.9]

# For each number of days ahead, the low and high end for a chance of 1%, 2% and so on up to 99%.
Ranges = dict[int, list[list[float]]]


def build(chances: dict[int, np.ndarray]) -> Ranges:
    """The ranges, from each past sailing's chance of sailing at every number of days ahead. Day 0 is where they ended up."""
    return {lead: _for_lead(at_lead, chances[0]) for lead, at_lead in chances.items() if lead > 0}


def _for_lead(chances: np.ndarray, final: np.ndarray) -> list[list[float]]:
    order = np.argsort(chances, kind='stable')
    chances, final = chances[order], final[order]
    similar = min(SIMILAR, len(chances))
    ends = []
    for percent in PERCENTS:
        first = np.clip(np.searchsorted(chances, percent / 100) - similar // 2, 0, len(chances) - similar)
        ends.append(np.quantile(final[first:first + similar], ENDS))
    # A higher chance never gets a lower range, which evens out noise between neighbours.
    return np.maximum.accumulate(ends).round(2).tolist()


def lookup(ranges: Ranges, lead: int, chance: float) -> list[float] | None:
    """Where a chance usually ends up by the day of sailing, always including the chance itself. None on the day."""
    if lead < 1:
        return None
    low, high = ranges[min(lead, max(ranges))][int(np.clip(round(chance * 100), 1, 99)) - 1]
    return [min(low, chance), max(high, chance)]


def save(ranges: Ranges, path: Path) -> None:
    rows = ',\n'.join(f'"{lead}": {json.dumps(ends)}' for lead, ends in ranges.items())
    path.write_text(f'{{\n{rows}\n}}\n')


def load(path: Path) -> Ranges:
    return {int(lead): ends for lead, ends in json.loads(path.read_text()).items()}
