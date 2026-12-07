from datetime import date, timedelta

import pytest

from app import plants, tasks


DAY_45 = date(2026, 10, 16)


def add_auto(conn, phase, today=DAY_45):
    keim = (today - timedelta(days=45)).isoformat()
    return plants.add_plant(conn, sorte="Test", hersteller="", keimdatum=keim, slot=1, phase=phase,
                            eingesetzt_am=f"{keim}T08:00", typ="auto")


@pytest.mark.parametrize("phase", plants.PHASES)
def test_late_bloom_reminder_requires_early_phase(conn, phase):
    pid = add_auto(conn, phase)
    tasks.generate_tasks(conn, DAY_45 - timedelta(days=1))
    assert "auto_bluete_spaet" not in {t["key"] for t in tasks.plant_tasks(conn, pid)}
    tasks.generate_tasks(conn, DAY_45)
    late = conn.execute("SELECT due FROM task WHERE plant_id=? AND key='auto_bluete_spaet'", (pid,)).fetchone()
    if phase in ("Keimling", "Wachstum"):
        assert late["due"] == DAY_45.isoformat()
    else:
        assert late is None


def test_manual_bloom_closes_both_reminders(conn):
    pid = add_auto(conn, "Wachstum")
    tasks.generate_tasks(conn, DAY_45)
    assert {t["key"] for t in tasks.plant_tasks(conn, pid)} == set(tasks.AUTO_BLOOM_KEYS)
    plants.set_phase(conn, pid, "Blüte", "2026-10-16T08:00")
    tasks.generate_tasks(conn, DAY_45)
    assert tasks.plant_tasks(conn, pid) == tasks.due_tasks(conn, DAY_45) == []
    assert all(t["done_at"] for t in conn.execute("SELECT done_at FROM task WHERE plant_id=?", (pid,)))


@pytest.mark.parametrize("key", tasks.AUTO_BLOOM_KEYS)
def test_bloom_button_sets_phase_and_closes_both_reminders(web, monkeypatch, key):
    today = date.today()
    ts = f"{today.isoformat()}T09:00"
    monkeypatch.setattr(plants, "now_ts", lambda: ts)
    with web.conn() as conn:
        pid = add_auto(conn, "Wachstum", today)
        tasks.generate_tasks(conn, today)
        paths = {t["key"]: f"/aufgabe/{t['id']}/bluete" for t in tasks.plant_tasks(conn, pid)}

    quick = f"/pflanze/{pid}/schnell"
    for url in ("/cockpit", f"/pflanze/{pid}", quick):
        page = web.client.get(url)
        assert page.status_code == 200 and page.text.count("Auf Blüte setzen") == 2
        assert all(f'action="{path}"' in page.text for path in paths.values())

    back = quick + "?ok=aufgabe"
    response = web.client.post(paths[key], data={"back": back})
    assert response.status_code == 303 and response.headers["location"] == back
    with web.conn() as conn:
        assert plants.current_phase(conn, pid) == "Blüte"
        assert conn.execute("SELECT ab FROM plant_phase WHERE plant_id=? AND phase='Blüte'", (pid,)).fetchone()["ab"] == ts
        assert [t["done_at"] for t in conn.execute("SELECT done_at FROM task WHERE plant_id=?", (pid,))] == [ts, ts]
    assert "Auf Blüte setzen" not in web.client.get(quick).text


def test_bloom_route_rejects_other_and_unknown_tasks(web):
    with web.conn() as conn:
        pid = add_auto(conn, "Wachstum")
        tid = tasks.add_custom(conn, pid, "Eigene Aufgabe", DAY_45)
    assert web.client.post(f"/aufgabe/{tid}/bluete").status_code == 400
    assert web.client.post(f"/aufgabe/{tid + 1}/bluete").status_code == 404
    with web.conn() as conn:
        assert plants.current_phase(conn, pid) == "Wachstum"
        assert tasks.plant_tasks(conn, pid)[0]["id"] == tid
