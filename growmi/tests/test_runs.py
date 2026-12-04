from app import plants, runs, watering
from tests.test_routes_home import seed_plant


def add(conn, slot, ein, aus=None, trocken=None):
    pid = plants.add_plant(conn, sorte="NL", hersteller="S", keimdatum="2026-08-01", slot=slot,
                           phase="Wachstum", eingesetzt_am=ein)
    conn.execute("UPDATE plant SET ausgezogen_am=?, trocken_g=? WHERE id=?", (aus, trocken, pid))
    conn.commit()
    return pid


def test_overlapping_plants_one_run_later_plant_second(conn):
    a = add(conn, 1, "2026-09-01T08:00", "2026-11-20T08:00")
    b = add(conn, 2, "2026-10-01T08:00", "2026-11-25T08:00")
    c = add(conn, 3, "2026-12-01T08:00", "2026-12-03T08:00")
    out = runs.runs(conn, 0.3)
    assert len(out) == 2
    assert [p["id"] for p in out[0]["plants"]] == [c]
    assert sorted(p["id"] for p in out[1]["plants"]) == [a, b]
    assert out[1]["start"] == "2026-09-01T08:00" and out[1]["end"] == "2026-11-25T08:00"
    assert out[1]["days"] == 86


def test_running_plant_gives_open_end(conn):
    add(conn, 1, "2026-09-01T08:00")
    assert runs.runs(conn, 0.3)[0]["end"] is None


def test_cost_and_yield(conn):
    a = add(conn, 1, "2026-09-01T08:00", "2026-09-10T08:00", trocken=40)
    add(conn, 2, "2026-09-02T08:00", "2026-09-10T08:00")
    conn.execute("INSERT INTO climate_day(day, t_avg, rh_avg, vpd_ok_pct, kwh) VALUES ('2026-09-03', 24, 50, 80, 10)")
    conn.execute("INSERT INTO climate_day(day, t_avg, rh_avg, vpd_ok_pct, kwh) VALUES ('2026-09-04', 26, 60, 60, 20)")
    conn.execute("INSERT INTO climate_day(day, kwh) VALUES ('2026-08-01', 99)")
    conn.execute("INSERT INTO climate_hour(day, hour, rh, light) VALUES ('2026-09-03', 1, 40, 0)")
    conn.execute("INSERT INTO climate_hour(day, hour, rh, light) VALUES ('2026-09-03', 2, 60, 0)")
    conn.execute("INSERT INTO climate_hour(day, hour, rh, light) VALUES ('2026-09-03', 12, 10, 1)")
    wid = watering.add_watering(conn, ts="2026-09-05T12:00", liters=4.0, items=[])
    conn.execute("UPDATE watering_plant SET liters=2.0 WHERE watering_id=?", (wid,))
    cur = conn.execute("INSERT INTO watering_item(watering_id, produkt, ml_per_l, ml_total, eur_per_ml)"
                       " VALUES (?, 'X', 1, 4, 0.5)", (wid,))
    conn.execute("INSERT INTO watering_item_plant(item_id, plant_id, ml) VALUES (?, ?, 2)", (cur.lastrowid, a))
    conn.commit()
    r = runs.runs(conn, 0.5)[0]
    assert r["kwh"] == 30 and r["strom_eur"] == 15
    assert r["fert_eur"] == 1.0 and r["cost_eur"] == 16.0
    assert r["yield_g"] == 40 and r["yield_n"] == 1 and r["eur_per_g"] == 0.4
    assert r["t_avg"] == 25 and r["rh_avg"] == 55 and r["vpd_ok_pct"] == 70
    assert r["night_rh"] == 50


def test_no_yield_no_cost_per_gram(conn):
    add(conn, 1, "2026-09-01T08:00", "2026-09-10T08:00")
    assert runs.runs(conn, 0.3)[0]["eur_per_g"] is None


def test_page_renders_and_is_linked(web):
    pid = seed_plant(web, 1)
    r = web.client.get("/auswertung/durchgaenge")
    assert r.status_code == 200
    assert "Durchgang 01.09.2026" in r.text and f"/pflanze/{pid}" in r.text
    assert "/auswertung/durchgaenge" in web.client.get("/auswertung").text


def test_cost_per_plant_splits_each_days_power_between_the_plants_present(conn):
    from app import plants, runs
    a = plants.add_plant(conn, sorte="A", hersteller="", keimdatum="2026-10-01", slot=1, phase="Wachstum", eingesetzt_am="2026-10-01T08:00")
    b = plants.add_plant(conn, sorte="B", hersteller="", keimdatum="2026-10-02", slot=2, phase="Wachstum", eingesetzt_am="2026-10-02T08:00")
    plants.finish_plant(conn, a, "2026-10-02T20:00", trocken_g=10.0)
    for day in ("2026-10-01", "2026-10-02", "2026-10-03"):
        conn.execute("INSERT INTO climate_day(day, kwh) VALUES (?, 3.0)", (day,))
    conn.commit()
    r = runs.runs(conn, 0.5)[0]
    pp = {x["plant"]["id"]: x for x in r["per_plant"]}
    assert pp[a]["kwh"] == 4.5 and pp[a]["eur_per_g"] == 0.225  # day 1 alone, day 2 shared
    assert pp[b]["kwh"] >= 4.5 and pp[b]["eur_per_g"] is None
