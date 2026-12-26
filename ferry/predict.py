import hashlib
import json
import sys
from collections.abc import Collection
from dataclasses import asdict, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ferry import calmac, changes, features, history, logbook, model, openmeteo, outcomes, ranges
from ferry.routes import PORT_PAIRS, ROUTE_CODES

DAYS_AHEAD = 8
LOG_KEY = ('origin', 'destination', 'departs')
SEVERITY = ['NORMAL', 'BE_AWARE', 'DISRUPTIONS', 'ALL_SAILINGS_CANCELLED']


def main(model_path: Path, out_path: Path, log_path: Path | None, data_dir: Path | None = None) -> None:
    """Predicts the next days' sailings into `out_path`, learning recent cancellations from the poll's logs in `data_dir` if given."""
    now = datetime.now(timezone.utc)
    generated_at = now.isoformat(timespec='seconds')
    today = datetime.now(ZoneInfo('Europe/London')).date()
    end = today + timedelta(days=DAYS_AHEAD)
    notices = {code: calmac.route(code).notices for code in ROUTE_CODES}
    found = [s for origin, destination in PORT_PAIRS for s in calmac.sailings(origin, destination, today, end)]
    logged_sailings = logbook.read(data_dir / 'sailings.csv') if data_dir else []
    logged_notices = logbook.read(data_dir / 'notices.csv') if data_dir else []
    readings = logbook.read(data_dir / 'readings.csv') if data_dir else []
    change_readings = logbook.read(data_dir / 'change_readings.csv') if data_dir else []
    by_notice = outcomes.cancelled_by_notice(readings)
    changed = changes.current(change_readings, logged_sailings, now, up={(code, n.id) for code, ns in notices.items() for n in ns})
    found += added(changes.as_sailings(changed, logged_sailings), found, today, end)
    listed = {_key(s) for s in found}
    moved = {c.replaces: c.key for c in changed.values() if c.replaces and c.key in listed}
    found += dropped(logged_sailings, found, notices, by_notice.keys() | moved.keys(), today, end)
    old_slots = [s for s in found if _key(s) in moved]
    found = [s for s in found if _key(s) not in moved]
    found = [replace(s, status='CANCELLED') if _key(s) in by_notice else s for s in found]
    sailings = features.timetable(frame(found))
    hourly = features.local(openmeteo.forecast(today - timedelta(days=1), end))
    leads = (sailings.date - pd.Timestamp(today)).dt.days.to_numpy()
    X = features.build(hourly, sailings, history.observed(logged_sailings, logged_notices, readings, today.isoformat()), leads)

    risk = model.risk(model.load(model_path), X, leads)

    rows = sorted(entries(sailings, X.port_gust_window, risk) + moved_entries(old_slots, moved), key=lambda r: r['departs'])
    if log_path:
        model_sha256 = hashlib.sha256(model_path.read_bytes()).hexdigest()[:12]
        logbook.record(log_path, log_rows(rows, today, model_sha256), LOG_KEY, generated_at)
    moves = ranges.load(model_path.with_name('ranges.json'))
    for row in rows:
        key = tuple(row[k] for k in LOG_KEY)
        chance = row['chance_of_sailing']
        row['usually_ends_up'] = None if chance is None else ranges.lookup(moves, _days_ahead(row['departs'], today), chance)
        row['cancelled_by'] = by_notice[key]['title'].strip() if row['status'] == 'CANCELLED' and key in by_notice else None
        if key in changed:
            change = changed[key]
            row |= {'changed_by': change.title, 'moved_from': change.moved_from, 'usual_port': change.usual_port, 'bus': change.bus}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({'generated_at': generated_at, 'sailings': rows, 'routes': routes(notices, generated_at, unread(notices, logged_notices, readings))}, indent=1))


def added(rows: list[logbook.Row], found: list[calmac.Sailing], today: date, end: date) -> list[calmac.Sailing]:
    """The sailings among `rows` from `today` up to `end` that CalMac's timetable doesn't list."""
    listed = {_key(s) for s in found}
    sailings = [calmac.Sailing(**{k: v or None for k, v in r.items() if k != logbook.OBSERVED_AT}) for r in rows]
    return [s for s in sailings if _key(s) not in listed and today.isoformat() <= s.sailing_date < end.isoformat()]


def moved_entries(old_slots: list[calmac.Sailing], moved: dict[outcomes.Key, outcomes.Key]) -> list[dict]:
    """An entry for each slot a sailing moved out of, pointing to where it went. One that only changed port gets none, as its new entry has the same time."""
    return [
        {
            'origin': s.origin,
            'destination': s.destination,
            'departs': s.departs,
            'arrives': s.arrives,
            'rescheduled_departs': None,
            'status': 'MOVED',
            'gust_knots': None,
            'chance_of_sailing': None,
            'moved_to': dict(zip(LOG_KEY, moved[_key(s)])),
        }
        for s in old_slots if moved[_key(s)][2] != s.departs
    ]


def dropped(logged: list[logbook.Row], found: list[calmac.Sailing], notices: dict[str, list[calmac.Notice]], by_notice: Collection[outcomes.Key], today: date, end: date) -> list[calmac.Sailing]:
    """
    Sailings CalMac took out of its timetable that a notice cancelled or moved, or on days it cancelled outright, as last logged and
    marked cancelled. CalMac drops cancelled sailings rather than marking them, which would otherwise make them vanish.
    """
    cancelled = {
        (code, day)
        for code, found_notices in notices.items()
        for n in found_notices
        if n.status == 'SAILING' and n.sub_status == 'ALL_SAILINGS_CANCELLED'
        for day in _days(n, today, end)
    }
    seen = {(s.origin, s.destination, s.departs) for s in found}
    latest = {(r['origin'], r['destination'], r['departs']): r for r in logged}
    return [
        calmac.Sailing(
            sailing_date=r['sailing_date'],
            route_code=r['route_code'],
            origin=r['origin'],
            destination=r['destination'],
            departs=r['departs'],
            arrives=r['arrives'],
            rescheduled_departs=None,
            status='CANCELLED',
        )
        for key, r in latest.items()
        if key not in seen and today.isoformat() <= r['sailing_date'] < end.isoformat()
        and ((r['route_code'], r['sailing_date']) in cancelled or key in by_notice)
    ]


def _days(notice: calmac.Notice, today: date, end: date) -> list[str]:
    """The UK dates from `today` up to `end` that a notice covers."""
    days = [d.date().isoformat() for d in pd.date_range(today, end - timedelta(days=1))]
    return [d for d in days if calmac.covers(notice, d)]


def frame(found: list[calmac.Sailing]) -> pd.DataFrame:
    """CalMac's sailings in the shape `features.timetable` expects, keeping the fields the page shows."""
    table = pd.DataFrame([asdict(s) for s in found])
    table = table[table.route_code.isin(ROUTE_CODES)]
    departs = pd.to_datetime(table.departs, utc=True)
    return table.assign(
        departs_at=table.departs,
        departs=departs.dt.tz_convert('Europe/London').dt.tz_localize(None),
        route=table.route_code.map(ROUTE_CODES),
        from_brodick=table.origin.eq('Brodick').astype(int),
        passage_mins=(pd.to_datetime(table.arrives, utc=True) - departs).dt.total_seconds() / 60,
    )


def entries(sailings: pd.DataFrame, gusts: pd.Series, risk: np.ndarray) -> list[dict]:
    """One entry per sailing for the page. CalMac's own cancellations take the place of a prediction."""
    rows = []
    for s, gust, cancellation_risk in zip(sailings.itertuples(), gusts, risk):
        predicted = s.status != 'CANCELLED'
        rows.append({
            'origin': s.origin,
            'destination': s.destination,
            'departs': s.departs_at,
            'arrives': s.arrives,
            'rescheduled_departs': None if pd.isna(s.rescheduled_departs) else s.rescheduled_departs,
            'status': s.status,
            'gust_knots': None if pd.isna(gust) else round(float(gust)),
            'chance_of_sailing': round(1 - float(cancellation_risk), 3) if predicted else None,
        })
    return sorted(rows, key=lambda r: r['departs'])


def unread(notices: dict[str, list[calmac.Notice]], logged: list[logbook.Row], readings: list[logbook.Row]) -> set[tuple[str, str]]:
    """
    The (route code, id) of each notice up now whose cancellations we can't vouch for, so the page pauses its predictions: the
    version up now hasn't been read, or CalMac marks it as cancelling everything and the reading found nothing cancelled.
    """
    versions = {(r['route_code'], r['id']): r for r in logged}
    cancels: dict[tuple[str, str, str], bool] = {}
    for r in readings:
        key = (r[logbook.OBSERVED_AT], r['route_code'], r['id'])
        cancels[key] = cancels.get(key, False) or r['cancelled'] != '[]'
    found = set()
    for code, current in notices.items():
        for n in current:
            version = versions.get((code, n.id))
            same = version is not None and version['detail'] == (n.detail or '')
            found_cancelled = cancels.get((version[logbook.OBSERVED_AT], code, n.id)) if same else None
            if found_cancelled is None or (n.sub_status == 'ALL_SAILINGS_CANCELLED' and not found_cancelled):
                found.add((code, n.id))
    return found


def routes(notices: dict[str, list[calmac.Notice]], now: str, unread: Collection[tuple[str, str]]) -> list[dict]:
    """Each route's status and the sailing notices behind it, including ones not up yet. A route is as disrupted as its worst notice."""
    rows = []
    for code, found in notices.items():
        live = [n for n in found if n.status == 'SAILING' and n.sub_status in SEVERITY[1:] and pd.Timestamp(now) < pd.Timestamp(n.ends)]
        live.sort(key=lambda n: (SEVERITY.index(n.sub_status), n.updated_at), reverse=True)
        rows.append({
            'route': ROUTE_CODES[code],
            'status': live[0].sub_status if live else 'NORMAL',
            'notices': [{
                'title': n.title,
                'status': n.sub_status,
                'reason': n.disruption_reason.strip() if n.disruption_reason else None,
                'starts': n.starts,
                'ends': n.ends,
                'updated_at': n.updated_at,
                'detail': n.detail,
                'read': (code, n.id) not in unread,
            } for n in live],
        })
    return rows


def log_rows(entries: list[dict], today: date, model_sha256: str) -> list[logbook.Row]:
    """The page's entries as rows for the predictions log, with each sailing's days ahead and the model that scored it."""
    rows = []
    for e in entries:
        rows.append({k: '' if v is None else str(v) for k, v in {
            'origin': e['origin'],
            'destination': e['destination'],
            'departs': e['departs'],
            'days_ahead': _days_ahead(e['departs'], today),
            'status': e['status'],
            'gust_knots': e['gust_knots'],
            'chance_of_sailing': e['chance_of_sailing'],
            'model_sha256': model_sha256,
        }.items()})
    return rows


def _key(sailing: calmac.Sailing) -> outcomes.Key:
    return (sailing.origin, sailing.destination, sailing.departs)


def _days_ahead(departs: str, today: date) -> int:
    return (datetime.fromisoformat(departs).astimezone(ZoneInfo('Europe/London')).date() - today).days


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]), *(Path(a) for a in sys.argv[3:5]))
