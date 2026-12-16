"""Uso:
    uv run python -m src.cli search --terms "backend developer" "data engineer" --location "Lima, Peru"
    uv run python -m src.cli export [--location "Lima, Peru"]
    uv run python -m src.cli ignore "Miraflores" "United States"   # marcar ruido
    uv run python -m src.cli ignore --list | --remove "Miraflores"
"""

import argparse

from src.services import store, trends


def main() -> None:
    parser = argparse.ArgumentParser(description="Tendencias del mercado laboral")
    sub = parser.add_subparsers(dest="command", required=True)

    s = sub.add_parser("search", help="Buscar ofertas y sumarlas a lo acumulado")
    s.add_argument("--terms", nargs="+", required=True, help="Términos de búsqueda")
    s.add_argument("--location", required=True, help='Ubicación, p. ej. "Lima, Peru"')
    s.add_argument("--country", help="País de Indeed si no se deduce de la ubicación")
    s.add_argument("--results", type=int, default=50, help="Ofertas por término (por defecto 50)")
    s.add_argument("--hours-old", type=int, default=720, help="Antigüedad máxima en horas")
    s.add_argument("--no-export", action="store_true", help="No regenerar los CSV al terminar")

    e = sub.add_parser("export", help="Generar ofertas.csv y tendencias.csv con todo lo acumulado")
    e.add_argument("--location", help="Solo ofertas de esta ubicación buscada")

    i = sub.add_parser("ignore", help="Marcar términos como ruido (se recuerda siempre)")
    i.add_argument("terms", nargs="*", help="Términos a ignorar")
    i.add_argument("--remove", nargs="+", help="Dejar de ignorar estos términos")
    i.add_argument("--list", action="store_true", help="Ver los términos ignorados")

    args = parser.parse_args()
    if args.command == "ignore":
        if args.terms:
            store.add_ignored(args.terms)
        if args.remove:
            store.remove_ignored(args.remove)
        if args.list or not (args.terms or args.remove):
            print("\n".join(sorted(store.load_ignored())) or "(ninguno)")
            return
    if args.command == "search":
        for r in trends.search(args.terms, args.location, args.country, args.results, args.hours_old):
            print(f"{r.search_term}: {r.found} encontradas, {r.new} nuevas")
        if args.no_export:
            return
    for path in trends.export(getattr(args, "location", None) if args.command == "export" else None):
        print(f"CSV guardado en {path}")


if __name__ == "__main__":
    main()
