from datetime import datetime, timedelta
from statistics import median

from .i18n import tr


def _history(conn, plant_id: int) -> list[tuple[datetime, float]]:
    rows = conn.execute("SELECT w.ts, wp.liters FROM watering_plant wp JOIN watering w ON w.id=wp.watering_id"
                        " WHERE wp.plant_id=? AND wp.liters > 0 ORDER BY w.ts, w.id", (plant_id,)).fetchall()
    return [(datetime.fromisoformat(r["ts"][:16] if "T" in r["ts"] else r["ts"] + "T00:00"), r["liters"]) for r in rows]


def suggestion(conn, plant_id: int, today) -> dict | None:
    """Amount and rhythm from the plant's own waterings; `trend` says whether it drinks less or more than usual."""
    hist = _history(conn, plant_id)
    if len(hist) < 3:
        return None
    amounts = [l for _, l in hist[-5:]]
    stamps = [t for t, _ in hist[-6:]]
    gaps = [(b - a).total_seconds() / 86400 for a, b in zip(stamps, stamps[1:])]
    med_l, med_gap = median(amounts), median(gaps)
    interval = max(1, round(med_gap))
    last_gap, last_l = gaps[-1], amounts[-1]
    trend = None
    if last_gap > 1.6 * med_gap or last_l < 0.6 * med_l:
        trend = "weniger"
    elif last_gap < 0.6 * med_gap or last_l > 1.5 * med_l:
        trend = "mehr"
    return {"liters": round(med_l * 4) / 4, "interval": interval,
            "next": stamps[-1].date() + timedelta(days=interval), "trend": trend,
            "last_l": last_l, "last_gap": round(last_gap)}


def _num(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def liters_text(s: dict | None, last: float | None) -> str:
    """Prefill for a litres field: the suggestion, else the last amount."""
    v = s["liters"] if s else last
    return f"{v:g}" if v else ""


def hint(s: dict | None) -> str:
    """The muted line on the watering pages."""
    if not s:
        return ""
    return tr("Vorschlag {l} L, etwa alle {d} Tage, als Nächstes am {date}.",
              l=_num(s["liters"]), d=s["interval"], date=s["next"].strftime("%d.%m."))


def alerts(conn, today) -> list[str]:
    out = []
    for p in conn.execute("SELECT id, sorte FROM plant WHERE ausgezogen_am IS NULL ORDER BY id"):
        s = suggestion(conn, p["id"], today)
        if s and s["trend"] == "weniger":
            out.append(tr("{name} trinkt weniger als sonst: zuletzt {l} L nach {d} Tagen",
                          name=p["sorte"], l=_num(s["last_l"]), d=s["last_gap"]))
    return out
