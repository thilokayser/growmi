"""Analysis per plant along its own phases: climate, light, water, fertilizer and power of each phase segment, and
what the plant was fed against the plan. An autoflower's phases need not match the box phase."""
from datetime import date, timedelta

from . import plants, tasks, watering

TOLERANCE = 0.2  # fed more than 20 % off the plan (or a fertilizer the plan doesn't have) counts as a deviation


def segments(conn, plant_id: int, today: date) -> list[tuple[str, date, date]]:
    """(phase, first day, day after the last) of each phase stint; the last one runs to the harvest or to today."""
    p = conn.execute("SELECT ausgezogen_am FROM plant WHERE id=?", (plant_id,)).fetchone()
    rows = conn.execute("SELECT phase, ab FROM plant_phase WHERE plant_id=? ORDER BY ab, id", (plant_id,)).fetchall()
    stop = date.fromisoformat(p["ausgezogen_am"][:10]) if p["ausgezogen_am"] else today + timedelta(days=1)
    out = []
    for i, r in enumerate(rows):
        start = date.fromisoformat(r["ab"][:10])
        end = min(date.fromisoformat(rows[i + 1]["ab"][:10]) if i + 1 < len(rows) else stop, stop)
        if end > start:
            out.append((r["phase"], start, end))
    return out


def phase_stats(conn, plant_id: int, today: date, strompreis: float = 0.0) -> list[dict]:
    """One row per phase stint: days, climate and light of the box in that time, and this plant's share of water,
    fertilizer and power (each day's kWh split between the plants in the tent that day)."""
    out = []
    for phase, start, end in segments(conn, plant_id, today):
        a, b = start.isoformat(), end.isoformat()
        c = conn.execute("SELECT AVG(t_avg) AS t, AVG(rh_avg) AS rh, AVG(vpd_avg) AS vpd, AVG(vpd_ok_pct) AS ok,"
                         " AVG(light_h) AS light FROM climate_day WHERE day >= ? AND day < ?", (a, b)).fetchone()
        water = conn.execute("SELECT COALESCE(SUM(wp.liters), 0) FROM watering_plant wp JOIN watering w ON w.id=wp.watering_id"
                             " WHERE wp.plant_id=? AND substr(w.ts,1,10) >= ? AND substr(w.ts,1,10) < ?",
                             (plant_id, a, b)).fetchone()[0]
        f = conn.execute("SELECT COALESCE(SUM(wip.ml), 0) AS ml, SUM(wip.ml * wi.eur_per_ml) AS eur FROM watering_item_plant wip"
                         " JOIN watering_item wi ON wi.id=wip.item_id JOIN watering w ON w.id=wi.watering_id"
                         " WHERE wip.plant_id=? AND substr(w.ts,1,10) >= ? AND substr(w.ts,1,10) < ?", (plant_id, a, b)).fetchone()
        kwh = None
        for r in conn.execute("SELECT day, kwh FROM climate_day WHERE kwh IS NOT NULL AND day >= ? AND day < ?", (a, b)):
            ids = plants.occupied_plants(conn, f"{r['day']}T12:00")
            if plant_id in ids:
                kwh = (kwh or 0.0) + r["kwh"] / len(ids)
        strom = kwh * strompreis if kwh is not None and strompreis > 0 else None
        costs = [x for x in (f["eur"], strom) if x is not None]
        out.append({"phase": phase, "start": start, "days": (end - start).days, "t": c["t"], "rh": c["rh"], "vpd": c["vpd"],
                    "ok": c["ok"], "light": c["light"], "water_l": water, "fert_ml": f["ml"], "fert_eur": f["eur"],
                    "kwh": kwh, "strom_eur": strom, "cost_eur": sum(costs) if costs else None})
    return out


def _phase_on(conn, plant_id: int, day: str) -> str | None:
    row = conn.execute("SELECT phase FROM plant_phase WHERE plant_id=? AND substr(ab,1,10) <= ? ORDER BY ab DESC, id DESC LIMIT 1",
                       (plant_id, day)).fetchone()
    return row["phase"] if row else None


def plan_on(conn, plant, day: date) -> dict:
    """What the plan gave this plant on that day, with today's plan and recipes: the week plan (an autoflower's own
    week, a photoperiod plant's box week while the box was in its phase), else the recipe of its phase."""
    phase = _phase_on(conn, plant["id"], day.isoformat())
    if phase not in plants.BOX_PHASES:
        return {"phase": phase, "week": None, "source": "wasser", "items": {}}
    week, typ = None, ""
    if tasks.is_auto(plant):
        ab = conn.execute("SELECT MIN(ab) FROM plant_phase WHERE plant_id=? AND phase=? AND substr(ab,1,10) <= ?",
                          (plant["id"], phase, day.isoformat())).fetchone()[0]
        week = (day - date.fromisoformat(ab[:10])).days // 7 + 1
        typ = "auto" if watering.has_week_plan(conn, phase, "auto") else ""
    else:
        box = conn.execute("SELECT ts, phase FROM box_phase_change WHERE substr(ts,1,10) <= ? ORDER BY ts DESC, id DESC LIMIT 1",
                           (day.isoformat(),)).fetchone()
        if box and box["phase"] == phase:
            week = (day - date.fromisoformat(box["ts"][:10])).days // 7 + 1
    plan = watering.get_week_plan(conn, phase, week, typ) if week else None
    if plan:
        return {"phase": phase, "week": week, "source": "plan", "items": {i.produkt: i.ml_per_l for i in plan[0]}}
    return {"phase": phase, "week": week, "source": "phase", "items": {i.produkt: i.ml_per_l for i in watering.get_recipe(conn, phase)}}


def feeding_vs_plan(conn, plant_id: int, limit: int = 20) -> list[dict]:
    """The plant's last waterings: ml per litre it got of each fertilizer next to what the plan gives for that day."""
    plant = conn.execute("SELECT * FROM plant WHERE id=?", (plant_id,)).fetchone()
    out = []
    for w in conn.execute("SELECT w.id, w.ts, wp.liters FROM watering w JOIN watering_plant wp ON wp.watering_id=w.id"
                          " WHERE wp.plant_id=? ORDER BY w.ts DESC, w.id DESC LIMIT ?", (plant_id, limit)).fetchall():
        given = {r["produkt"]: r["ml"] / w["liters"] for r in conn.execute(
            "SELECT wi.produkt, SUM(wip.ml) AS ml FROM watering_item_plant wip JOIN watering_item wi ON wi.id=wip.item_id"
            " WHERE wi.watering_id=? AND wip.plant_id=? GROUP BY wi.produkt", (w["id"], plant_id))} if w["liters"] else {}
        plan = plan_on(conn, plant, date.fromisoformat(w["ts"][:10]))
        off = sorted(n for n in set(given) | set(plan["items"])
                     if abs(given.get(n, 0.0) - plan["items"].get(n, 0.0)) > max(TOLERANCE * plan["items"].get(n, 0.0), 0.05))
        out.append({"ts": w["ts"], "liters": w["liters"], **plan, "given": given, "off": off})
    return out
