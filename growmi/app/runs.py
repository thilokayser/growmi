from datetime import date

OPEN_END = "9999-12-31T23:59"


def _groups(rows) -> list[list]:
    """Plants whose tent stays overlap (also via a chain of other plants) share a run."""
    out: list[list] = []
    end = ""
    for p in sorted(rows, key=lambda r: (r["eingesetzt_am"], r["id"])):
        if out and p["eingesetzt_am"] <= end:
            out[-1].append(p)
            end = max(end, p["ausgezogen_am"] or OPEN_END)
        else:
            out.append([p])
            end = p["ausgezogen_am"] or OPEN_END
    return out


def _run(conn, group, price: float) -> dict:
    ids = [p["id"] for p in group]
    marks = ",".join("?" * len(ids))
    start = min(p["eingesetzt_am"] for p in group)
    running = any(p["ausgezogen_am"] is None for p in group)
    end = None if running else max(p["ausgezogen_am"] for p in group)
    d0 = start[:10]
    d1 = date.today().isoformat() if running else end[:10]
    days = (date.fromisoformat(d1) - date.fromisoformat(d0)).days + 1
    clim = conn.execute("SELECT SUM(kwh), AVG(t_avg), AVG(rh_avg), AVG(vpd_ok_pct) FROM climate_day"
                        " WHERE day BETWEEN ? AND ?", (d0, d1)).fetchone()
    night = conn.execute("SELECT AVG(rh) FROM climate_hour WHERE light=0 AND day BETWEEN ? AND ?", (d0, d1)).fetchone()[0]
    kwh = clim[0] or 0.0
    strom = kwh * price if price > 0 else 0.0
    fert = conn.execute("SELECT COALESCE(SUM(wip.ml * wi.eur_per_ml), 0) FROM watering_item_plant wip"
                        f" JOIN watering_item wi ON wi.id=wip.item_id WHERE wi.eur_per_ml IS NOT NULL AND wip.plant_id IN ({marks})",
                        ids).fetchone()[0]
    water = conn.execute(f"SELECT COALESCE(SUM(liters), 0) FROM watering_plant WHERE plant_id IN ({marks})", ids).fetchone()[0]
    yields = [p["trocken_g"] for p in group if p["trocken_g"]]
    yield_g = sum(yields) if yields else None
    cost = strom + fert
    return {"per_plant": _per_plant(conn, group, d0, d1, price),
            "start": start, "end": end, "days": days, "plants": group, "kwh": kwh, "strom_eur": strom,
            "fert_eur": fert, "cost_eur": cost, "water_l": water, "yield_g": yield_g, "yield_n": len(yields),
            "eur_per_g": cost / yield_g if yield_g and cost else None,
            "t_avg": clim[1], "rh_avg": clim[2], "vpd_ok_pct": clim[3], "night_rh": night}


def _per_plant(conn, group, d0: str, d1: str, price: float) -> list[dict]:
    """Cost per plant: each day's kWh split evenly between the plants in the tent that day, plus its own fertilizer.
    In a perpetual tent that is never empty this is the only fair way to put a price on one plant."""
    today = date.today().isoformat()
    stay = {p["id"]: (p["eingesetzt_am"][:10], (p["ausgezogen_am"] or today)[:10]) for p in group}
    kwh = {p["id"]: 0.0 for p in group}
    for d in conn.execute("SELECT day, kwh FROM climate_day WHERE day BETWEEN ? AND ? AND kwh IS NOT NULL", (d0, d1)):
        present = [pid for pid, (a, b) in stay.items() if a <= d["day"] <= b]
        for pid in present:
            kwh[pid] += d["kwh"] / len(present)
    out = []
    for p in group:
        fert = conn.execute("SELECT COALESCE(SUM(wip.ml * wi.eur_per_ml), 0) FROM watering_item_plant wip JOIN watering_item wi"
                            " ON wi.id=wip.item_id WHERE wi.eur_per_ml IS NOT NULL AND wip.plant_id=?", (p["id"],)).fetchone()[0]
        cost = kwh[p["id"]] * max(price, 0) + fert
        out.append({"plant": p, "kwh": kwh[p["id"]], "cost_eur": cost, "yield_g": p["trocken_g"],
                    "eur_per_g": cost / p["trocken_g"] if p["trocken_g"] and cost else None})
    return out


def runs(conn, price_eur_kwh: float) -> list[dict]:
    """Grow runs, newest first."""
    rows = conn.execute("SELECT * FROM plant").fetchall()
    return [_run(conn, g, price_eur_kwh) for g in reversed(_groups(rows))]
