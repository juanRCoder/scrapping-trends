import pytest
from fastapi.testclient import TestClient

from src.main import app
from src.services import scraper
from tests.conftest import make_offers

client = TestClient(app)


@pytest.fixture
def fake_scrape(monkeypatch):
    calls = []

    def scrape(term, location, country=None, results_wanted=50, hours_old=720):
        calls.append(term)
        return make_offers()  # mismas ofertas en cada búsqueda -> no se duplican

    monkeypatch.setattr(scraper, "scrape", scrape)
    return calls


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_searches_accumulate_without_duplicates(fake_scrape):
    body = {"search_terms": ["backend", "python"], "location": "Lima, Perú"}
    r = client.post("/api/searches", json=body)
    assert r.status_code == 200
    data = r.json()
    assert [x["new"] for x in data["results"]] == [4, 0]
    assert data["total_offers"] == 4
    assert fake_scrape == ["backend", "python"]


def test_trends_and_offers(fake_scrape):
    client.post("/api/searches", json={"search_terms": ["backend"], "location": "Lima, Peru"})
    trends = client.get("/api/trends").json()
    assert trends["total_offers"] == 4
    assert "Python" in [t["termino"] for t in trends["technologies"]]
    offers = client.get("/api/offers").json()
    assert set(offers[0]) == {"titulo", "tecnologias", "frases"}


def test_ignored_terms(fake_scrape):
    client.post("/api/searches", json={"search_terms": ["backend"], "location": "Lima, Peru"})
    assert client.post("/api/ignored", json={"terms": ["Docker"]}).status_code == 204
    assert client.get("/api/ignored").json() == ["docker"]
    techs = [t["termino"] for t in client.get("/api/trends").json()["technologies"]]
    assert "Docker" not in techs


def test_unknown_country_is_rejected(fake_scrape):
    r = client.post("/api/searches", json={"search_terms": ["x"], "location": "Atlantis"})
    assert r.status_code == 422
    assert fake_scrape == []


def test_country_from_location():
    assert scraper.resolve_country("Lima, Perú") == "peru"
    assert scraper.resolve_country("Bogotá", country="Colombia") == "colombia"
