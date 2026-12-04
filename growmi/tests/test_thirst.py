from datetime import date

from app import thirst, watering
from tests.test_routes_home import seed_plant


def water(conn, pid, *days_liters):
    for ts, l in days_liters:
        watering.add_watering(conn, ts=ts, liters=0, items=[], plant_liters={pid: l})


def test_none_with_fewer_than_three(web):
    pid = seed_plant(web, 1)
    c = web.conn()
    water(c, pid, ("2026-11-01T10:00", 2.0), ("2026-11-04T10:00", 2.0))
    assert thirst.suggestion(c, pid, date(2026, 11, 5)) is None


def test_median_interval_and_next(web):
    pid = seed_plant(web, 1)
    c = web.conn()
    water(c, pid, ("2026-11-01T10:00", 2.0), ("2026-11-04T10:00", 2.1), ("2026-11-07T10:00", 1.9))
    s = thirst.suggestion(c, pid, date(2026, 11, 8))
    assert s["liters"] == 2.0 and s["interval"] == 3
    assert s["next"] == date(2026, 11, 10) and s["trend"] is None


def test_rounds_to_quarter_litres(web):
    pid = seed_plant(web, 1)
    c = web.conn()
    water(c, pid, ("2026-11-01T10:00", 1.8), ("2026-11-04T10:00", 1.8), ("2026-11-07T10:00", 1.8))
    assert thirst.suggestion(c, pid, date(2026, 11, 8))["liters"] == 1.75


def test_trend_less_after_long_gap_or_small_amount(web):
    pid = seed_plant(web, 1)
    c = web.conn()
    water(c, pid, ("2026-11-01T10:00", 2.0), ("2026-11-04T10:00", 2.0), ("2026-11-07T10:00", 2.0),
          ("2026-11-17T10:00", 2.0))
    assert thirst.suggestion(c, pid, date(2026, 11, 18))["trend"] == "weniger"
    water(c, pid, ("2026-11-20T10:00", 0.5))
    assert thirst.suggestion(c, pid, date(2026, 11, 21))["trend"] == "weniger"


def test_trend_more_after_short_gap_or_big_amount(web):
    pid = seed_plant(web, 1)
    c = web.conn()
    water(c, pid, ("2026-11-01T10:00", 2.0), ("2026-11-05T10:00", 2.0), ("2026-11-09T10:00", 2.0),
          ("2026-11-11T10:00", 2.0))
    assert thirst.suggestion(c, pid, date(2026, 11, 12))["trend"] == "mehr"
    water(c, pid, ("2026-11-15T10:00", 4.0))
    assert thirst.suggestion(c, pid, date(2026, 11, 16))["trend"] == "mehr"


def test_hint_on_quick_page_and_alert_in_cockpit(web):
    pid = seed_plant(web, 1)
    c = web.conn()
    water(c, pid, ("2026-11-01T10:00", 2.0), ("2026-11-04T10:00", 2.0), ("2026-11-07T10:00", 2.0),
          ("2026-11-17T10:00", 2.0))
    c.close()
    r = web.client.get(f"/pflanze/{pid}/schnell")
    assert "Vorschlag 2 L, etwa alle 3 Tage, als Nächstes am 20.11." in r.text
    assert 'value="2"' in r.text
    r = web.client.get("/cockpit")
    assert "Northern Lights trinkt weniger als sonst: zuletzt 2 L nach 10 Tagen" in r.text
    assert "trinkt weniger als sonst" in web.client.get("/").text
