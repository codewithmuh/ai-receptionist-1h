import json
from types import SimpleNamespace

from app import tools
from app.agent import Session
from tests.conftest import CALLER, add_event

TUE = "2026-12-08"


def caller(phone=CALLER):
    return Session(call_id="call-1", phone=phone, context="")


def book(session, time, name="Emma Wilson", kind="returning", date=TUE):
    return tools.book_appointment(session, date=date, time=time, patient_name=name, appointment_type=kind)


# --- booking rules ---

def test_booking_writes_the_clinic_event_format(calendar):
    result = book(caller(), "10:00", kind="new_patient")
    assert result["booked"] is True
    event = calendar.stored[result["appointment_id"]]
    assert event["summary"] == "New Patient - Emma Wilson"
    assert event["description"].startswith("Phone: +15551234567")
    assert event["start"]["dateTime"] == "2026-12-08T10:00:00-05:00"
    assert event["end"]["dateTime"] == "2026-12-08T11:00:00-05:00"


def test_refuses_past_closed_hours_and_grid(calendar):
    s = caller()
    assert book(s, "08:30", date="2026-12-07")["reason"] == "That time has already passed."
    assert "closed" in book(s, "10:00", date="2026-12-13")["reason"]
    assert "outside" in book(s, "17:30", kind="new_patient")["reason"]  # would end 18:30
    assert "outside" in book(s, "13:30", kind="new_patient", date="2026-12-12")["reason"]
    assert book(s, "10:15")["reason"] == "Appointments start on the hour or half hour."
    assert calendar.stored == {}  # nothing was written


def test_clash_says_not_available_never_who(calendar):
    add_event(calendar, TUE, "10:00", "11:00", "New Patient - Olivia Brown")
    result = book(caller(), "10:30")
    assert result == {"booked": False, "reason": "That time is not available.",
                      "nearest_free": ["09:30", "11:00", "11:30"]}
    assert "Olivia" not in json.dumps(result)


def test_new_patient_cannot_overlap_the_next_event(calendar):
    add_event(calendar, TUE, "11:00", "11:30", "Returning - Someone")
    assert book(caller(), "10:30", kind="new_patient")["booked"] is False


def test_same_patient_twice_on_one_day_refused_but_household_ok(calendar):
    s = caller()
    assert book(s, "09:00")["booked"] is True
    again = book(s, "15:00", name="emma wilson")
    assert again["booked"] is False and "already has an appointment" in again["reason"]
    assert book(s, "15:00", name="Liam Wilson")["booked"] is True  # same phone, other family member


def test_same_name_other_phone_is_not_the_same_patient(calendar):
    add_event(calendar, TUE, "09:00", "09:30", "Returning - Emma Wilson", phone="+15550001111")
    assert book(caller(), "15:00")["booked"] is True


def test_at_most_three_bookings_per_call(calendar):
    s = caller()
    for name, time in [("A One", "09:00"), ("B Two", "10:00"), ("C Three", "11:00")]:
        assert book(s, time, name=name)["booked"] is True
    fourth = book(s, "12:00", name="D Four")
    assert fourth["booked"] is False and "At most 3" in fourth["reason"]


def test_check_availability(calendar):
    add_event(calendar, TUE, "08:00", "12:00", "Staff training")
    result = tools.check_availability(caller(), date=TUE, appointment_type="new_patient")
    assert result["open"] is True and result["free_times"][:2] == ["12:00", "12:30"]
    assert result["free_times"][-1] == "17:00"  # a 60 min visit must end by 18:00
    today = tools.check_availability(caller(), date="2026-12-07", appointment_type="returning")
    assert today["free_times"][0] == "09:30"  # 9:00 is "now", so not offered
    assert tools.check_availability(caller(), date="2026-12-13", appointment_type="returning")["open"] is False


# --- privacy ---

def test_find_only_my_appointments_matching_last_10_digits(calendar):
    add_event(calendar, TUE, "09:00", "09:30", "Returning - Emma Wilson", phone="(555) 123-4567")
    add_event(calendar, TUE, "10:00", "10:30", "Returning - Olivia Brown", phone="+15559998888")
    found = tools.find_my_appointments(caller())["appointments"]
    assert [a["patient_name"] for a in found] == ["Emma Wilson"]
    assert found[0] == {"appointment_id": found[0]["appointment_id"], "date": TUE, "time": "09:00",
                        "type": "Returning", "patient_name": "Emma Wilson"}


def test_cancel_only_my_own_appointment(calendar):
    mine = add_event(calendar, TUE, "09:00", "09:30", "Returning - Emma Wilson", phone=CALLER)
    theirs = add_event(calendar, TUE, "10:00", "10:30", "Returning - Olivia Brown")
    refused = tools.cancel_appointment(caller(), appointment_id=theirs["id"])
    assert refused["cancelled"] is False and theirs["id"] in calendar.stored
    assert tools.cancel_appointment(caller(), appointment_id=mine["id"])["cancelled"] is True
    assert mine["id"] not in calendar.stored


def test_hidden_number_cannot_book_find_or_cancel(calendar):
    for phone in [None, "", "anonymous"]:
        s = caller(phone)
        assert book(s, "10:00")["booked"] is False
        assert "hidden" in tools.find_my_appointments(s)["reason"]
        assert tools.cancel_appointment(s, appointment_id="evt1")["cancelled"] is False
    assert calendar.stored == {}


# --- messages and dispatch ---

def test_take_message_appends_jsonl():
    tools.take_message(caller(), name="Emma", reason="billing", details="Question about an invoice")
    tools.take_message(caller(), name="Liam", reason="other", details="Call me back")
    lines = tools.MESSAGES_FILE.read_text().splitlines()
    assert [json.loads(line)["name"] for line in lines] == ["Emma", "Liam"]
    assert json.loads(lines[0])["phone"] == CALLER


def test_failed_tool_still_gets_an_error_result():
    block = SimpleNamespace(id="tu_1", name="book_appointment",
                            input={"date": "next tuesday", "time": "10:00", "patient_name": "Emma",
                                   "appointment_type": "returning"})
    result = tools.run_tool(caller(), block)
    assert result["tool_use_id"] == "tu_1" and result["is_error"] is True


def test_tool_schemas_are_strict():
    for tool in tools.TOOLS:
        assert tool["strict"] is True
        assert tool["input_schema"]["additionalProperties"] is False
        assert set(tool["input_schema"]["required"]) == set(tool["input_schema"]["properties"])
