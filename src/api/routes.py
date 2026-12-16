from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/trends")
def list_trends() -> list[dict[str, str]]:
    # TODO: replace with real scraped data
    return []
