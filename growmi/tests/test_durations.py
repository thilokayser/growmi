from datetime import date, timedelta

from app import durations, planner, plants


def grown(conn, slot, sorte="Alpha", typ="photo", keim="2026-01-01", veg=None, bloom=None, end=None):
    pid = plants.add_plant(conn, sorte=sorte, hersteller="", keimdatum=keim, slot=slot, phase="Keimling",
                           eingesetzt_am=keim + "T08:00", typ=typ)
    if veg:
        plants.set_phase(conn, pid, "Wachstum", veg + "T08:00")
    if bloom:
        plants.set_phase(conn, pid, "Blüte", bloom + "T08:00")
    if end:
        plants.finish_plant(conn, pid, end + "T08:00")
    return pid


def test_plant_durations(conn):
    pid = grown(conn, 1, veg="2026-01-11", bloom="2026-02-10", end="2026-04-11")
    d = durations.plant_durations(conn, pid)
    assert (d["Keimling"], d["Wachstum"], d["Blüte"], d["total"]) == (10, 30, 60, 100)


def test_plant_durations_missing_phase(conn):
    pid = grown(conn, 1, typ="auto", bloom="2026-01-15", end="2026-03-17")
    d = durations.plant_durations(conn, pid)
    assert d["Wachstum"] is None and d["Keimling"] == 14 and d["Blüte"] == 61 and d["total"] == 75


def test_by_strain_averages_and_split(conn):
    grown(conn, 1, veg="2026-01-11", bloom="2026-02-10", end="2026-04-11")        # Blüte 60
    grown(conn, 2, sorte="alpha", veg="2026-01-11", bloom="2026-02-10", end="2026-04-21")  # Blüte 70
    grown(conn, 3, typ="auto", bloom="2026-01-15", end="2026-03-17")
    grown(conn, 4, sorte="Beta", bloom="2026-01-15")                                # still growing: ignored
    rows = durations.by_strain(conn)
    assert [(r["sorte"], r["auto"], r["n"]) for r in rows] == [("Alpha", False, 2), ("Alpha", True, 1)]
    assert rows[0]["Blüte"] == 65 and rows[0]["Wachstum"] == 30 and rows[1]["Wachstum"] is None
    assert rows[1]["total"] == 75


def test_planner_uses_strain_average_and_falls_back(conn):
    grown(conn, 1, veg="2026-01-11", bloom="2026-02-10", end="2026-04-11")        # Blüte 60
    grown(conn, 2, sorte="ALPHA", typ="auto", end="2026-03-27")                      # other strain/type: must not leak
    grown(conn, 3, typ="auto", sorte="Gamma", end="2026-03-12")                      # total 70
    a = grown(conn, 1, bloom="2026-06-01")
    b = grown(conn, 2, sorte="Delta", bloom="2026-06-01")
    c = grown(conn, 3, sorte="gamma", typ="auto", keim="2026-06-01")
    today = date(2026, 6, 10)
    rows = {r["slot"]: r for r in planner.forecast(conn, today)}
    assert rows[1]["harvest"] == date(2026, 6, 1) + timedelta(days=60) and rows[1]["basis"] == 1
    assert rows[2]["harvest"] == date(2026, 6, 1) + timedelta(days=planner.BLOOM_DAYS) and rows[2]["basis"] == 0
    assert rows[3]["harvest"] == date(2026, 6, 1) + timedelta(days=70) and rows[3]["basis"] == 1
    assert rows[4]["basis"] == 0
    assert {a, b, c}
