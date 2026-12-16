"""Descarga de ofertas con jobspy. Todo lo que se busca llega como parámetro."""

import unicodedata

import pandas as pd
from jobspy import scrape_jobs
from jobspy.model import Country

# Indeed trae la descripción completa sin peticiones extra y no bloquea (LinkedIn sí: 429)
SITES = ["indeed"]
COLUMNS = ["id", "site", "title", "company", "description", "job_url", "date_posted"]


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(ch for ch in text.upper() if ch.isalpha())


def resolve_country(location: str, country: str | None = None) -> str:
    """País de Indeed a partir de `country` o, si no se da, de las partes de `location`
    ("Lima, Perú" -> "peru")."""
    candidates = [country] if country else reversed(location.split(","))
    supported = {_normalize(c.name): c.name for c in Country}
    for candidate in candidates:
        key = _normalize(candidate or "")
        if key in supported:
            return supported[key].lower()
    raise ValueError(
        f"No se pudo deducir el país de Indeed de '{country or location}'. "
        f"Indica 'country' con uno de: {', '.join(sorted(n.lower() for n in supported.values()))}"
    )


def scrape(
    search_term: str,
    location: str,
    country: str | None = None,
    results_wanted: int = 50,
    hours_old: int | None = 720,
) -> pd.DataFrame:
    df = scrape_jobs(
        site_name=SITES,
        search_term=search_term,
        location=location,
        country_indeed=resolve_country(location, country),
        results_wanted=results_wanted,
        hours_old=hours_old,
        verbose=0,
    )
    if df.empty:
        return pd.DataFrame(columns=COLUMNS)
    df = df.reindex(columns=COLUMNS)
    df["date_posted"] = df["date_posted"].astype("string")
    return df.drop_duplicates(subset="id")
