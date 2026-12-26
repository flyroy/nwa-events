from datetime import datetime
from zoneinfo import ZoneInfo

from nwa.model import parse_local, event_id

CHI = ZoneInfo("America/Chicago")


def test_dst_local_time():
    dt, all_day = parse_local("2027-03-20T19:30:00")
    assert (dt.hour, dt.minute, all_day) == (19, 30, False)
    assert dt.tzinfo.key == "America/Chicago"


def test_utc_converted():
    dt, _ = parse_local("2027-01-15T01:30:00Z")
    assert dt.isoformat().startswith("2027-01-14T19:30")


def test_offset_converted_across_dst():
    dt, _ = parse_local("2027-03-21T00:30:00+00:00")
    assert dt.isoformat().startswith("2027-03-20T19:30")


def test_date_only_is_local_all_day():
    dt, all_day = parse_local("2027-02-06")
    assert all_day and dt.date().isoformat() == "2027-02-06"


def test_event_id_stable():
    a = event_id("SoNA  Masterworks III", datetime(2027, 1, 14, 19, 30, tzinfo=CHI), "Walton Arts Center")
    b = event_id("sona masterworks iii", datetime(2027, 1, 14, 20, 0, tzinfo=CHI), "walton arts center")
    assert a == b and len(a) == 12
