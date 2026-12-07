import pytest

from app import strains
from tests.test_routes_home import seed_plant
from tests.test_routes_plants import NEW
from tests.test_typ_notes import rows


@pytest.mark.parametrize("sorte, expected", [("Northern Lights", "als photoperiodisch behandelt"),
                                             ("Northern Lights AUTO", "als Autoflower behandelt")])
def test_missing_typ_shows_current_assumption(web, sorte, expected):
    pid = seed_plant(web, 1, sorte)
    page = web.client.get(f"/pflanze/{pid}").text
    assert "Typ fehlt." in page and expected in page
    assert f'action="/pflanze/{pid}/typ"' in page
    assert 'name="typ" value="auto"' in page and 'name="typ" value="photo"' in page


@pytest.mark.parametrize("typ", ["auto", "photo"])
def test_set_typ_hides_hint_and_saves_strain(web, typ):
    pid = seed_plant(web, 1)
    r = web.client.post(f"/pflanze/{pid}/typ", data={"typ": typ})
    assert r.status_code == 303 and r.headers["location"].endswith(f"/pflanze/{pid}")
    assert rows(web, "plant")[0]["typ"] == rows(web, "strain")[0]["typ"] == typ
    assert "Typ fehlt." not in web.client.get(f"/pflanze/{pid}").text


@pytest.mark.parametrize("typ", ["", "kaputt"])
def test_set_typ_rejects_bad_values(web, typ):
    pid = seed_plant(web, 1)
    r = web.client.post(f"/pflanze/{pid}/typ", data={"typ": typ})
    assert r.status_code == 400
    assert "Typ: bitte Autoflower oder Photoperiodisch wählen" in r.text
    assert rows(web, "plant")[0]["typ"] is None and not rows(web, "strain")


@pytest.mark.parametrize("hersteller, typ, expected", [("barney's", "", "photo"),
                                                       ("barney's", "auto", "auto"),
                                                       ("Other", "", None)])
def test_new_plant_inherits_typ_from_matching_strain(web, hersteller, typ, expected):
    c = web.conn()
    strains.add_strain(c, NEW["sorte"], NEW["hersteller"], typ="photo")
    c.close()
    r = web.client.post("/pflanze/neu", data={**NEW, "sorte": NEW["sorte"].upper(), "hersteller": hersteller, "typ": typ})
    assert r.status_code == 303
    assert rows(web, "plant")[0]["typ"] == expected
