import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from ferry import change_readings, logbook

NOW = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)


def notice(observed_at: str = '2099-07-04T16:00:00+00:00', **changes: str) -> dict:
    return {'observed_at': observed_at, 'route_code': '301', 'id': 'n1', 'title': 'Sunday 5 July', 'status': 'SAILING',
            'sub_status': 'DISRUPTIONS', 'disruption_reason': 'Weather', 'starts': '2099-07-04T16:00:00.000Z', 'ends': '2099-07-06T00:00:00.000Z',
            'updated_at': observed_at, 'detail': '**Depart** Brodick 07:30 (previously 11:50). Bus from Ardrossan 06:00', **changes}


def sailing(**changes: str | None) -> dict:
    return {'date': '2099-07-05', 'origin': 'Brodick', 'destination': 'Troon', 'departs': '07:30', 'instead_of': '11:50', 'service': 'Troon', **changes}


READ = change_readings.row(notice(), {'sailings': [], 'buses': []})
LOGGED = ['Brodick', 'Troon', '2099-07-05T06:30:00.000Z', '2099-07-05T10:50:00.000Z', 'Troon']


@pytest.mark.parametrize('notices, already, expected', [
    pytest.param([notice()], [], ['2099-07-04T16:00:00+00:00'], id='new notice'),
    pytest.param([notice()], [READ], [], id='already read'),
    pytest.param([notice(), notice('2099-07-04T18:00:00+00:00')], [], ['2099-07-04T18:00:00+00:00'], id='only the latest version'),
    pytest.param([notice(ends='2026-11-29T11:00:00.000Z')], [], [], id='ended'),
    pytest.param([notice(status='SERVICE')], [], [], id='about something other than sailings'),
])
def test_pending(notices, already, expected):
    assert [n['observed_at'] for n in change_readings.pending(notices, already, NOW)] == expected


@pytest.mark.parametrize('said, expected', [
    pytest.param(sailing(), [LOGGED], id='in UK time'),
    pytest.param(sailing(departs='07:45'), [], id='a time the notice does not give'),
    pytest.param(sailing(origin='Ardrossan'), [], id='not to or from Brodick'),
    pytest.param(sailing(date='2099-07-04'), [], id='already left'),
])
def test_checked(said, expected):
    assert change_readings.checked(notice(), {'sailings': [said], 'buses': []})['sailings'] == expected


def fake_client(answer: dict, stop_reason: str = 'end_turn') -> SimpleNamespace:
    return SimpleNamespace(messages=SimpleNamespace(create=lambda **_: SimpleNamespace(
        stop_reason=stop_reason, content=[SimpleNamespace(type='thinking'), SimpleNamespace(type='text', text=json.dumps(answer))],
    )))


ANSWER = {'sailings': [sailing()], 'buses': [{'date': '2099-07-05', 'from': 'Ardrossan', 'departs': '06:00'}]}


@pytest.mark.parametrize('client, logged, changed', [
    pytest.param(fake_client(ANSWER), [([LOGGED], [['Ardrossan', '2099-07-05T05:00:00.000Z']])], 'changed=true\n', id='read'),
    pytest.param(fake_client(ANSWER, 'schema_enforcement_failed'), [], 'changed=false\n', id='an unfinished answer is left to try again'),
    pytest.param(fake_client({**ANSWER, 'sailings': [sailing(date='Sunday')]}), [], 'changed=false\n', id='a bad date is left to try again'),
])
def test_main(tmp_path, monkeypatch, client, logged, changed):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'test')
    monkeypatch.setenv('GITHUB_OUTPUT', str(tmp_path / 'output'))
    monkeypatch.setattr(change_readings.anthropic, 'Anthropic', lambda **_: client)
    logbook.append(tmp_path / 'notices.csv', [notice()])
    logbook.append(tmp_path / 'vessels.csv', [{'observed_at': '', 'route_code': '301', 'vessels': 'MV Alfred'}])

    change_readings.main(tmp_path)

    assert [(json.loads(r['sailings']), json.loads(r['buses'])) for r in logbook.read(tmp_path / 'change_readings.csv')] == logged
    assert (tmp_path / 'output').read_text() == changed
