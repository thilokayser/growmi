import copy

from app import config, plants


def form(**over):
    base = {**{k: config.EXAMPLE[k] for k in config.ENTITY_KEYS}, "lang": "de", "phase_link": "on", "phase_light_on": "08:00",
            "phase_light_off": "20:00", "slots": "\n".join(config.EXAMPLE["slots"]),
            "dev_key": ["lampe"], "dev_name": ["Licht"], "dev_wear_name": ["Lampe"],
            "dev_entity": ["switch.licht"], "dev_role": ["licht"], "dev_limit": ["25000"]}
    return {**base, **over}


def test_default_slot_names_follow_the_language(web):
    from app import i18n
    config.save(web.conn(), config.EMPTY)
    assert "Platz 1" in web.client.get("/einstellungen").text
    web.client.post("/einstellungen", data=form(lang="en", slots="Spot 1\nSpot 2\nmy corner"))
    assert config.current["slots"] == ["", "", "my corner"]
    assert config.slot_names() == ["Spot 1", "Spot 2", "my corner"]
    i18n.set_lang("de")
    assert config.slot_names()[:2] == ["Platz 1", "Platz 2"]


def test_page_renders_fresh(web):
    config.save(web.conn(), config.EMPTY)
    r = web.client.get("/einstellungen")
    assert r.status_code == 200 and "Einstellungen" in r.text and "Platz 1" in r.text


def test_page_shows_saved_values(web):
    assert "sensor.growbox_temperatur" in web.client.get("/einstellungen").text


def test_save_entities_and_use(web):
    r = web.client.post("/einstellungen", data=form(temp="sensor.zelt_temp", slots="Links\nRechts\nHinten"))
    assert r.status_code == 303
    assert config.entity("temp") == "sensor.zelt_temp" and config.slot_count() == 3
    assert config.devices()[0]["entity"] == "switch.licht"
    assert config.current["phase_light_on"] == "08:00:00"


def test_new_device_gets_a_key(web):
    web.client.post("/einstellungen", data=form(
        dev_key=["lampe", ""], dev_name=["Licht", "Zusatz Pumpe"], dev_wear_name=["Lampe", ""],
        dev_entity=["switch.licht", "switch.pumpe"], dev_role=["licht", ""], dev_limit=["25000", ""]))
    assert [d["key"] for d in config.devices()] == ["lampe", "zusatz-pumpe"]


def test_empty_device_row_is_dropped(web):
    web.client.post("/einstellungen", data=form(
        dev_key=["lampe", ""], dev_name=["Licht", ""], dev_wear_name=["Lampe", ""],
        dev_entity=["switch.licht", ""], dev_role=["licht", ""], dev_limit=["25000", ""]))
    assert len(config.devices()) == 1


def test_invalid_entity_rejected_400(web):
    r = web.client.post("/einstellungen", data=form(temp="kein entity"))
    assert r.status_code == 400 and "keine Entity-ID" in r.text
    assert config.entity("temp") == "sensor.growbox_temperatur"


def test_shrinking_below_occupied_rejected(web):
    c = web.conn()
    plants.add_plant(c, sorte="A", hersteller="", keimdatum="2026-10-01", slot=4, phase="Keimling")
    c.commit()
    r = web.client.post("/einstellungen", data=form(slots="a\nb\nc"))
    assert r.status_code == 400 and "Platz 4" in r.text and config.slot_count() == 4


def test_test_button_reports_state_and_missing(web):
    web.ha.states["sensor.x"] = "21.5"
    assert web.client.get("/einstellungen/test", params={"entity": "sensor.x"}).json() == {"ok": True, "state": "21.5"}
    assert web.client.get("/einstellungen/test", params={"entity": "sensor.nix"}).json()["ok"] is False
    assert web.client.get("/einstellungen/test", params={"entity": "müll"}).status_code == 400


def test_datalist_offers_ha_entities(web):
    web.ha.states["sensor.mein_sensor"] = "1"
    assert "sensor.mein_sensor" in web.client.get("/einstellungen").text


def test_public_twin_404(pub):
    for path in ("/einstellungen", "/einstellungen/test?entity=sensor.x"):
        assert pub.client.get("/s/secret123" + path).status_code == 404
    assert pub.client.post("/s/secret123/einstellungen", data=form()).status_code == 404


def test_public_quick_page_for_slot_above_four(pub):
    config.save(pub.conn(), {**config.EXAMPLE, "slots": [f"P{i}" for i in range(1, 7)]})
    assert pub.client.get("/s/secret123/platz/6").status_code in (200, 307)
    assert pub.client.get("/s/secret123/platz/7").status_code == 404


def test_settings_are_grouped_in_tabs_of_one_form(web):
    import re
    t = web.client.get("/einstellungen").text
    form = t[t.index('<form method="post"'):t.index("</form>")]
    for key in ("allgemein", "klima", "geraete", "strom"):  # every tab that has fields lives in the one form, so saving keeps all values
        assert f'id="tab-{key}" data-tab="{key}"' in form, key
    assert 'id="tab-sicherung"' in t and 'id="tab-sicherung"' not in form
    assert form.count('<button class="btn">Speichern</button>') == 4
    assert 'href="#tab-klima" data-tab-link="klima"' in t and 'class="tabs"' in t
    sub = re.search(r'<nav class="subnav".*?</nav>', t, re.S).group(0)
    for anchor in ("sprache", "plaetze", "vpd-baender-kpa", "geraete"):  # section links still point at existing headings
        assert f'href="#{anchor}"' in sub and f'<h2 id="{anchor}">' in t, anchor


def test_sidebar_can_be_collapsed(web):
    t = web.client.get("/").text
    assert "data-nav-toggle" in t and 'aria-expanded="true"' in t and 'localStorage.getItem("growmi-nav")' in t
    assert 'class="appbar-tools"' in t and 'data-page="home"' in t


def test_cockpit_columns_keep_the_phone_order(web):
    t = web.client.get("/cockpit").text
    assert t.count('class="cockpit-col"') == 2 and 'class="cockpit-cols"' in t
    order = [t.index(f'id="{s}"') for s in ("alarme", "heute", "wartung", "mehr")]
    assert order == sorted(order)


def test_pages_build_their_section_links(web):
    t = web.client.get("/stammdaten").text
    assert 'side.className = "subnav"; jump.className = "jump";' in t and 'dataset.page === "home"' in t


def test_photo_links_open_in_a_lightbox(web):
    t = web.client.get("/").text
    assert '<dialog class="lightbox" id="lightbox"' in t and "box.showModal()" in t
    assert 'aria-label="Vorheriges Foto"' in t and "(?!t_)" in t  # full-size links only, not the thumbnails


def test_plant_page_is_not_laid_out_like_the_tent_page(web):
    from tests.test_routes_home import seed_plant
    pid = seed_plant(web, 1)
    assert 'data-page="start"' in web.client.get(f"/pflanze/{pid}").text  # its tab is still Zelt ...
    assert 'data-page="home"' in web.client.get("/").text  # ... but only the tent page gets the tent layout


def test_harvested_plant_asks_for_its_dry_weight(web):
    from datetime import date, timedelta
    from app import tasks
    from tests.test_routes_home import seed_plant
    pid = seed_plant(web, 1, "Alpha")
    c = web.conn()
    plants.finish_plant(c, pid, (date.today() - timedelta(days=11)).isoformat() + "T10:00")
    tasks.generate_tasks(c, date.today())
    assert [t["key"] for t in tasks.due_tasks(c, date.today())] == ["ernte_daten"]
    c.close()
    assert "Trockengewicht, Bewertung und Trocknungstage eintragen" in web.client.get("/cockpit").text
    assert "Ernte-Daten fehlen" in web.client.get("/auswertung").text
    c = web.conn()
    plants.update_plant(c, pid, trocken_g=40.0)
    assert tasks.due_tasks(c, date.today()) == []  # done as soon as the weight is in
    c.close()
    assert "Ernte-Daten fehlen" not in web.client.get("/auswertung").text


def test_last_night_climate_tile_and_alerts(web):
    from datetime import datetime
    from app import cockpit
    c = web.conn()
    c.execute("INSERT INTO box_phase_change(ts, phase) VALUES ('2026-11-01T08:00', 'Blüte')")
    for h in range(24):
        dark = h < 4
        c.execute("INSERT INTO climate_hour(day, hour, vpd, temp, rh, light, phase) VALUES ('2026-12-03', ?, 1, ?, ?, ?, 'Blüte')",
                  (h, 17.0 if dark else 23.0, 75.0 if dark else 58.0, 0 if dark else 1))
    c.commit()
    night = cockpit.last_night(c, datetime(2026, 12, 3, 23, 0))
    assert (night["hours"], night["humid_h"], night["cold_h"], night["rh_limit"]) == (4, 4, 4, 70)
    assert round(night["day_rh"]) == 58
    alerts = cockpit.night_alerts(night)
    assert len(alerts) == 2 and "4 h über 70 %" in alerts[0] and "unter 18 °C" in alerts[1]
    assert cockpit.night_alerts(None) == []
    c.close()
