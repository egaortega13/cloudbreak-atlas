import pytest

from floodlens.__main__ import main


def test_help_lists_tasks(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    out = capsys.readouterr().out
    for task in ("build-static", "ingest", "transform", "publish", "hourly"):
        assert task in out


def test_cli_build_vulnerability_registered(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "build-vulnerability" in capsys.readouterr().out


M2_TASKS = (
    "build-sar-masks",
    "fetch-sen1floods11",
    "train-unet",
    "validate-stage1",
    "sar-event",
    "build-truth",
    "validate-stage2",
    "backfill",
    "validate",
)


def test_cli_m2_tasks_registered(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    out = capsys.readouterr().out
    assert all(task in out for task in M2_TASKS)


def test_hourly_runs_method_v1(monkeypatch: pytest.MonkeyPatch) -> None:
    """The live pipeline uses the method M2 chose (v1 carries sar_mask and the built-up gate)."""
    import floodlens.pipeline

    seen: list[str] = []
    monkeypatch.setattr(
        floodlens.pipeline, "run_hourly", lambda s: seen.append(s.method_version) or 0
    )
    assert main(["hourly"]) == 0
    assert seen == ["v1"]
