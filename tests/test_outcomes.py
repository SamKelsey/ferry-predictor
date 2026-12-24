import json

import pytest

from ferry import outcomes

MORNING = ('Troon', 'Brodick', '2026-11-29T10:15:00.000Z')
EVENING = ('Troon', 'Brodick', '2026-11-29T18:10:00.000Z')


def sailing(observed_at: str, key: tuple[str, str, str], status: str = 'SCHEDULED') -> dict:
    origin, destination, departs = key
    return {'observed_at': observed_at, 'sailing_date': departs[:10], 'route_code': '301', 'origin': origin, 'destination': destination,
            'departs': departs, 'arrives': '', 'rescheduled_departs': '', 'status': status}


def reading(observed_at: str, cancelled: list = [], running: list = [], id: str = 'n1') -> dict:
    return {'observed_at': observed_at, 'route_code': '301', 'id': id, 'title': 'Sunday 29 November',
            'cancelled': json.dumps(cancelled), 'running': json.dumps(running)}


@pytest.mark.parametrize('readings, expected', [
    pytest.param([reading('2026-11-29T08:00:00+00:00', cancelled=[MORNING, EVENING])], {MORNING, EVENING}, id='a notice cancels sailings'),
    pytest.param(
        [reading('2026-11-29T08:00:00+00:00', cancelled=[EVENING]), reading('2026-11-29T09:00:00+00:00', running=[EVENING], id='n2')],
        set(),
        id='a later notice puts a sailing back on',
    ),
    pytest.param(
        [reading('2026-11-29T08:00:00+00:00', cancelled=[EVENING]), reading('2026-11-29T09:00:00+00:00')],
        set(),
        id='an edited notice that drops an upcoming sailing takes its cancellation back',
    ),
    pytest.param(
        [reading('2026-11-29T08:00:00+00:00', cancelled=[MORNING, EVENING]), reading('2026-11-29T12:00:00+00:00', cancelled=[EVENING])],
        {MORNING, EVENING},
        id='an edited notice that drops a departed sailing leaves it cancelled',
    ),
    pytest.param(
        [reading('2026-11-29T08:00:00+00:00', cancelled=[EVENING]), reading('2026-11-29T09:00:00+00:00', id='n2')],
        {EVENING},
        id='another notice that says nothing about a sailing changes nothing',
    ),
    pytest.param(
        [reading('2026-11-29T08:00:00+00:00', cancelled=[EVENING]), reading('2026-11-29T08:00:00+00:00')],
        {EVENING},
        id='reading further days of the same notice keeps what it already cancelled',
    ),
])
def test_cancelled_by_notice(readings, expected):
    assert outcomes.cancelled_by_notice(readings).keys() == expected


def test_cancelled_joins_the_timetable_and_the_notices():
    sailings = [sailing('2026-11-29T00:00:00+00:00', MORNING), sailing('2026-11-29T00:00:00+00:00', EVENING),
                sailing('2026-11-29T07:00:00+00:00', MORNING, 'REMOVED')]
    unlisted = ('Troon', 'Brodick', '2026-11-29T23:00:00.000Z')

    assert outcomes.cancelled(sailings, [reading('2026-11-29T08:00:00+00:00', cancelled=[EVENING, unlisted])]) == {MORNING, EVENING}


def test_a_blank_timetable_is_not_a_day_of_cancellations():
    today, tomorrow = [('Troon', 'Brodick', d) for d in ('2026-11-26T18:10:00.000Z', '2026-11-27T10:15:00.000Z')]
    sailings = [*[sailing('2026-11-25T00:00:00+00:00', s) for s in (today, tomorrow)],
                *[sailing('2026-11-26T14:40:57+00:00', s, 'REMOVED') for s in (today, tomorrow)]]

    assert outcomes.cancelled(sailings, []) == set()
