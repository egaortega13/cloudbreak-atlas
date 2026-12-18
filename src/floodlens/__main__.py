import argparse

SOURCES = ("petabencana", "bpbd", "bmkg", "gsmap", "gfm")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="floodlens", description="Jabodetabek flood pipeline")
    sub = parser.add_subparsers(dest="task", required=True)
    sub.add_parser("build-static", help="build kelurahan layer and tiles")
    ingest = sub.add_parser("ingest", help="fetch one source into bronze")
    ingest.add_argument("source", choices=SOURCES)
    sub.add_parser("transform", help="run dbt marts")
    sub.add_parser("publish", help="write public JSON/GeoJSON")
    sub.add_parser("hourly", help="ingest all, transform, publish")
    args = parser.parse_args(argv)
    print(f"{args.task}: not implemented")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
