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
