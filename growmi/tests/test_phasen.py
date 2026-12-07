from datetime import date

from app import phasen, plants, watering
from tests.test_routes_home import seed_plant

DAY = date(2026, 10, 25)


def mk(conn, slot, typ, phase="Wachstum", keim="2026-09-20"):
    return plants.add_plant(conn, sorte=f"S{slot}", hersteller="", keimdatum=keim, slot=slot, phase=phase,
                            eingesetzt_am=f"{keim}T08:00", typ=typ)


def climate(conn, day, light, kwh):
    conn.execute("INSERT INTO climate_day(day, t_avg, rh_avg, vpd_avg, light_h, vpd_ok_pct, kwh) VALUES (?,?,?,?,?,?,?)",
                 (day, 24.0, 55.0, 1.1, light, 80.0, kwh))
    conn.commit()


def test_phase_stats_follow_the_plants_own_phases(conn):
    auto = mk(conn, 1, "auto")
    plants.set_phase(conn, auto, "Blüte", "2026-10-20T08:00")
    mk(conn, 2, "photo")
    climate(conn, "2026-10-19", 18.0, 2.0)
    climate(conn, "2026-10-21", 12.0, 4.0)
    f = watering.add_fertilizer(conn, "Bloom", "BB", preis_eur=10.0, flasche_ml=100.0)
    watering.add_watering(conn, ts="2026-10-21T09:00", liters=2.0, items=[(f, 2.0)], plant_ids=[auto])
    rows = phasen.phase_stats(conn, auto, DAY, strompreis=0.5)
    assert [(r["phase"], r["days"]) for r in rows] == [("Wachstum", 30), ("Blüte", 6)]
    veg, bloom = rows
    assert veg["light"] == 18.0 and bloom["light"] == 12.0  # an auto that flowers under 12/12 shows it
    assert veg["kwh"] == 1.0 and bloom["kwh"] == 2.0  # each day's power split between the two plants
    assert bloom["water_l"] == 2.0 and bloom["fert_ml"] == 4.0 and bloom["cost_eur"] == 0.4 + 1.0


def test_feeding_is_compared_with_the_plan_of_that_day(conn):
    conn.execute("INSERT INTO box_phase_change(ts, phase) VALUES ('2026-10-01T08:00', 'Blüte')")
    conn.commit()
    auto = mk(conn, 1, "auto")
    plants.set_phase(conn, auto, "Blüte", "2026-10-20T08:00")
    photo = mk(conn, 2, "photo", phase="Blüte")
    f = watering.add_fertilizer(conn, "Bloom", "BB")
    watering.set_week_plan(conn, "Blüte", 1, [(f, 2.0)], water_only=False)
    watering.set_week_plan(conn, "Blüte", 3, [(f, 4.0)], water_only=False)
    watering.add_watering(conn, ts="2026-10-21T09:00", liters=2.0, items=[(f, 2.0)], plant_ids=[auto, photo])
    by_plant = {pid: phasen.feeding_vs_plan(conn, pid)[0] for pid in (auto, photo)}
    a, p = by_plant[auto], by_plant[photo]
    assert (a["week"], a["source"], a["items"], a["off"]) == (1, "plan", {"Bloom": 2.0}, [])  # its own week 1
    assert (p["week"], p["items"], p["off"]) == (3, {"Bloom": 4.0}, ["Bloom"])  # box week 3 wants 4 ml/L
    assert a["given"] == {"Bloom": 2.0}
    watering.add_watering(conn, ts="2026-10-19T09:00", liters=1.0, items=[(f, 1.0)], plant_ids=[auto])
    early = phasen.feeding_vs_plan(conn, auto)[-1]
    assert early["phase"] == "Wachstum" and early["source"] == "phase" and early["off"] == ["Bloom"]


def test_vpd_band_for_a_mixed_tent(conn):
    from datetime import datetime
    from app import cockpit
    now = datetime(2026, 10, 25, 12, 0)
    mk(conn, 1, "photo", phase="Blüte")
    assert cockpit.vpd_mix(conn, "Blüte", now) is None  # one phase only: the box band fits
    mk(conn, 2, "photo", phase="Blüte")
    mk(conn, 3, "auto")
    mix = cockpit.vpd_mix(conn, "Blüte", now)
    assert mix["band"] == (1.07, 1.47) and mix["counts"] == [("Wachstum", 1), ("Blüte", 2)] and mix["box_band"] == (1.2, 1.6)


def test_12_12_hint_tells_the_autos_light_loss_and_when_they_are_ready(conn):
    from app import phase_link
    from tests.conftest import FakeHA
    mk(conn, 1, "photo", phase="Blüte")
    mk(conn, 2, "auto", keim="2026-09-01")
    climate(conn, "2026-10-24", 18.0, 1.0)
    s = phase_link.suggestion(conn, FakeHA(states={"input_select.grow_phase": "Wachstum"}), DAY)
    al = s["auto_light"]
    assert (al["lost"], al["lost_pct"], al["until"], al["days"]) == (6.0, 33, date(2026, 11, 25), 31)


def test_planner_timeline_shows_the_past_and_the_forecast(web):
    from app import planner
    c = web.conn()
    auto = mk(c, 1, "auto", keim="2026-11-20")
    rows = planner.forecast(c, date(2026, 12, 8))
    r = next(x for x in rows if x["plant"] and x["plant"]["id"] == auto)
    assert r["future"] == [("Wachstum", date(2026, 12, 8), date(2026, 12, 25)), ("Blüte", date(2026, 12, 25), date(2027, 2, 13))]
    tl = planner.timeline(c, rows, date(2026, 12, 8))
    assert tl["rows"][0]["bars"][0].phase == "Wachstum" and [b.phase for b in tl["rows"][0]["future"]] == ["Wachstum", "Blüte"]
    c.close()
    t = web.client.get("/planung").text
    assert "Zeitstrahl" in t and "bar forecast" in t


def test_plant_page_shows_the_phase_tables(web):
    pid = seed_plant(web, 1)
    c = web.conn()
    f = watering.add_fertilizer(c, "Bloom", "BB")
    watering.add_watering(c, ts=plants.now_ts(), liters=1.0, items=[(f, 1.0)], plant_ids=[pid])
    c.close()
    t = web.client.get(f"/pflanze/{pid}").text
    assert "Klima, Licht und Kosten je Phase" in t and "Düngung gegen Plan" in t and "off-plan" in t
