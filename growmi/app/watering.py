from datetime import date
from typing import NamedTuple

from . import plants, tasks
from .i18n import tr


class RecipeItem(NamedTuple):
    fertilizer_id: int
    produkt: str
    hersteller: str
    ml_per_l: float


FERT_EDITABLE = {"produkt", "hersteller", "n", "p", "k", "filename", "preis_eur", "flasche_ml"}


def _check_npk(**parts) -> None:
    for name, v in parts.items():
        if v is not None and not 0 <= v <= 100:
            raise ValueError(tr("{name} muss zwischen 0 und 100 liegen", name=name.upper()))


def _check_price(**parts) -> None:
    for name, v in parts.items():
        if v is not None and v <= 0:
            raise ValueError(tr("{name} muss größer als 0 sein", name=name))


def add_fertilizer(conn, produkt: str, hersteller: str, *, n: float | None = None, p: float | None = None,
                   k: float | None = None, filename: str | None = None, preis_eur: float | None = None,
                   flasche_ml: float | None = None) -> int:
    _check_npk(n=n, p=p, k=k)
    _check_price(preis_eur=preis_eur, flasche_ml=flasche_ml)
    cur = conn.execute("INSERT INTO fertilizer(produkt, hersteller, n, p, k, filename, preis_eur, flasche_ml)"
                       " VALUES (?,?,?,?,?,?,?,?)", (produkt, hersteller, n, p, k, filename, preis_eur, flasche_ml))
    conn.commit()
    return cur.lastrowid


def update_fertilizer(conn, fertilizer_id: int, **fields) -> None:
    bad = set(fields) - FERT_EDITABLE
    if bad:
        raise ValueError(tr("Nicht änderbar: {bad}", bad=sorted(bad)))
    _check_npk(**{k: v for k, v in fields.items() if k in ("n", "p", "k")})
    _check_price(**{k: v for k, v in fields.items() if k in ("preis_eur", "flasche_ml")})
    if fields:
        sets = ", ".join(f"{k}=?" for k in fields)
        conn.execute(f"UPDATE fertilizer SET {sets} WHERE id=?", (*fields.values(), fertilizer_id))
        conn.commit()


def delete_fertilizer(conn, fertilizer_id: int) -> str | None:
    """Returns the reference image filename (if any) so the caller can delete the file."""
    # watering_item holds a snapshot and has no link to fertilizer, so old entries stay intact
    row = conn.execute("SELECT filename FROM fertilizer WHERE id=?", (fertilizer_id,)).fetchone()
    conn.execute("DELETE FROM recipe_item WHERE fertilizer_id=?", (fertilizer_id,))
    conn.execute("DELETE FROM fertilizer WHERE id=?", (fertilizer_id,))
    conn.commit()
    return row["filename"] if row else None


def set_recipe(conn, box_phase: str, items: list[tuple[int, float]]) -> None:
    if box_phase not in plants.BOX_PHASES:
        raise ValueError(tr("Unbekannte Box-Phase: {phase!r}", phase=box_phase))
    known = {r[0] for r in conn.execute("SELECT id FROM fertilizer")}
    if any(fid not in known for fid, _ in items):
        raise ValueError(tr("Dünger existiert nicht mehr, bitte Seite neu laden"))
    conn.execute("DELETE FROM recipe_item WHERE box_phase=?", (box_phase,))
    conn.executemany("INSERT INTO recipe_item(box_phase, fertilizer_id, ml_per_l) VALUES (?,?,?)",
                     [(box_phase, fid, ml) for fid, ml in items])
    conn.commit()


def get_recipe(conn, box_phase: str) -> list[RecipeItem]:
    rows = conn.execute(
        "SELECT f.id, f.produkt, f.hersteller, r.ml_per_l FROM recipe_item r"
        " JOIN fertilizer f ON f.id=r.fertilizer_id WHERE r.box_phase=? ORDER BY f.produkt", (box_phase,))
    return [RecipeItem(*tuple(r)) for r in rows]


def add_watering(conn, *, ts: str, liters: float, items: list[tuple[int, float]],
                 plant_ids: list[int] | None = None, ph: float | None = None,
                 ec: float | None = None, plant_liters: dict[int, float] | None = None,
                 plant_ml: dict[int, dict[int, float]] | None = None) -> int:
    """`plant_liters` (plant id -> litres) records an amount per plant, otherwise `liters` is split equally.
    `plant_ml` (plant id -> fertilizer id -> ml) records the fertilizer per plant, otherwise `items`
    (fertilizer id, ml per litre) are applied to each plant's litres."""
    if plant_liters is not None:
        if any(v <= 0 for v in plant_liters.values()):
            raise ValueError(tr("Liter müssen größer als 0 sein"))
        plant_ids, liters = list(plant_liters), sum(plant_liters.values())
    if liters <= 0:
        raise ValueError(tr("Liter müssen größer als 0 sein"))
    if plant_ids is None:
        plant_ids = plants.occupied_plants(conn, ts)
    if not plant_ids:
        raise ValueError(tr("Keine Pflanze ausgewählt"))
    plant_ids = sorted(set(plant_ids))
    plants.require_plants(conn, plant_ids)
    plant_liters = plant_liters or {pid: liters / len(plant_ids) for pid in plant_ids}
    if plant_ml is None:
        plant_ml = {pid: {fid: per_l * plant_liters[pid] for fid, per_l in items} for pid in plant_ids}
    by_fert = _by_fert(conn, plant_ml)
    cur = conn.execute("INSERT INTO watering(ts, liters, ph, ec) VALUES (?,?,?,?)", (ts, liters, ph, ec))
    _store(conn, cur.lastrowid, liters, plant_liters, by_fert, {})
    conn.commit()
    return cur.lastrowid


def _by_fert(conn, plant_ml: dict[int, dict[int, float]]) -> dict[int, dict[int, float]]:
    """plant -> fertilizer -> ml turned into fertilizer -> plant -> ml, validated, zeros dropped."""
    by_fert: dict[int, dict[int, float]] = {}
    for pid, amounts in plant_ml.items():
        for fid, ml in amounts.items():
            if ml < 0:
                raise ValueError(tr("Düngermenge darf nicht negativ sein"))
            if ml > 0:
                by_fert.setdefault(fid, {})[pid] = ml
    known = {r[0] for r in conn.execute("SELECT id FROM fertilizer")}
    if any(fid not in known for fid in by_fert):
        raise ValueError(tr("Unbekannter Dünger"))
    return by_fert


def _store(conn, wid, liters, plant_liters, by_fert, snapshots) -> None:
    """Writes the per-plant litres and fertilizer of a watering; `snapshots` keeps the price of items edited later."""
    conn.executemany("INSERT INTO watering_plant(watering_id, plant_id, liters) VALUES (?,?,?)",
                     [(wid, pid, l) for pid, l in plant_liters.items()])
    for fid, per_plant in by_fert.items():
        f = conn.execute("SELECT produkt, hersteller, preis_eur, flasche_ml FROM fertilizer WHERE id=?", (fid,)).fetchone()
        eur_per_ml = snapshots.get((f["produkt"], f["hersteller"]),
                                   f["preis_eur"] / f["flasche_ml"] if f["preis_eur"] and f["flasche_ml"] else None)
        total = sum(per_plant.values())
        cur = conn.execute("INSERT INTO watering_item(watering_id, produkt, hersteller, ml_per_l, ml_total, eur_per_ml)"
                           " VALUES (?,?,?,?,?,?)", (wid, f["produkt"], f["hersteller"], total / liters, total, eur_per_ml))
        conn.executemany("INSERT INTO watering_item_plant(item_id, plant_id, ml) VALUES (?,?,?)",
                         [(cur.lastrowid, pid, ml) for pid, ml in per_plant.items()])


def raw_amounts(data) -> tuple[dict[int, str], dict[tuple[int, int], str]]:
    """Form fields liters_<plant> and ml_<plant>_<fertilizer> as typed (to show again after an error)."""
    liters = {int(k[7:]): str(v) for k, v in data.items() if k.startswith("liters_") and k[7:].isdigit()}
    ml = {tuple(map(int, k[3:].split("_"))): str(v) for k, v in data.items()
          if k.startswith("ml_") and k.count("_") == 2 and k[3:].replace("_", "").isdigit()}
    return liters, ml


def parse_amounts(liters: dict[int, str], ml: dict[tuple[int, int], str]):
    """Typed text to numbers: litres per watered plant (empty = not watered) and ml per plant and fertilizer."""
    amounts = {pid: plants.parse_decimal(v) for pid, v in liters.items() if v.strip()}
    if not amounts:
        raise ValueError(tr("Bitte bei mindestens einer Pflanze Liter eintragen"))
    plant_ml = {pid: {fid: plants.parse_decimal(v, allow_zero=True) for (p, fid), v in ml.items() if p == pid and v.strip()}
                for pid in amounts}
    return amounts, plant_ml


def replace_amounts(conn, wid: int, plant_liters: dict[int, float], plant_ml: dict[int, dict[int, float]]) -> None:
    """Edit of a watering: new litres and fertilizer per plant; the prices recorded then stay."""
    if not plant_liters or any(v <= 0 for v in plant_liters.values()):
        raise ValueError(tr("Liter müssen größer als 0 sein"))
    plants.require_plants(conn, list(plant_liters))
    by_fert = _by_fert(conn, {p: m for p, m in plant_ml.items() if p in plant_liters})
    snapshots = {(r["produkt"], r["hersteller"]): r["eur_per_ml"]
                 for r in conn.execute("SELECT produkt, hersteller, eur_per_ml FROM watering_item WHERE watering_id=?", (wid,))}
    conn.execute("DELETE FROM watering_plant WHERE watering_id=?", (wid,))
    conn.execute("DELETE FROM watering_item WHERE watering_id=?", (wid,))
    liters = sum(plant_liters.values())
    conn.execute("UPDATE watering SET liters=? WHERE id=?", (liters, wid))
    _store(conn, wid, liters, plant_liters, by_fert, snapshots)
    conn.commit()


PLAN_TYPES = ("", "auto")  # '' = the plan for all plants, 'auto' = own plan for autoflowers (shorter bloom)


def set_week_plan(conn, box_phase: str, week: int, items: list[tuple[int, float]], water_only: bool, typ: str = "") -> None:
    if box_phase not in plants.BOX_PHASES:
        raise ValueError(tr("Unbekannte Box-Phase: {phase!r}", phase=box_phase))
    if typ not in PLAN_TYPES:
        raise ValueError(tr("Unbekannter Plan-Typ"))
    known = {r[0] for r in conn.execute("SELECT id FROM fertilizer")}
    if any(fid not in known for fid, _ in items):
        raise ValueError(tr("Dünger existiert nicht mehr, bitte Seite neu laden"))
    conn.execute("DELETE FROM recipe_week WHERE box_phase=? AND week=? AND typ=?", (box_phase, week, typ))
    conn.execute("DELETE FROM recipe_week_flag WHERE box_phase=? AND week=? AND typ=?", (box_phase, week, typ))
    if items or water_only:
        conn.execute("INSERT INTO recipe_week_flag(box_phase, week, water_only, typ) VALUES (?,?,?,?)",
                     (box_phase, week, int(water_only), typ))
        conn.executemany("INSERT INTO recipe_week(box_phase, week, fertilizer_id, ml_per_l, typ) VALUES (?,?,?,?,?)",
                         [(box_phase, week, fid, ml, typ) for fid, ml in items])
    conn.commit()


def get_week_plan(conn, box_phase: str, week: int, typ: str = ""):
    flag = conn.execute("SELECT water_only FROM recipe_week_flag WHERE box_phase=? AND week=? AND typ=?",
                        (box_phase, week, typ)).fetchone()
    if flag is None:
        return None
    rows = conn.execute("SELECT f.id, f.produkt, f.hersteller, r.ml_per_l FROM recipe_week r JOIN fertilizer f"
                        " ON f.id=r.fertilizer_id WHERE r.box_phase=? AND r.week=? AND r.typ=? ORDER BY f.produkt",
                        (box_phase, week, typ))
    return [RecipeItem(*tuple(r)) for r in rows], bool(flag["water_only"])


def has_week_plan(conn, box_phase: str, typ: str) -> bool:
    return conn.execute("SELECT 1 FROM recipe_week_flag WHERE box_phase=? AND typ=? LIMIT 1", (box_phase, typ)).fetchone() is not None


def plant_phase_week(conn, plant_id: int, today) -> tuple[str, int] | None:
    """An autoflower's own phase and week: its cycle ignores the box light, so the box week means nothing to it.
    None for photoperiod plants (they follow the box) and for plants outside the box phases."""
    p = conn.execute("SELECT * FROM plant WHERE id=?", (plant_id,)).fetchone()
    if p is None or not tasks.is_auto(p):
        return None
    phase = plants.current_phase(conn, plant_id)
    if phase not in plants.BOX_PHASES:
        return None
    ab = conn.execute("SELECT MIN(ab) FROM plant_phase WHERE plant_id=? AND phase=?", (plant_id, phase)).fetchone()[0]
    return phase, (today - date.fromisoformat(ab[:10])).days // 7 + 1


def plan_position(conn, today, plant_id: int | None = None) -> tuple[str, str, int] | None:
    """Which week plan applies and where in it: (plan type, phase, week). The box's position, or with an
    autoflower's id its own; an autoflower uses the autoflower plan once that phase has one."""
    from . import jobs  # late import: jobs does not import this module, but keep the dependency one-way
    own = plant_id is not None and plant_phase_week(conn, plant_id, today)
    if own:
        return ("auto" if has_week_plan(conn, own[0], "auto") else "", *own)
    pw = jobs.phase_week(conn, today)
    return ("", *pw) if pw else None


def current_recipe(conn, today, plant_id: int | None = None) -> dict:
    """What the box should get now: this week's plan if there is one, else the recipe of the box phase.
    With an autoflower's id: the same, counted from the plant's own phase."""
    pos = plan_position(conn, today, plant_id)
    if pos is None:
        return {"source": None, "items": [], "label": "", "phase": None, "week": None, "typ": ""}
    typ, phase, week = pos
    plan = get_week_plan(conn, phase, week, typ)
    if plan:
        items, water_only = plan
        names = ", ".join(f"{i.produkt} {i.ml_per_l:g} ml/L" for i in items)
        label = (tr("Wochenplan Autoflower {phase} Woche {week}: ", phase=tr(phase), week=week) if typ else
                 tr("Wochenplan {phase} Woche {week}: ", phase=tr(phase), week=week)) + (tr("Nur Wasser") if water_only else names)
        return {"source": "plan", "items": [(i.fertilizer_id, i.ml_per_l) for i in items], "label": label,
                "phase": phase, "week": week, "typ": typ}
    items = get_recipe(conn, phase)
    return {"source": "phase", "items": [(i.fertilizer_id, i.ml_per_l) for i in items], "label": phase,
            "phase": phase, "week": week, "typ": typ}


def plants_in_plan(conn, box_phase: str, typ: str, today) -> dict[int, list]:
    """Week of a plan -> the plants in the tent that this week feeds right now."""
    out: dict[int, list] = {}
    for pid in plants.occupied_plants(conn, plants.now_ts()):
        pos = plan_position(conn, today, pid)
        if pos and pos[:2] == (typ, box_phase) and plants.current_phase(conn, pid) == box_phase:
            out.setdefault(pos[2], []).append(conn.execute("SELECT id, slot, sorte FROM plant WHERE id=?", (pid,)).fetchone())
    return out


def plant_recipe(conn, plant_id: int, today) -> str:
    """Recipe choice that fits the plant's own phase: this week's plan if the box is in that phase (an autoflower:
    its own plan week), else the phase recipe; drying or harvested plants get water only. A seedling in a flowering
    box gets no bloom feed."""
    phase = plants.current_phase(conn, plant_id)
    if phase not in plants.BOX_PHASES:
        return "wasser"
    cur = current_recipe(conn, today, plant_id)
    return "plan" if cur["source"] == "plan" and cur["phase"] == phase else phase


def items_per_plant(conn, rezept: str, today, plant_ids) -> dict[int, list[tuple[int, float]]]:
    """Items for each plant: 'pflanze' resolves the recipe per plant, any other choice is the same for all."""
    if rezept == "pflanze":
        return {pid: items_for(conn, plant_recipe(conn, pid, today), today, pid) for pid in plant_ids}
    items = items_for(conn, rezept, today)
    return {pid: items for pid in plant_ids}


def items_for(conn, rezept: str, today, plant_id: int | None = None) -> list[tuple[int, float]]:
    """Fertilizer items for the recipe choice of a watering form: a phase name, 'plan' or 'wasser'.
    With a plant id, 'plan' is that plant's plan week (differs from the box only for autoflowers)."""
    if rezept == "plan":
        cur = current_recipe(conn, today, plant_id)
        if cur["source"] != "plan":
            raise ValueError(tr("Kein Wochenplan für diese Woche hinterlegt"))
        return cur["items"]
    if rezept in plants.BOX_PHASES:
        return [(r.fertilizer_id, r.ml_per_l) for r in get_recipe(conn, rezept)]
    return []
