from datetime import date, time

from app import clinic
from tests.conftest import NOW

MON, TUE, SAT, SUN = date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 12), date(2026, 12, 13)


def test_hours():
    assert clinic.hhmm(clinic.opening_hours(MON)[0]) == "08:00"
    assert clinic.hhmm(clinic.opening_hours(MON)[1]) == "18:00"
    assert clinic.hhmm(clinic.opening_hours(SAT)[1]) == "14:00"
    assert clinic.opening_hours(SUN) is None


def test_grid_ends_by_closing():
    new_patient = [clinic.hhmm(s) for s in clinic.grid_starts(SAT, 60)]
    assert new_patient[0] == "09:00" and new_patient[-1] == "13:00"
    assert [clinic.hhmm(s) for s in clinic.grid_starts(SAT, 30)][-1] == "13:30"
    assert clinic.grid_starts(SUN, 30) == []


def test_why_not_each_rule():
    def reason(day, hhmm, minutes=30, events=()):
        return clinic.why_not(clinic.at(day, clinic.parse_time(hhmm)), minutes, list(events), NOW)

    assert reason(MON, "08:30") == "That time has already passed."
    assert "closed" in reason(SUN, "10:00")
    assert "outside" in reason(SAT, "14:00")
    assert "outside" in reason(SAT, "13:30", minutes=60)  # would end 14:30
    assert "outside" in reason(TUE, "07:30")
    assert reason(MON, "10:15") == "Appointments start on the hour or half hour."
    assert reason(MON, "17:30") is None


def test_all_day_event_blocks_the_day():
    holiday = {"summary": "Clinic holiday", "start": {"date": "2026-12-08"}, "end": {"date": "2026-12-09"}}
    assert clinic.free_starts(date(2026, 12, 8), 30, [holiday], NOW) == []


def test_nearest_free_times():
    free = [clinic.at(MON, time(h, m)) for h, m in [(9, 30), (10, 30), (11, 0), (15, 0)]]
    assert clinic.nearest(free, clinic.at(MON, time(10, 0)), count=2) == ["09:30", "10:30"]


def test_last10_and_hidden_numbers():
    assert clinic.last10("+1 (555) 123-4567") == "5551234567"
    assert clinic.last10("5551234567") == "5551234567"
    assert clinic.last10("anonymous") == ""
    assert clinic.last10(None) == ""
