import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import create_app, database_url, plural, score  # noqa: E402

RATING = {"nickname": "Ana", "riff": 10, "performance": 8, "production": 7, "replay": 9}
SONG = {"title": "Proba", "artist": "Bend", "album": "", "year": "1999", "genre": "Punk"}


@pytest.fixture
def app(tmp_path):
    return create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 't.db').as_posix()}",
                       "ADMIN_TOKEN": "tajna"})


@pytest.fixture
def client(app):
    return app.test_client()


def song(client, song_id):
    return next(s for s in client.get("/api/songs").json if s["id"] == song_id)


def add(client, **changes):
    response = client.post("/nova", data={**SONG, **changes})
    assert response.status_code == 302
    return int(response.location.rsplit("/", 1)[1])


def test_pages_open(client):
    for path in ("/", "/pjesma/1", "/nova", "/o-autoru", "/health", "/api/stats"):
        assert client.get(path).status_code == 200
    assert client.get("/pjesma/999").status_code == 404


def test_add_and_rate(client):
    song_id = add(client)
    assert song(client, song_id)["total"] is None
    assert "Još nitko" in client.get(f"/pjesma/{song_id}").text
    assert client.post(f"/pjesma/{song_id}", data=RATING).status_code == 302
    assert song(client, song_id)["total"] == 8.5


def test_second_rating_replaces_first(client):
    song_id = add(client)
    client.post(f"/pjesma/{song_id}", data=RATING)
    client.post(f"/pjesma/{song_id}", data={**RATING, "riff": 2})
    assert (song(client, song_id)["count"], song(client, song_id)["scores"]["riff"]) == (1, 2)


def test_other_browser_adds_rating(app, client):
    song_id = add(client)
    client.post(f"/pjesma/{song_id}", data=RATING)
    app.test_client().post(f"/pjesma/{song_id}", data={**RATING, "riff": 2})
    assert (song(client, song_id)["count"], song(client, song_id)["scores"]["riff"]) == (2, 6)


@pytest.mark.parametrize("change", [{"riff": 0}, {"riff": 11}, {"riff": "x"}, {"riff": "²"},
                                    {"nickname": "  "}, {"nickname": "a" * 31},
                                    {"comment": "a" * 501}])
def test_bad_rating_is_refused(client, change):
    before = song(client, 1)["count"]
    assert client.post("/pjesma/1", data={**RATING, **change}).status_code == 422
    assert song(client, 1)["count"] == before


@pytest.mark.parametrize("change", [{"title": ""}, {"year": "99999"}, {"year": "-5"},
                                    {"genre": "Nepoznat"}, {"artist": "a" * 121}])
def test_bad_song_is_refused(client, change):
    assert client.post("/nova", data={**SONG, **change}).status_code == 422


def test_duplicate_leads_to_existing_song(client):
    assert add(client, title="mama šč!", artist="LET 3") == 11
    assert client.get("/api/stats").json["songs"] == 12


def test_daily_limit(client):
    for i in range(10):
        add(client, title=f"Pjesma {i}")
    assert client.post("/nova", data=SONG).status_code == 422


def test_search_ignores_diacritics_and_case(client):
    page = client.get("/?q=MAMA+sc").text.split('id="katalog"')[1]
    assert "Mama ŠČ!" in page and "Billie Jean" not in page
    page = client.get("/?zanr=Jazz").text.split('id="katalog"')[1]
    assert "Take Five" in page and "Billie Jean" not in page


def test_html_is_escaped(client):
    song_id = add(client, title="<script>x</script>")
    client.post(f"/pjesma/{song_id}", data={**RATING, "comment": "<img src=x>"})
    for path in ("/", f"/pjesma/{song_id}"):
        assert "<script>x" not in client.get(path).text
        assert "<img src=x>" not in client.get(path).text


def test_delete_needs_token(client):
    assert client.delete("/api/songs/1").status_code == 403
    assert client.delete("/api/songs/1", headers={"X-Admin-Token": "tajna"}).status_code == 204
    assert client.get("/pjesma/1").status_code == 404


def test_data_survives_restart(tmp_path):
    config = {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 't.db').as_posix()}"}
    song_id = add(create_app(config).test_client())
    assert song(create_app(config).test_client(), song_id)["title"] == "Proba"


def test_empty_catalog(tmp_path):
    client = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'e.db').as_posix()}",
                         "SEED_DEMO": False}).test_client()
    assert "Katalog je još prazan" in client.get("/").text


def test_helpers(monkeypatch):
    assert [plural(n, "ocjena", "ocjene", "ocjena") for n in (1, 3, 11, 12, 21, 22)] == [
        "1 ocjena", "3 ocjene", "11 ocjena", "12 ocjena", "21 ocjena", "22 ocjene"]
    assert (score(8.25), score(None)) == ("8,3", "–")
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@h/db")
    assert database_url() == "postgresql+psycopg://u:p@h/db"


def test_author_page(client):
    page = client.get("/o-autoru").text
    assert "Lean Landau" in page
    assert page.count("data-step=") == 64
