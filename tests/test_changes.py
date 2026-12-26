import json
from datetime import datetime, timezone

import pytest

from ferry import changes

POSTED, EDITED = '2026-11-28T16:00:00+00:00', '2026-11-29T09:00:00+00:00'
NOW = datetime(2026, 11, 29, 10, tzinfo=timezone.utc)
NOTICE = ('003', 'n1')


def at(time: str) -> str:
    return f'2026-11-29T{time}:00.000Z'


def listed(origin: str, destination: str, time: str, observed_at: str = '2026-11-22T00:00:00+00:00', status: str = 'SCHEDULED') -> dict:
    arrives = f'{int(time[:2]) + 1:02}{time[2:]}'
    return {'observed_at': observed_at, 'sailing_date': '2026-11-29', 'route_code': '301' if 'Troon' in (origin, destination) else '003',
            'origin': origin, 'destination': destination, 'departs': at(time), 'arrives': at(arrives), 'rescheduled_departs': '', 'status': status}


def reading(*sailings: tuple, buses: tuple = (), observed_at: str = POSTED) -> dict:
    return {'observed_at': observed_at, 'route_code': '003', 'id': 'n1', 'title': 'Sunday 29 November ', 'model': '', 'prompt_sha256': '',
            'sailings': json.dumps([[o, d, at(t), old and at(old), service] for o, d, t, old, service in sailings]),
            'buses': json.dumps([[port, at(t)] for port, t in buses])}


TIMETABLE = [
    listed('Ardrossan', 'Brodick', '07:00'), listed('Brodick', 'Ardrossan', '08:20'), listed('Brodick', 'Ardrossan', '13:50'),
    listed('Troon', 'Brodick', '10:00'), listed('Brodick', 'Troon', '11:50'), listed('Brodick', 'Troon', '15:30'),
]


@pytest.mark.parametrize('sailings, buses, expected', [
    pytest.param([('Troon', 'Brodick', '10:00', None, 'Troon')], (), [], id='a sailing running as usual'),
    pytest.param(
        [('Troon', 'Brodick', '17:00', None, 'Troon')], (),
        [('17:00', None, None, None, None)], id='an extra sailing',
    ),
    pytest.param(
        [('Brodick', 'Troon', '07:30', '11:50', 'Troon'), ('Brodick', 'Troon', '11:50', '15:30', 'Troon')], (),
        [('07:30', '11:50', None, None, None), ('11:50', '15:30', None, '15:30', None)],
        id='moved into a slot another sailing left',
    ),
    pytest.param(
        [('Troon', 'Brodick', '06:30', '07:00', 'Ardrossan')], (('Ardrossan', '05:30'),),
        [('06:30', '07:00', 'Ardrossan', '07:00', '05:30')], id='leaves from another port',
    ),
    pytest.param(
        [('Brodick', 'Troon', '13:50', None, 'Ardrossan')], (('Troon', '14:40'), ('Troon', '15:30'), ('Ardrossan', '15:00')),
        [('13:50', None, 'Ardrossan', '13:50', '15:30')], id='arrives at another port, with the first bus after it',
    ),
    pytest.param(
        [('Troon', 'Brodick', '11:30', None, 'Ardrossan'), ('Troon', 'Brodick', '16:30', None, 'Ardrossan')], (('Ardrossan', '10:30'),),
        [('11:30', None, 'Ardrossan', '11:30', '10:30'), ('16:30', None, 'Ardrossan', '16:30', None)],
        id='a bus for an earlier sailing',
    ),
])
def test_current(sailings, buses, expected):
    found = changes.current([reading(*sailings, buses=buses)], TIMETABLE, NOW)

    def time(instant):
        return instant and instant[11:16]
    assert [(time(c.key[2]), time(c.moved_from), c.usual_port, c.replaces and time(c.replaces[2]), time(c.bus)) for c in found.values()] == expected


@pytest.mark.parametrize('readings, up, expected', [
    pytest.param([reading(('Brodick', 'Troon', '17:00', None, 'Troon'))], {NOTICE}, ['17:00'], id='notice still up'),
    pytest.param([reading(('Brodick', 'Troon', '09:30', None, 'Troon'), ('Brodick', 'Troon', '17:00', None, 'Troon'))], set(), ['09:30'],
                 id='notice taken down after the first had left'),
    pytest.param(
        [reading(('Brodick', 'Troon', '08:30', None, 'Troon'), ('Brodick', 'Troon', '17:00', None, 'Troon')),
         reading(('Brodick', 'Troon', '18:00', None, 'Troon'), observed_at=EDITED)],
        {NOTICE}, ['08:30', '18:00'], id='edited notice, trimmed of a sailing that had left',
    ),
])
def test_current_follows_the_notice(readings, up, expected):
    assert [key[2][11:16] for key in changes.current(readings, TIMETABLE, NOW, up)] == expected


@pytest.mark.parametrize('since, expected', [
    pytest.param([], ['18:00'], id='not in the timetable'),
    pytest.param([listed('Brodick', 'Troon', '17:00', EDITED)], [], id='added to the timetable since'),
    pytest.param([listed('Brodick', 'Troon', '17:00', EDITED, 'REMOVED')], [], id='dropped from the timetable since'),
    pytest.param([listed('Brodick', 'Troon', '17:00', '2026-11-25T00:00:00+00:00', 'REMOVED')], ['18:00'], id='dropped before the notice'),
])
def test_as_sailings(since, expected):
    sailings = TIMETABLE + since
    changed = changes.current([reading(('Brodick', 'Troon', '17:00', None, 'Troon'))], sailings, NOW)

    assert [r['arrives'][11:16] for r in changes.as_sailings(changed, sailings)] == expected
