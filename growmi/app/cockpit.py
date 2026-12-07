from datetime import datetime, time, timedelta

from . import climate, config, events, heatmap, jobs, phase_link, plants, settings, tasks, thirst
from .i18n import tr

MODES = ("Auto", "Dauer an", "Dauer aus")
EXHAUST_MODES = ("Feuchteschutz", "Standard")


def _chart(ha, entity: str | None, title: str, unit: str, now: datetime, band: tuple[float, float] | None = None) -> dict | None:
    if not entity:
        return None
    vals = ha.history(entity, now - timedelta(hours=24), now)
    if len(vals) < 2:
        return None
    lo, hi = min(vals), max(vals)
    if band:  # the scale must show the whole target band, even when the values stay away from it
        lo, hi = min(lo, band[0]), max(hi, band[1])
    out = {"title": title, "unit": unit, "points": climate.polyline(vals, 300, 80, lo, hi), "min": min(vals), "max": max(vals),
           "first": tr("letzte 24 h"), "last": ""}
    if band:
        out["band"] = climate.band_box(band, lo, hi)
        out["target"] = f"{tr('Ziel')} {band[0]:g}–{band[1]:g} {unit}"
    return out


def vpd_mix(conn, box: str | None, now: datetime) -> dict | None:
    """Plants in different phases want different VPD (autoflowers keep their own phase): the daytime band weighted
    by how many plants stand in each phase. Only a hint, the HA automation keeps following the box phase."""
    counts: dict[str, int] = {}
    for pid in plants.occupied_plants(conn, now.strftime("%Y-%m-%dT%H:%M")):
        phase = plants.current_phase(conn, pid)
        if phase in plants.BOX_PHASES and heatmap.band(phase):
            counts[phase] = counts.get(phase, 0) + 1
    if len(counts) < 2:
        return None
    n = sum(counts.values())
    lo, hi = (round(sum(heatmap.band(ph)[i] * c for ph, c in counts.items()) / n, 2) for i in (0, 1))
    return {"band": (lo, hi), "box_band": heatmap.band(box),
            "counts": [(ph, counts[ph]) for ph in plants.BOX_PHASES if ph in counts]}


NIGHT_RH_LIMIT = {"Blüte": 70}  # % at lights off; other phases tolerate more. Wet nights in flower invite mould
NIGHT_RH_DEFAULT, NIGHT_COLD = 80, 18.0


def last_night(conn, now: datetime) -> dict | None:
    """The latest lights-off stretch from the hourly climate (light=0 hours in a row) against the light hours of the
    last day: averages, extremes and the hours outside the limits."""
    since = (now - timedelta(days=2)).date().isoformat()
    rows = conn.execute("SELECT * FROM climate_hour WHERE day >= ? AND light IS NOT NULL ORDER BY day DESC, hour DESC",
                        (since,)).fetchall()
    dark, i = [], 0
    while i < len(rows) and rows[i]["light"] == 1:
        i += 1
    while i < len(rows) and rows[i]["light"] == 0:
        dark.append(rows[i])
        i += 1
    rh = [r["rh"] for r in dark if r["rh"] is not None]
    temp = [r["temp"] for r in dark if r["temp"] is not None]
    if not rh or not temp:
        return None
    day = [r for r in rows[:24] if r["light"] == 1]
    phase = dark[0]["phase"] or jobs.last_box_phase(conn)
    limit = NIGHT_RH_LIMIT.get(phase, NIGHT_RH_DEFAULT)
    return {"day": dark[-1]["day"], "hours": len(dark), "rh_avg": sum(rh) / len(rh), "rh_max": max(rh),
            "t_avg": sum(temp) / len(temp), "t_min": min(temp), "rh_limit": limit,
            "humid_h": sum(v > limit for v in rh), "cold_h": sum(v < NIGHT_COLD for v in temp),
            "day_rh": (sum(d["rh"] for d in day if d["rh"] is not None) / max(1, sum(d["rh"] is not None for d in day))) if day else None,
            "day_t": (sum(d["temp"] for d in day if d["temp"] is not None) / max(1, sum(d["temp"] is not None for d in day))) if day else None}


def night_alerts(night: dict | None) -> list[str]:
    if not night:
        return []
    out = []
    if night["humid_h"] >= 2:
        out.append(tr("Letzte Nacht feucht: {h} h über {limit} % Luftfeuchte (max {max:.0f} %)",
                      h=night["humid_h"], limit=night["rh_limit"], max=night["rh_max"]))
    if night["cold_h"] >= 1:
        out.append(tr("Letzte Nacht kalt: {h} h unter 18 °C (min {min:.1f} °C)", h=night["cold_h"], min=night["t_min"]))
    return out


def status(ha, conn, now: datetime, reminder_days: int) -> dict:
    temp = events._float(config.state(ha, "temp"))
    battery = events._float(config.state(ha, "battery"))
    online = config.state(ha, "online")
    mode = config.state(ha, "fan_mode")
    alerts = []
    if online == "off":
        alerts.append(tr("Klimasensor offline: Werte eingefroren, Klimaregelung gesperrt"))
    if battery is not None and battery < 25:
        alerts.append(tr("Batterie schwach ({pct:.0f} %)", pct=battery))
    if temp is not None and temp >= events.HEAT_ON:
        alerts.append(tr("Hitze: {t:.1f} °C", t=temp))
    if mode in ("Dauer an", "Dauer aus"):
        alerts.append(tr("Ventilator manuell: {mode}, Zeitschaltung pausiert", mode=tr(mode)))
    maintenance = config.state(ha, "maintenance") == "active"
    if maintenance:
        alerts.append(tr("Wartungsmodus aktiv: Abluft, Ventilator und Alarme pausieren"))
    alerts += jobs.water_reminders(conn, now, reminder_days)
    alerts += thirst.alerts(conn, now.date())
    alerts += jobs.stock_reminders(conn)
    night = last_night(conn, now)
    if not maintenance:
        alerts += night_alerts(night)
    return {"night": night, "temperature": temp, "mode": mode, "online": online, "maintenance": maintenance, "alerts": alerts,
            "battery": f"{battery:.0f}" if battery is not None else None}


def build(ha, conn, options: dict, now: datetime) -> dict:
    current = status(ha, conn, now, jobs.reminder_days(conn, now, options))
    energy = config.entity("energy") or options.get("energy_entity")
    kwh = None
    if energy:
        vals = ha.history(energy, datetime.combine(now.date(), time.min), now)
        kwh = jobs.consumption(vals)
    price = settings.strompreis(ha, options)
    box = config.state(ha, "phase") or jobs.last_box_phase(conn)
    charts = {"temp": _chart(ha, config.entity("temp"), tr("Temperatur 24 h"), "°C", now, heatmap.TEMP_TARGET.get(box)),
              "rh": _chart(ha, config.entity("rh"), tr("Luftfeuchte 24 h"), "%", now, heatmap.RH_TARGET.get(box)),
              "vpd": _chart(ha, config.entity("vpd"), tr("VPD 24 h"), "kPa", now, heatmap.band(box))}
    return {
        "devices": [{"name": d["name"], "on": None if not d.get("entity") or (s := ha.state(d["entity"])) is None else s == "on"}
                    for d in config.devices()],
        **current,
        "modes": MODES, "exhaust_mode": config.state(ha, "exhaust_mode"), "exhaust_modes": EXHAUST_MODES,
        "has_fan": bool(config.entity("fan_mode")), "has_exhaust": bool(config.entity("exhaust_mode")),
        "has_maintenance": bool(config.entity("maintenance")), "has_battery": bool(config.entity("battery")),
        "tasks": tasks.due_tasks(conn, now.date()),
        "charts": [c for c in (charts["temp"], charts["rh"], charts["vpd"]) if c],
        "ranges": {k: f"{c['min']:g} – {c['max']:g}" for k, c in charts.items() if c},
        "kwh": f"{kwh:.2f}" if kwh is not None else None,
        "eur": f"{kwh * price:.2f}" if kwh is not None and price > 0 else None,
        "events": events.list_events(conn, 8), "today_iso": now.date().isoformat(),
        "phase_suggestion": phase_link.suggestion(conn, ha, now.date()), "back": "/cockpit",
        "vpd_mix": vpd_mix(conn, box, now),
    }
