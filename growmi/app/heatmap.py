from datetime import date, datetime, timedelta

from . import config
from .i18n import tr

VPD_TARGET = {"Keimling": (0.4, 0.8), "Wachstum": (0.8, 1.2), "Blüte": (1.2, 1.6)}  # same bands as the dashboard card
NIGHT_BAND = (0.5, 0.9)
# typical daytime values for cannabis per box phase (not learned from the sensor)
TEMP_TARGET = {"Keimling": (22, 26), "Wachstum": (22, 28), "Blüte": (20, 26)}  # °C
RH_TARGET = {"Keimling": (65, 75), "Wachstum": (50, 70), "Blüte": (40, 50)}  # %


def band(phase: str | None) -> tuple[float, float] | None:
    """Daytime VPD band of a phase: the install's own setting wins over the default."""
    own = config.current.get("vpd_bands", {}).get(phase or "")
    return tuple(own) if own else VPD_TARGET.get(phase or "")
DAYS = 10


def _points(ha, key: str, start, end) -> list:
    e = config.entity(key)
    return ha.history_points(e, start, end) if e else []


def hourly_means(points: list, day: date) -> dict[int, float]:
    """Time-weighted mean per hour from [(datetime, value)] state changes; hours without data are left out."""
    pts = sorted(points)
    out = {}
    for h in range(24):
        start = datetime(day.year, day.month, day.day, h)
        end = start + timedelta(hours=1)
        known = [v for t, v in pts if t <= start]
        cur, t0 = (known[-1] if known else None), start
        total = covered = 0.0
        for t, v in pts:
            if start < t < end:
                if cur is not None:
                    total += cur * (t - t0).total_seconds()
                    covered += (t - t0).total_seconds()
                cur, t0 = v, t
        if cur is not None:
            total += cur * (end - t0).total_seconds()
            covered += (end - t0).total_seconds()
        if covered >= 900:
            out[h] = total / covered
    return out


def classify(vpd: float, light: bool, phase: str | None) -> int:
    """-1 too humid (VPD below the band), 0 in band, +1 too dry."""
    lo, hi = (band(phase) or band("Wachstum")) if light else NIGHT_BAND
    return -1 if vpd < lo else 1 if vpd > hi else 0


NIGHT_T_MIN = 18  # °C, below this a dark tent counts as cold (same limit as the cockpit's night tile)


def causes(status: int, temp: float | None, rh: float | None, phase: str | None, light: bool = True) -> list[str]:
    """Why the VPD is off its band. VPD rises with heat and dry air and falls with cold and humid air: names what is
    outside the phase's temperature / humidity range; with both inside, the air is too dry or humid for the temperature."""
    if not status:
        return []
    t_lo, t_hi = TEMP_TARGET.get(phase or "", TEMP_TARGET["Wachstum"])
    r_lo, r_hi = RH_TARGET.get(phase or "", RH_TARGET["Wachstum"])
    if not light:
        t_lo = NIGHT_T_MIN
    if status > 0:
        out = [k for k, hit in (("warm", temp is not None and temp > t_hi), ("trocken", rh is not None and rh < r_lo)) if hit]
        return out or ["trocken"]
    out = [k for k, hit in (("kalt", temp is not None and temp < t_lo), ("feucht", rh is not None and rh > r_hi)) if hit]
    return out or ["feucht"]


def cause_words(keys: list[str]) -> str:
    words = {"warm": tr("zu warm"), "kalt": tr("zu kalt"), "trocken": tr("zu trocken"), "feucht": tr("zu feucht")}
    return ", ".join(words[k] for k in keys)


def reason(status: int, temp: float | None, rh: float | None, phase: str | None, light: bool = True) -> str:
    """'zu warm, zu trocken (29.5 °C · 38 %)' for a VPD off its band, '' inside it."""
    keys = causes(status, temp, rh, phase, light)
    if not keys:
        return ""
    vals = " · ".join(v for v in (f"{temp:.1f} °C" if temp is not None else "", f"{rh:.0f} %" if rh is not None else "") if v)
    return cause_words(keys) + (f" ({vals})" if vals else "")


def catch_up_hours(conn, ha, now: datetime) -> None:
    from .jobs import on_hours  # late import: jobs imports this module
    for back in range(DAYS - 1, -1, -1):
        day = (now - timedelta(days=back)).date()
        complete = 24 if day < now.date() else now.hour
        have = {r["hour"] for r in conn.execute("SELECT hour FROM climate_hour WHERE day=?", (day.isoformat(),))}
        if all(h in have for h in range(complete)):
            continue
        start = datetime(day.year, day.month, day.day)
        end = start + timedelta(days=1)
        vpd = hourly_means(_points(ha, "vpd", start, end), day)
        temp = hourly_means(_points(ha, "temp", start, end), day)
        rh = hourly_means(_points(ha, "rh", start, end), day)
        light = ha.history_states(config.role_entity("licht"), start, end) if config.role_entity("licht") else []
        for h in range(complete):
            if h in have or h not in vpd:
                continue
            h0 = start + timedelta(hours=h)
            phase = conn.execute("SELECT phase FROM box_phase_change WHERE ts <= ? ORDER BY ts DESC, id DESC LIMIT 1",
                                 (h0.strftime("%Y-%m-%dT%H:%M"),)).fetchone()
            on = int(on_hours(light, h0 + timedelta(hours=1), h0) >= 0.5) if light else None
            conn.execute("INSERT OR REPLACE INTO climate_hour(day, hour, vpd, temp, rh, light, phase) VALUES (?,?,?,?,?,?,?)",
                         (day.isoformat(), h, round(vpd[h], 3), temp.get(h), rh.get(h), on, phase["phase"] if phase else None))
    conn.commit()


def build(conn, days: int = DAYS) -> dict:
    shown = sorted(r[0] for r in conn.execute("SELECT DISTINCT day FROM climate_hour ORDER BY day DESC LIMIT ?", (days,)))
    cells = {}
    rows = list(conn.execute(f"SELECT * FROM climate_hour WHERE day IN ({','.join('?' * len(shown))})", shown)) if shown else []
    lights = {(r["day"], r["hour"]): r["light"] for r in rows}
    for r in rows:
        prev = lights.get((r["day"], r["hour"] - 1)) if r["hour"] else lights.get(((date.fromisoformat(r["day"]) - timedelta(days=1)).isoformat(), 23))
        ramp = bool(r["light"]) and prev == 0  # first hour after lights-on: the box is still warming up, judge it like the night
        light = bool(r["light"]) and not ramp
        status = classify(r["vpd"], light, r["phase"])
        cells[(r["day"], r["hour"])] = {"vpd": r["vpd"], "status": status,
                                        "causes": causes(status, r["temp"], r["rh"], r["phase"], light),
                                        "why": reason(status, r["temp"], r["rh"], r["phase"], light)}
    spots = []
    for h in range(24):
        hour = [c for (d, hh), c in cells.items() if hh == h]
        off = [c for c in hour if c["status"]]
        if len(hour) >= 3 and len(off) / len(hour) >= 0.6:
            low = sum(c["status"] < 0 for c in off)
            spots.append((h, "feucht" if low >= len(off) - low else "trocken", len(off), len(hour),
                          [c["causes"] for c in off if (c["status"] < 0) == (low >= len(off) - low)]))
    weak, i = [], 0
    while i < len(spots):
        j = i
        while j + 1 < len(spots) and spots[j + 1][0] == spots[j][0] + 1 and spots[j + 1][1] == spots[i][1]:
            j += 1
        grp = spots[i:j + 1]
        k, n = round(sum(g[2] for g in grp) / len(grp)), round(sum(g[3] for g in grp) / len(grp))
        seen = [c for g in grp for c in g[4]]
        # the causes behind at least half of these hours, e.g. 'zu warm' rather than just 'VPD zu hoch'
        keys = [key for key in ("warm", "trocken", "kalt", "feucht") if sum(key in c for c in seen) * 2 >= len(seen)]
        word = cause_words(keys) if keys else tr("zu feucht (VPD zu niedrig)") if grp[0][1] == "feucht" else tr("zu trocken (VPD zu hoch)")
        weak.append(tr("Meist {word}: {a:02d}–{b:02d} Uhr ({k} von {n} Tagen)", word=word, a=grp[0][0], b=grp[-1][0] + 1, k=k, n=n))
        i = j + 1
    return {"days": shown, "cells": cells, "weak": weak}
