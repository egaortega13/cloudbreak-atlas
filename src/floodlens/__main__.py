import argparse
import importlib
import logging

SOURCES = ("petabencana", "bpbd", "bmkg", "rain", "gfm")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="floodlens", description="Jabodetabek flood pipeline")
    sub = parser.add_subparsers(dest="task", required=True)
    sub.add_parser("build-static", help="build kelurahan layer and tiles")
    sub.add_parser("build-vulnerability", help="build raw vulnerability indicators per kelurahan")
    sub.add_parser("build-sar-masks", help="build the HAND / water / built / cropland mask stack")
    sub.add_parser("fetch-sen1floods11", help="download the Sen1Floods11 hand-labelled chips")
    sub.add_parser("train-unet", help="train the Sen1Floods11 U-Net (needs the ml group, a GPU)")
    sub.add_parser("validate-stage1", help="score Otsu and U-Net on Sen1Floods11 test")
    sar_event = sub.add_parser("sar-event", help="run the SAR methods on one validation event")
    sar_event.add_argument("event_id")
    truth = sub.add_parser("build-truth", help="build one event's flood truth table")
    truth.add_argument("event_id")
    backfill = sub.add_parser("backfill", help="replay one validation event hour by hour (v1)")
    backfill.add_argument("event_id")
    backfill.add_argument("--step-hours", type=int, default=1)
    backfill.add_argument("--replay-only", action="store_true", help="skip the archive ingest")
    sub.add_parser(
        "validate-stage2", help="score all SAR methods per kelurahan; choose the v1 mask"
    )
    sub.add_parser("validate", help="status metrics per event; write the validation JSON")
    sub.add_parser("kelurahan-hand", help="median HAND per kelurahan (static, for the map)")
    sub.add_parser("publish-events", help="static event timelines for the History tab")
    ingest = sub.add_parser("ingest", help="fetch one source into bronze")
    ingest.add_argument("source", choices=SOURCES)
    sub.add_parser("transform", help="run dbt marts")
    sub.add_parser("publish", help="write public JSON/GeoJSON")
    sub.add_parser("hourly", help="ingest all, transform, publish")
    build_seed = sub.add_parser("build-seed", help="pack one event's bronze + static as a seed")
    build_seed.add_argument("event_id")
    seed = sub.add_parser("seed", help="download and verify the public replay seed of one event")
    seed.add_argument("event_id")
    check = sub.add_parser("check-event", help="compare a replayed event with published metrics")
    check.add_argument("event_id")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    # httpx logs full URLs at INFO; in public CI logs they would show account ids and share links.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    from floodlens.settings import load_settings

    settings = load_settings(method_version="v1")
    if args.task == "build-seed":
        from floodlens.seed import build_seed as run_build_seed

        path, sha = run_build_seed(args.event_id)
        print(path.as_posix(), sha, path.stat().st_size)
    elif args.task == "seed":
        from floodlens.seed import fetch_seed

        print(fetch_seed(args.event_id).as_posix())
    elif args.task == "check-event":
        import pandas as pd

        from floodlens.validate import status as st

        rows = pd.read_csv(st.METRICS_OUT, dtype={"event": str})
        pub = rows[rows.event == args.event_id].to_dict("records")[0]  # native int/float
        got = st.status_metrics(args.event_id, settings)

        def cell(v: object) -> str:
            return f"{v:.4f}" if isinstance(v, float) else str(v)

        print(f"{'metric':<20}{'published':>12}{'reproduced':>12}")
        for k in pub:
            if k != "event":
                print(f"{k:<20}{cell(pub[k]):>12}{cell(got.get(k)):>12}")
        diffs = st.compare_metrics(pub, got)
        if diffs:
            print(f"differs: {len(diffs)} metrics ({', '.join(d[0] for d in diffs)})")
            return 1
        print(f"reproduced: matches {st.METRICS_OUT.as_posix()}")
    elif args.task == "build-static":
        from floodlens.process.static_layers import build_static

        build_static(settings)
    elif args.task == "build-vulnerability":
        from floodlens.process.vuln_inputs import build_vulnerability_inputs

        print(build_vulnerability_inputs(settings))
    elif args.task == "build-sar-masks":
        from floodlens.process.sar_masks import build_sar_masks

        print(build_sar_masks(settings))
    elif args.task == "fetch-sen1floods11":
        from floodlens.ml.sen1floods11 import fetch

        print(f"fetch-sen1floods11: {fetch()} files")
    elif args.task == "train-unet":
        from floodlens.ml.unet import train

        result = train()
        print(f"train-unet: best epoch {result['epoch']}, valid CSI {result['valid_csi']:.3f}")
    elif args.task == "validate-stage1":
        from floodlens.validate.stage1 import OUT, stage1

        table = stage1()
        OUT.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(OUT, index=False, float_format="%.4f")
        print(table.to_string(index=False))
    elif args.task == "sar-event":
        from floodlens.process.sar_event import run_sar_event

        print(f"sar-event {args.event_id}: {run_sar_event(args.event_id, settings)} rows")
    elif args.task == "build-truth":
        from floodlens.lake import connect, read_static_gdf
        from floodlens.validate.truth import build_truth

        kelurahan = read_static_gdf(connect(settings), settings, "kelurahan")
        print(build_truth(args.event_id, kelurahan))
    elif args.task == "backfill":
        from floodlens.backfill import backfill as run_backfill

        print(run_backfill(args.event_id, args.step_hours, args.replay_only))
    elif args.task == "validate-stage2":
        import pandas as pd

        from floodlens.validate import stage2 as s2
        from floodlens.validate.stage1 import OUT as STAGE1

        table, agree = s2.stage2(settings), s2.agreement()
        s2.STAGE2_OUT.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(s2.STAGE2_OUT, index=False, float_format="%.4f")
        agree.to_csv(s2.AGREEMENT_OUT, index=False, float_format="%.4f")
        print(table.to_string(index=False))
        for row in table[(table.event != "all") & (table.n_scored < 10)].itertuples():
            print(f"note: {row.event} {row.method} scored only {row.n_scored} kelurahan")
        print(f"chosen sar_mask: {s2.choose_mask(table, pd.read_csv(STAGE1))}")
    elif args.task == "kelurahan-hand":
        from floodlens.process.sar_masks import kelurahan_hand

        print(f"{len(kelurahan_hand(settings))} kelurahan")
    elif args.task == "publish-events":
        from floodlens.publish.events import publish_events

        for path in publish_events():
            print(f"{path} {path.stat().st_size / 1e6:.2f} MB")
    elif args.task == "validate":
        import json

        import pandas as pd

        from floodlens.events import load_events
        from floodlens.validate import stage2 as s2
        from floodlens.validate import status as st
        from floodlens.validate.stage1 import OUT as STAGE1

        status = [st.status_metrics(e, settings) for e in load_events()]
        pd.DataFrame(status).to_csv(st.METRICS_OUT, index=False, float_format="%.4f")
        out = st.validation_json(
            pd.read_csv(STAGE1), pd.read_csv(s2.STAGE2_OUT), pd.read_csv(s2.AGREEMENT_OUT),
            status, str(settings.method["sar_mask"]), settings.method_version,
        )  # fmt: skip
        st.JSON_OUT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf8")
        print(pd.DataFrame(status).to_string(index=False))
    elif args.task == "ingest":
        from floodlens.lake import connect

        module = importlib.import_module(f"floodlens.ingest.{args.source}")
        print(f"ingest {args.source}: {module.ingest(settings, connect(settings))} rows")
    elif args.task == "transform":
        from floodlens.process.transform import run_dbt

        run_dbt(settings)
    elif args.task == "publish":
        from floodlens.publish.now import write_public

        for path in write_public(settings):
            print(path)
    else:
        from floodlens.pipeline import run_hourly

        return run_hourly(settings)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
