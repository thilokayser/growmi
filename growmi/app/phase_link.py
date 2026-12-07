from datetime import date, datetime

from . import config, events, plants, tasks
from .i18n import tr

ORDER = plants.BOX_PHASES


def suggestion(conn, ha, today: date) -> dict | None:
    """Photoperiod plants already in a later phase than the box: offer to move the box (and light) along.
    Autoflowers run their own cycle whatever the light, so their phase is never compared with the box."""
    box = config.state(ha, "phase")
    if not config.current["phase_link"] or box not in ORDER or events.kv_get(conn, "suggest.snooze") == today.isoformat():
        return None
    ahead, behind, auto_present = [], [], False
    for pid in plants.occupied_plants(conn, datetime.now().strftime("%Y-%m-%dT%H:%M")):
        p = conn.execute("SELECT * FROM plant WHERE id=?", (pid,)).fetchone()
        phase = plants.current_phase(conn, pid)
        if tasks.is_auto(p):
            auto_present = True
        elif box == "Blüte" and phase in ORDER and ORDER.index(phase) < ORDER.index(box):
            behind.append(p["sorte"])
        elif phase in ORDER and ORDER.index(phase) > ORDER.index(box):
            ahead.append((ORDER.index(phase), p["sorte"]))
    if not ahead:
        return {"align": True, "target": box, "box": box, "names": behind, "auto_present": auto_present} if behind else None
    target = ORDER[max(i for i, _ in ahead)]
    return {"target": target, "box": box, "names": [n for _, n in ahead], "auto_present": auto_present,
            "auto_light": auto_light(conn, today) if auto_present and target == "Blüte" else None}


def auto_light(conn, today: date) -> dict:
    """What 12/12 costs the autoflowers in the tent: light hours lost per day (against the last recorded day,
    else 18 h), and when the last of them should be ready (harvest forecast) as the date worth waiting for."""
    from . import planner  # late import: planner pulls in the strain statistics, only needed for this hint
    row = conn.execute("SELECT light_h FROM climate_day WHERE light_h IS NOT NULL ORDER BY day DESC LIMIT 1").fetchone()
    hours = row[0] if row and row[0] > 12 else 18.0
    ready = [r["harvest"] for r in planner.forecast(conn, today) if r["plant"] is not None and r["harvest"] and tasks.is_auto(r["plant"])]
    until = max(ready) if ready else None
    return {"hours": round(hours, 1), "lost": round(hours - 12, 1), "lost_pct": round((hours - 12) / hours * 100),
            "until": until, "days": (until - today).days if until else None}


def snooze(conn, today: date) -> None:
    events.kv_set(conn, "suggest.snooze", today.isoformat())
    conn.commit()


def apply(ha, conn, target: str, with_light: bool, now: datetime) -> bool:
    if not config.entity("phase") or not ha.call_service("input_select", "select_option",
                                                         {"entity_id": config.entity("phase"), "option": target}):
        return False
    script = config.entity("phase_script")
    light = with_light and target == "Blüte" and bool(script)
    if light and not ha.call_service(*script.split("."), {"an": config.current["phase_light_on"],
                                                           "aus": config.current["phase_light_off"]}):
        events.add_event(conn, now.strftime("%Y-%m-%dT%H:%M"), "phase",
                         tr("Box-Phase auf {target} umgestellt, Lichtwechsel fehlgeschlagen", target=tr(target)))
        return False
    events.add_event(conn, now.strftime("%Y-%m-%dT%H:%M"), "phase",
                     tr("Box-Phase auf {target} umgestellt", target=tr(target)) + (tr(" (Licht 12/12)") if light else ""))
    return True


def align(conn, ha, now: datetime) -> int:
    """The box is in Blüte but photoperiod plants still carry an earlier phase: bring them along.
    Autoflowers keep their own phase: 12/12 does not start their bloom."""
    box = config.state(ha, "phase")
    if box != "Blüte":
        return 0
    ts, n = now.strftime("%Y-%m-%dT%H:%M"), 0
    for pid in plants.occupied_plants(conn, ts):
        p = conn.execute("SELECT * FROM plant WHERE id=?", (pid,)).fetchone()
        if not tasks.is_auto(p) and plants.current_phase(conn, pid) in ORDER[:ORDER.index(box)]:
            plants.set_phase(conn, pid, box, ts)
            n += 1
    if n:
        events.add_event(conn, ts, "phase", tr("{n} Pflanze(n) auf {target} gesetzt", n=n, target=tr(box)))
    return n


def reminder(conn, ha, today: date) -> list[str]:
    s = suggestion(conn, ha, today)
    if not s:
        return []
    if s.get("align"):
        return [tr("{names}: Box ist in {target}, die Pflanze(n) noch nicht. Im Tagebuch angleichen.",
                   names=", ".join(s["names"]), target=tr(s["target"]))]
    return [tr("{names} in {target}, die Box-Phase steht noch auf {box}. Im Tagebuch auf dem Cockpit umstellen.",
               names=", ".join(s["names"]), target=tr(s["target"]), box=tr(s["box"]))]
