from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from src.services import store, trends

router = APIRouter()


class SearchRequest(BaseModel):
    search_terms: list[str] = Field(min_length=1, examples=[["backend developer", "data engineer"]])
    location: str = Field(min_length=1, examples=["Lima, Peru"])
    country: str | None = Field(None, description="País de Indeed si no se deduce de la ubicación")
    results_per_search: int = Field(50, ge=1, le=200)
    hours_old: int | None = Field(720, ge=1)


class SearchResponse(BaseModel):
    results: list[dict]
    total_offers: int


class Term(BaseModel):
    termino: str
    ofertas: int
    porcentaje: float


class TrendsResponse(BaseModel):
    total_offers: int
    technologies: list[Term]
    phrases: list[Term]


class Offer(BaseModel):
    titulo: str
    tecnologias: str
    frases: str


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/searches")
def create_search(body: SearchRequest) -> SearchResponse:
    """Busca los términos y suma las ofertas nuevas a lo acumulado (puede tardar minutos)."""
    try:
        results = trends.search(
            body.search_terms, body.location, body.country, body.results_per_search, body.hours_old
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return SearchResponse(
        results=[r.__dict__ for r in results], total_offers=len(store.load_offers())
    )


@router.get("/trends")
def get_trends(
    location: str | None = Query(None, description="Solo ofertas de esta ubicación buscada"),
    limit: int = Query(50, ge=1, le=500),
) -> TrendsResponse:
    """Tecnologías y frases que más se repiten en todo lo acumulado."""
    result = trends.run_analysis(location)
    return TrendsResponse(
        total_offers=result.total_offers,
        technologies=result.technologies.head(limit).to_dict("records"),
        phrases=result.phrases.head(limit).to_dict("records"),
    )


@router.get("/offers")
def get_offers(location: str | None = Query(None)) -> list[Offer]:
    """Una fila por oferta: título, tecnologías y frases que coinciden con otras ofertas."""
    return trends.run_analysis(location).offers.fillna("").to_dict("records")


class IgnoreRequest(BaseModel):
    terms: list[str] = Field(min_length=1, examples=[["Miraflores", "United States"]])


@router.get("/ignored")
def list_ignored() -> list[str]:
    """Términos marcados como ruido."""
    return sorted(store.load_ignored())


@router.post("/ignored", status_code=204)
def add_ignored(body: IgnoreRequest) -> None:
    store.add_ignored(body.terms)


@router.delete("/ignored", status_code=204)
def remove_ignored(body: IgnoreRequest) -> None:
    store.remove_ignored(body.terms)
