import pandas as pd
import pytest

from src.services import store

DESCRIPTIONS = [
    "Buscamos desarrollador. Requisitos: experiencia con Python, Docker y PostgreSQL. "
    "Conocimiento de Java, Spring Boot y AWS. Trabajo en San Isidro. Ingeniería de sistemas o carreras afines.",
    "Experiencia en Python o Java. Manejo de Docker, Kubernetes y PostgreSQL. "
    "Deseable Spring Boot o Quarkus. Ingeniería de sistemas o carreras afines.",
    "Se requiere Python, Node.js y PostgreSQL. Uso de Docker. Spring Boot es un plus. "
    "Oficina en San Isidro. Ingeniería de sistemas o carreras afines.",
    "Stack: Python, React, Docker y PostgreSQL. Spring Boot. "
    "Ingeniería de sistemas o carreras afines. Trabajo en San Isidro.",
]


def make_offers(prefix: str = "job") -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id": [f"{prefix}-{i}" for i in range(len(DESCRIPTIONS))],
            "site": "indeed",
            "title": [f"Backend Developer {i}" for i in range(len(DESCRIPTIONS))],
            "company": "Acme",
            "description": DESCRIPTIONS,
            "job_url": "https://example.com",
            "date_posted": "2026-12-01",
        }
    )


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "test.db")
