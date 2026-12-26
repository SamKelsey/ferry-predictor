import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from ferry import changes, logbook, readings

NOW = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)


def sailing(departs: str, origin: str = 'Troon', destination: str = 'Brodick', route_code: str = '301') -> dict:
    return {'observed_at': '2026-11-20T00:00:00+00:00', 'sailing_date': departs[:10], 'route_code': route_code, 'origin': origin,
            'destination': destination, 'departs': departs, 'arrives': '', 'rescheduled_departs': '', 'status': 'SCHEDULED'}


def notice(observed_at: str = '2026-11-29T08:00:00+00:00', ends: str = '2026-11-30T00:00:00.000Z', **changes: str) -> dict:
    return {'observed_at': observed_at, 'route_code': '301', 'id': 'n1', 'title': 'Sunday 29 November', 'status': 'SAILING',
            'sub_status': 'DISRUPTIONS', 'disruption_reason': 'Weather', 'starts': '2026-11-29T06:00:00.000Z', 'ends': ends,
            'updated_at': observed_at, 'detail': 'The 13:40 from Troon is **cancelled**', **changes}


TODAY, TOMORROW = sailing('2026-11-29T13:40:00.000Z'), sailing('2026-11-30T13:40:00.000Z')
READ = readings.row(notice(), [TODAY], {'cancelled': [0], 'running': []})


@pytest.mark.parametrize('notices, already, expected', [
    pytest.param([notice()], [], [('2026-11-29T08:00:00+00:00', [TODAY['departs']])], id='new notice, with only the days it covers'),
    pytest.param([notice()], [READ], [], id='notice already read'),
    pytest.param([notice(), notice('2026-11-29T09:00:00+00:00')], [READ], [('2026-11-29T09:00:00+00:00', [TODAY['departs']])], id='edited notice'),
    pytest.param(
        [notice(ends='2026-12-31T00:00:00.000Z')], [READ], [('2026-11-29T08:00:00+00:00', [TOMORROW['departs']])],
        id='long-running notice, for the days not asked about yet',
    ),
    pytest.param([notice(status='SERVICE')], [], [], id='notice about something other than sailings'),
])
def test_pending(notices, already, expected):
    found = readings.pending(notices, [TODAY, TOMORROW], already, NOW)

    assert [(n['observed_at'], [s['departs'] for s in offered]) for n, offered in found] == expected


def test_question_lists_sailings_in_uk_time():
    summer = sailing('2026-07-05T13:40:00.000Z')

    assert '1. Sun 05 Jul 14:40 Troon to Brodick' in readings.question(notice(), [summer])


@pytest.mark.parametrize('said', [
    pytest.param({'cancelled': [3], 'running': []}, id='a sailing that was not offered'),
    pytest.param({'cancelled': [1], 'running': [1]}, id='a sailing both cancelled and running'),
])
def test_checked_refuses(said):
    with pytest.raises(ValueError):
        readings.checked(said, 2)


def test_a_notice_only_speaks_for_the_other_route_when_it_gives_the_time():
    offered = [TODAY, sailing('2026-11-29T15:20:00.000Z', 'Ardrossan', 'Brodick', '003'), sailing('2026-11-29T18:00:00.000Z', 'Ardrossan', 'Brodick', '003')]
    diverted = notice(detail='All sailings are cancelled, as is the 15:20 from Ardrossan')

    assert readings.own_words(diverted, offered, {'cancelled': [0, 1, 2], 'running': []}) == {'cancelled': [0, 1], 'running': []}
    assert readings.own_words(diverted, offered, {'cancelled': [], 'running': [0, 1]}) == {'cancelled': [], 'running': [0]}


def fake_client(*answers: dict, stop_reason: str = 'end_turn') -> SimpleNamespace:
    waiting = iter(answers)
    return SimpleNamespace(messages=SimpleNamespace(create=lambda **_: SimpleNamespace(
        stop_reason=stop_reason, content=[SimpleNamespace(type='text', text=json.dumps(next(waiting)))],
    )))


@pytest.mark.parametrize('client, logged, changed', [
    pytest.param(fake_client({'cancelled': [1], 'running': []}), ['[["Troon", "Brodick", "2099-11-29T13:40:00.000Z"]]'], 'changed=true\n', id='read'),
    pytest.param(fake_client({'cancelled': [9], 'running': []}), [], 'changed=false\n', id='a bad answer is left to try again'),
    pytest.param(fake_client({'cancelled': [1], 'running': []}, stop_reason='refusal'), [], 'changed=false\n', id='a refusal is left to try again'),
])
def test_main(tmp_path, monkeypatch, client, logged, changed):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test')
    monkeypatch.setenv('GITHUB_OUTPUT', str(tmp_path / 'output'))
    monkeypatch.setattr(readings.anthropic, 'Anthropic', lambda **_: client)
    monkeypatch.setattr(readings, 'covered', lambda *_: [sailing('2099-11-29T13:40:00.000Z')])
    logbook.append(tmp_path / 'notices.csv', [notice()])

    readings.main(tmp_path)

    assert [r['cancelled'] for r in logbook.read(tmp_path / 'readings.csv')] == logged
    assert (tmp_path / 'output').read_text() == changed


@pytest.mark.parametrize('observed_at, expected', [
    pytest.param('2026-11-29T08:00:00+00:00', [], id='moved to that time by the same notice'),
    pytest.param('2026-11-29T07:00:00+00:00', [0], id='moved by an earlier version'),
])
def test_without_changed(observed_at, expected):
    key = ('Troon', 'Brodick', TODAY['departs'])
    change = changes.Change(key, observed_at, ('301', 'n1'), '', None, None, None)

    assert readings.without_changed(notice(), [TODAY], {'cancelled': [0], 'running': []}, {key: change})['cancelled'] == expected
