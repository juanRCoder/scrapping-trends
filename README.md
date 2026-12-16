# Scrapping Trends

API (FastAPI) para analizar qué pide el mercado laboral: busca ofertas en Indeed, las **acumula**
en `data/trends.db` y descubre qué tecnologías y frases se repiten, sin listas fijas en el código.
Cuantas más búsquedas se hacen, más ofertas hay y mejor es la detección.

```bash
uv sync
uv run pytest
```

## Consola

```bash
# Buscar y sumar a lo acumulado (el país de Indeed se deduce de la ubicación)
uv run python -m src.cli search --terms "backend developer" "data engineer" --location "Lima, Perú"

# Regenerar los CSV con todo lo acumulado (opcional: solo una ubicación)
uv run python -m src.cli export --location "Lima, Perú"

# Marcar ruido (barrios, palabras sueltas...): se recuerda para siempre
uv run python -m src.cli ignore "Miraflores" "United States"
uv run python -m src.cli ignore --list
uv run python -m src.cli ignore --remove "Miraflores"
```

Genera en `data/`:
- `ofertas.csv`: `titulo, tecnologias, frases` (una fila por oferta).
- `tendencias.csv`: `tipo, termino, ofertas, porcentaje` (lo que más se repite en todo lo acumulado).

## API

`uv run uvicorn src.main:app --reload` → http://127.0.0.1:8000/docs

| Método | Ruta | Qué hace |
|---|---|---|
| POST | `/api/searches` | `{search_terms, location, country?, results_per_search?, hours_old?}`: busca y acumula |
| GET | `/api/trends?location=&limit=` | Tecnologías y frases más repetidas |
| GET | `/api/offers?location=` | Una fila por oferta: titulo, tecnologias, frases |
| GET/POST/DELETE | `/api/ignored` | Ver, añadir o quitar términos marcados como ruido |

## Cómo se detectan las tecnologías

Sin lista fija: una palabra se considera tecnología si aparece en al menos 3 ofertas, casi nunca
en minúscula, y tiene forma técnica (`Node.js`, `C#`, `PostgreSQL`) o aparece en enumeraciones
(`Python, Java o Go`). Los pares que van siempre juntos se unen (`Spring Boot`, `SQL Server`).
Se descartan las palabras de la ubicación buscada, los nombres de empresa y lo marcado como ruido.
