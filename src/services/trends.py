"""Casos de uso: buscar (y acumular) y exportar el análisis."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.services import analysis, scraper, store


@dataclass
class SearchResult:
    search_term: str
    found: int
    new: int


def search(
    search_terms: list[str],
    location: str,
    country: str | None = None,
    results_per_search: int = 50,
    hours_old: int | None = 720,
) -> list[SearchResult]:
    """Busca cada término y suma las ofertas nuevas al almacén acumulado."""
    scraper.resolve_country(location, country)  # falla pronto si el país no es válido
    results = []
    for term in search_terms:
        offers = scraper.scrape(term, location, country, results_per_search, hours_old)
        new = store.save_offers(offers, term, location)
        results.append(SearchResult(term, len(offers), new))
    return results


def run_analysis(location: str | None = None) -> analysis.Analysis:
    """Analiza todas las ofertas acumuladas, sin los términos marcados como ruido."""
    return analysis.analyze(store.load_offers(location), store.load_ignored())


def export(location: str | None = None, output_dir: Path = Path("data")) -> list[Path]:
    """Analiza todo lo acumulado y escribe ofertas.csv y tendencias.csv."""
    result = run_analysis(location)
    output_dir.mkdir(parents=True, exist_ok=True)

    offers_path = output_dir / "ofertas.csv"
    result.offers.to_csv(offers_path, index=False, encoding="utf-8-sig")  # tildes bien en Excel

    trends = pd.concat(
        [result.technologies.assign(tipo="tecnologia"), result.phrases.assign(tipo="frase")],
        ignore_index=True,
    )[["tipo", "termino", "ofertas", "porcentaje"]]
    trends_path = output_dir / "tendencias.csv"
    trends.to_csv(trends_path, index=False, encoding="utf-8-sig")
    return [offers_path, trends_path]
