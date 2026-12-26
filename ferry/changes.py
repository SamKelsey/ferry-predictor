import json
from collections.abc import Collection
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from ferry import logbook
from ferry.outcomes import SAILING, Key
from ferry.routes import MAINLAND_PORTS

NEVER = '9999'


@dataclass(frozen=True)
class Change:
    """A sailing a CalMac notice added, or moved to a new time or port."""
    key: Key
    # When the notice was logged, and its route code and id.
    observed_at: str
    notice: tuple[str, str]
    title: str
    moved_from: str | None
    # The mainland port it would normally use, if that changed.
    usual_port: str | None
    # The slot in the usual timetable it took the place of.
    replaces: Key | None
    # The connecting shuttle bus between its usual port and its new one, if the notice gives a time.
    bus: str | None = None


def current(readings: list[logbook.Row], sailings: list[logbook.Row], now: datetime, up: Collection[tuple[str, str]] | None = None) -> dict[Key, Change]:
    """
    The changed sailings that still stand, from the readings of CalMac's notices and the sailings log. The latest version of a
    notice decides, except on sailings that left before it was posted, as CalMac trims those. Given the (route code, id) of the
    notices `up` now, a notice that was taken down has no say over sailings that haven't left.
    """
    stated: dict[Key, tuple[logbook.Row, str | None, str]] = {}
    versions: dict[tuple[str, str], list[logbook.Row]] = {}
    for r in sorted(readings, key=lambda r: r[logbook.OBSERVED_AT]):
        versions.setdefault((r['route_code'], r['id']), []).append(r)
    until = {}
    for notice, history in versions.items():
        last = NEVER if up is None or notice in up else now.isoformat()
        until |= {id(r): newer[logbook.OBSERVED_AT] for r, newer in zip(history, history[1:])} | {id(history[-1]): last}
    for r in sorted(readings, key=lambda r: r[logbook.OBSERVED_AT]):
        for origin, destination, departs, instead_of, service in json.loads(r['sailings']):
            if departs[:19] < until[id(r)]:
                stated[origin, destination, departs] = (r, instead_of, service)

    usual = _usual_timetable(sailings)
    found = {}
    for key, (r, instead_of, service) in stated.items():
        origin, destination, departs = key
        switched = service not in key
        moved = instead_of not in (None, departs)
        if key in usual and not switched and not moved:
            continue
        old = tuple(service if switched and p != 'Brodick' else p for p in (origin, destination)) + (instead_of or departs,)
        found[key] = Change(
            key=key,
            observed_at=r[logbook.OBSERVED_AT],
            notice=(r['route_code'], r['id']),
            title=r['title'].strip(),
            moved_from=instead_of if moved else None,
            usual_port=service if switched else None,
            replaces=old if (switched or moved) and old not in stated else None,
        )
    buses = {(port, departs) for r in readings for port, departs in json.loads(r['buses']) if departs[:19] < until[id(r)]}
    passages = _passages(sailings)
    return {key: replace(c, bus=_connecting_bus(c, found, buses, passages)) for key, c in found.items()}


def as_sailings(changed: dict[Key, Change], sailings: list[logbook.Row]) -> list[logbook.Row]:
    """The changed sailings as rows for the sailings log, leaving out any CalMac's timetable has listed since the notice."""
    latest = {tuple(r[k] for k in SAILING): r for r in sailings}
    passages = _passages(sailings)
    rows = []
    for (origin, destination, departs), c in changed.items():
        listed = latest.get(c.key)
        if listed and (listed['status'] != 'REMOVED' or listed[logbook.OBSERVED_AT] > c.observed_at):
            continue
        port = destination if origin == 'Brodick' else origin
        rows.append({
            logbook.OBSERVED_AT: c.observed_at,
            'sailing_date': departs[:10],
            'route_code': next(code for code, p in MAINLAND_PORTS.items() if p == port),
            'origin': origin,
            'destination': destination,
            'departs': departs,
            'arrives': _later(departs, passages[origin, destination]),
            'rescheduled_departs': '',
            'status': 'SCHEDULED',
        })
    return rows


def upcoming(readings: list[logbook.Row], sailings: list[logbook.Row], now: datetime) -> set[tuple]:
    """What the page would show about each changed sailing that hasn't left."""
    return {
        (c.key, c.moved_from, c.usual_port, c.bus)
        for c in current(readings, sailings, now).values() if datetime.fromisoformat(c.key[2]) > now
    }


def _usual_timetable(sailings: list[logbook.Row]) -> set[Key]:
    """The sailings listed when their day first came into the log. CalMac adds changed ones later, sometimes after they've left."""
    first: dict[str, str] = {}
    return {
        (r['origin'], r['destination'], r['departs']) for r in sailings
        if first.setdefault(r['sailing_date'], r[logbook.OBSERVED_AT]) == r[logbook.OBSERVED_AT]
    }


def _passages(sailings: list[logbook.Row]) -> dict[tuple[str, str], timedelta]:
    """How long the latest logged sailing between each pair of ports takes."""
    return {
        (r['origin'], r['destination']): datetime.fromisoformat(r['arrives']) - datetime.fromisoformat(r['departs'])
        for r in sailings if r['arrives']
    }


def _connecting_bus(change: Change, changed: dict[Key, Change], buses: set[tuple[str, str]], passages: dict[tuple[str, str], timedelta]) -> str | None:
    """
    The last bus to a switched sailing's new port before it leaves, or the first one back to its usual port after it arrives.
    A bus that suits another switched sailing better isn't shown.
    """
    if not change.usual_port:
        return None
    origin, destination, departs = change.key
    alike = [c.key[2] for c in changed.values() if c.key[:2] == change.key[:2] and c.usual_port == change.usual_port]
    if destination == 'Brodick':
        earlier = max((d for d in alike if d < departs), default='')
        return max((b for port, b in buses if port == change.usual_port and earlier <= b < departs and b[:10] == departs[:10]), default=None)
    passage = passages[origin, destination]
    arrives = _later(departs, passage)
    later = min((_later(d, passage) for d in alike if d > departs), default=NEVER)
    return min((b for port, b in buses if port == destination and arrives <= b < later and b[:10] == departs[:10]), default=None)


def _later(instant: str, by: timedelta) -> str:
    return f'{datetime.fromisoformat(instant) + by:%Y-%m-%dT%H:%M:00.000Z}'
