from datetime import date, datetime, time, timedelta

from . import config, durations, plants, tasks
from .timeline import layout_bars

BLOOM_DAYS, VEG_DAYS, AUTO_DAYS, GERM_DAYS = 63, 28, 85, 14  # rules of thumb, same as the task checklist
AUTO_BLOOM_DAY = 35  # an autoflower without a logged bloom start is expected to flower from about this day


def _day(ts: str) -> date:
    return date.fromisoformat(ts[:10])


def forecast(conn, today: date) -> list[dict]:
    rows = []
    for slot, name in config.slots().items():
        pid = plants.slot_occupant(conn, slot)
        row = {"slot": slot, "pos": name, "plant": None, "phase": None, "harvest": None, "days_left": None,
               "next_start": None, "basis": 0}
        if pid is not None:
            p = conn.execute("SELECT * FROM plant WHERE id=?", (pid,)).fetchone()
            phase = plants.current_phase(conn, pid)
            row.update(plant=p, phase=phase)
            if phase in ("Keimling", "Wachstum", "Blüte"):
                auto = tasks.is_auto(p)
                own, basis = durations.estimate(conn, p["sorte"], auto)
                row["basis"] = basis
                bloom = conn.execute("SELECT MIN(ab) FROM plant_phase WHERE plant_id=? AND phase='Blüte'", (pid,)).fetchone()[0]
                if auto:
                    keim = _day(p["keimdatum"] or p["eingesetzt_am"])
                    harvest = keim + timedelta(days=own or AUTO_DAYS)
                    start = _day(bloom) if bloom else keim + timedelta(days=AUTO_BLOOM_DAY)
                else:
                    veg = conn.execute("SELECT MIN(ab) FROM plant_phase WHERE plant_id=? AND phase='Wachstum'", (pid,)).fetchone()[0]
                    start = _day(bloom) if bloom else _day(veg or p["eingesetzt_am"]) + timedelta(days=VEG_DAYS)
                    harvest = start + timedelta(days=own or BLOOM_DAYS)
                # what is still ahead: the current phase until the expected bloom start, then bloom until harvest
                start = min(max(start, today), max(harvest, today))
                future = [(phase, today, start)] if phase != "Blüte" else []
                row.update(harvest=harvest, days_left=(harvest - today).days, next_start=harvest - timedelta(days=GERM_DAYS),
                           future=[s for s in future + [("Blüte", start, harvest)] if s[2] > s[1]])
        rows.append(row)
    return rows


def timeline(conn, rows: list[dict], today: date) -> dict | None:
    """Bars of the plants in the tent: their phases so far and the forecast up to harvest, on one shared time axis."""
    plants_ = [r for r in rows if r["plant"] is not None]
    if not plants_:
        return None
    start = min(_day(r["plant"]["eingesetzt_am"]) for r in plants_)
    end = max([r["harvest"] for r in plants_ if r["harvest"]] + [today]) + timedelta(days=7)
    t0, t1, now = (datetime.combine(d, time.min) for d in (start, end, today))
    out = []
    for r in plants_:
        phases = [(x["phase"], x["ab"]) for x in conn.execute("SELECT phase, ab FROM plant_phase WHERE plant_id=? ORDER BY ab, id",
                                                              (r["plant"]["id"],))]
        past = layout_bars(phases, t0, t1, r["plant"]["ausgezogen_am"] or now.isoformat())
        future = layout_bars([(ph, a.isoformat()) for ph, a, _ in r.get("future", [])], t0, t1,
                             datetime.combine(r["harvest"], time.min).isoformat() if r["harvest"] else None)
        out.append({"row": r, "bars": past, "future": [b for b in future if b.width_pct > 0]})
    pct = lambda d: round((datetime.combine(d, time.min) - t0) / (t1 - t0) * 100, 3)
    return {"rows": out, "today_pct": pct(today), "start": start, "end": end}
