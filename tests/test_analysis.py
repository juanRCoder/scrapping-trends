from src.services import analysis
from tests.conftest import make_offers


def test_discovers_technologies_without_fixed_list():
    techs = set(analysis.discover_technologies(make_offers()).values())
    assert {"Python", "Docker", "PostgreSQL", "Spring Boot"} <= techs
    # Palabras normales en español o de la empresa no son tecnologías
    assert not techs & {"Buscamos", "Requisitos", "Acme", "Spring", "Boot"}


def test_ignored_terms_are_excluded():
    techs = set(analysis.discover_technologies(make_offers(), {"san isidro", "docker"}).values())
    assert "Docker" not in techs and "San Isidro" not in techs
    assert "Python" in techs


def test_analysis_has_three_columns_per_offer():
    result = analysis.analyze(make_offers())
    assert list(result.offers.columns) == ["titulo", "tecnologias", "frases"]
    first = result.offers.iloc[0]
    assert "Python" in first.tecnologias
    assert "ingeniería de sistemas" in first.frases
    assert result.technologies.iloc[0].ofertas == 4


def test_empty_store():
    result = analysis.analyze(make_offers().iloc[0:0])
    assert result.total_offers == 0 and result.offers.empty
