from datetime import date

from . import tasks

SEGMENTS = ("Keimling", "Wachstum", "Blüte")


def _day(ts: str) -> date:
    return date.fromisoformat(ts[:10])


def plant_durations(conn, pid: int) -> dict:
    """Days per phase (None when the plant never had it) and `total` from germination to drying/harvest."""
    p = conn.execute("SELECT * FROM plant WHERE id=?", (pid,)).fetchone()
    end = _day(p["ausgezogen_am"]) if p["ausgezogen_am"] else None
    rows = conn.execute("SELECT phase, ab FROM plant_phase WHERE plant_id=? ORDER BY ab, id", (pid,)).fetchall()
    out = {s: None for s in SEGMENTS}
    out["total"] = None
    for i, r in enumerate(rows):
        if r["phase"] not in SEGMENTS:
            continue
        stop = _day(rows[i + 1]["ab"]) if i + 1 < len(rows) else end
        if stop is not None:
            out[r["phase"]] = (out[r["phase"]] or 0) + max((stop - _day(r["ab"])).days, 0)
    dry = next((_day(r["ab"]) for r in rows if r["phase"] in ("Trocknung", "Geerntet")), None)
    stop = min([d for d in (dry, end) if d is not None], default=None)
    if stop is not None:
        out["total"] = max((stop - _day(p["keimdatum"] or p["eingesetzt_am"])).days, 0)
    return out


def _harvested(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM plant WHERE ausgezogen_am IS NOT NULL ORDER BY id").fetchall()
    return [{"sorte": p["sorte"], "auto": tasks.is_auto(p), **plant_durations(conn, p["id"])} for p in rows]


def _avg(vals: list) -> float | None:
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else None


def by_strain(conn) -> list[dict]:
    groups: dict[tuple, list[dict]] = {}
    for d in _harvested(conn):
        groups.setdefault((d["sorte"].lower(), d["auto"]), []).append(d)
    return [{"sorte": g[0]["sorte"], "auto": auto, "n": len(g), **{k: _avg([d[k] for d in g]) for k in (*SEGMENTS, "total")}}
            for (_, auto), g in sorted(groups.items(), key=lambda kv: kv[0])]


def estimate(conn, sorte: str, auto: bool) -> tuple[int | None, int]:
    """Own average in days (autos: total, photo plants: bloom) of the same strain and the number of plants behind it."""
    key = "total" if auto else "Blüte"
    vals = [d[key] for d in _harvested(conn) if d["sorte"].lower() == sorte.lower() and d["auto"] == auto and d[key] is not None]
    return (round(sum(vals) / len(vals)), len(vals)) if vals else (None, 0)
