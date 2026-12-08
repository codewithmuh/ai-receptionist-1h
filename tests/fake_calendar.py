"""An in-memory Google Calendar that supports the same 4 calls the app uses."""

import itertools
from datetime import datetime

import httplib2
from googleapiclient.errors import HttpError


def _not_found():
    return HttpError(httplib2.Response({"status": 404}), b"Not Found")


def _start(event: dict) -> str:
    return event["start"].get("dateTime") or event["start"]["date"]


def _end(event: dict) -> str:
    return event["end"].get("dateTime") or event["end"]["date"]


def _as_dt(value: str, tzinfo) -> datetime:
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=tzinfo)


class _Call:
    """Mimics googleapiclient's request object: work happens on .execute()."""

    def __init__(self, fn):
        self._fn = fn

    def execute(self):
        return self._fn()


class FakeEvents:
    def __init__(self, calendar):
        self.cal = calendar

    def list(self, calendarId, timeMin, timeMax, singleEvents, orderBy):
        assert singleEvents is True and orderBy == "startTime"
        return _Call(lambda: {"items": self.cal.between(timeMin, timeMax)})

    def insert(self, calendarId, body):
        return _Call(lambda: self.cal.add(body))

    def get(self, calendarId, eventId):
        def run():
            if eventId not in self.cal.stored:
                raise _not_found()
            return dict(self.cal.stored[eventId])
        return _Call(run)

    def delete(self, calendarId, eventId):
        def run():
            if self.cal.stored.pop(eventId, None) is None:
                raise _not_found()
            return ""
        return _Call(run)


class FakeCalendar:
    def __init__(self, tzinfo):
        self.tz = tzinfo
        self.stored: dict[str, dict] = {}
        self._ids = itertools.count(1)

    def events(self):
        return FakeEvents(self)

    def add(self, body: dict) -> dict:
        event = dict(body, id=f"evt{next(self._ids)}")
        self.stored[event["id"]] = event
        return dict(event)

    def between(self, time_min: str, time_max: str) -> list[dict]:
        lo, hi = _as_dt(time_min, self.tz), _as_dt(time_max, self.tz)
        hits = [
            dict(e) for e in self.stored.values()
            if _as_dt(_start(e), self.tz) < hi and _as_dt(_end(e), self.tz) > lo
        ]
        return sorted(hits, key=lambda e: _as_dt(_start(e), self.tz))
