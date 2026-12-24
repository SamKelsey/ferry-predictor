import json
from datetime import datetime
from itertools import groupby

from ferry import logbook

SAILING = ('origin', 'destination', 'departs')
CANCELLED = ('CANCELLED', 'REMOVED')

Key = tuple[str, str, str]


def cancelled(sailings: list[logbook.Row], readings: list[logbook.Row]) -> set[Key]:
    """
    The logged sailings that were cancelled: those CalMac stopped listing or marked cancelled, and those a notice cancelled.
    CalMac only updates its timetable a few times a day, so many cancellations are only ever in a notice.
    """
    latest = logbook.latest(without_blanks(sailings), SAILING)
    dropped = {key for key, r in latest.items() if r['status'] in CANCELLED}
    return dropped | (cancelled_by_notice(readings).keys() & latest.keys())


def cancelled_by_notice(readings: list[logbook.Row]) -> dict[Key, logbook.Row]:
    """
    The sailings that notices leave cancelled, each with the reading that says so. The latest notice to mention a sailing decides.
    A new version of a notice that no longer mentions a sailing yet to depart takes its cancellation back. Once a sailing has
    departed that means nothing, as CalMac trims past sailings from its notices.
    """
    said: dict[Key, dict[tuple[str, str], tuple[bool, logbook.Row]]] = {}
    for r in sorted(readings, key=lambda r: r[logbook.OBSERVED_AT]):
        notice = (r['route_code'], r['id'])
        at = datetime.fromisoformat(r[logbook.OBSERVED_AT])
        for key, verdicts in said.items():
            replaced = notice in verdicts and verdicts[notice][1][logbook.OBSERVED_AT] != r[logbook.OBSERVED_AT]
            if replaced and datetime.fromisoformat(key[2]) > at:
                del verdicts[notice]
        for verdict in ('running', 'cancelled'):
            for key in json.loads(r[verdict]):
                said.setdefault(tuple(key), {})[notice] = (verdict == 'cancelled', r)
    found = {}
    for key, verdicts in said.items():
        # On a tie the cancellation wins.
        is_cancelled, r = max(verdicts.values(), key=lambda v: (v[1][logbook.OBSERVED_AT], v[0]), default=(False, None))
        if is_cancelled:
            found[key] = r
    return found


def without_blanks(sailings: list[logbook.Row]) -> list[logbook.Row]:
    """
    The log without polls where every upcoming sailing vanished at once, which is CalMac's timetable failing rather than
    cancellations. Polls no longer log these, but it happened on 26 November and 3 December 2026.
    """
    listed: dict[Key, str] = {}
    kept = []
    for observed_at, rows in groupby(sailings, key=lambda r: r[logbook.OBSERVED_AT]):
        batch = list(rows)
        after = listed | {(r['origin'], r['destination'], r['departs']): r['status'] for r in batch}
        upcoming = [status for key, status in after.items() if key[2][:10] > observed_at[:10]]
        if upcoming and all(status == 'REMOVED' for status in upcoming):
            continue
        listed = after
        kept += batch
    return kept
