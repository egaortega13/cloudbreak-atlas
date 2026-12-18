import argparse

SOURCES = ("petabencana", "bpbd", "bmkg", "rain", "gfm")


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
    if args.task == "build-static":
        from floodlens.process.static_layers import build_static
        from floodlens.settings import load_settings

        build_static(load_settings())
        return 0
    if args.task == "ingest":
        import importlib

        from floodlens.lake import connect
        from floodlens.settings import load_settings

        settings = load_settings()
        module = importlib.import_module(f"floodlens.ingest.{args.source}")
        rows = module.ingest(settings, connect(settings))
        print(f"ingest {args.source}: {rows} rows")
        return 0
    print(f"{args.task}: not implemented")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
