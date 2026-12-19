"""Airflow DAGs only call the CLI (CLAUDE.md: no logic in DAG files). Parsed with ast, so the
test needs no Airflow install."""

import ast
from pathlib import Path

import pytest

from floodlens.__main__ import main

DAGS = sorted(Path("airflow/dags").glob("*.py"))


def _commands(tree: ast.AST) -> list[str]:
    return [
        kw.value.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        for kw in node.keywords
        if kw.arg == "bash_command" and isinstance(kw.value, ast.Constant)
    ]


def test_four_dags() -> None:
    assert [p.stem for p in DAGS] == ["backfill_method", "hourly", "static_layers", "validate"]


@pytest.mark.parametrize("path", DAGS, ids=lambda p: p.stem)
def test_dag_commands_are_cli_tasks(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf8"))
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.Lambda)]
    commands = _commands(tree)
    assert commands
    for cmd in commands:
        assert cmd.startswith("python -m floodlens ")
        with pytest.raises(SystemExit) as exit_:
            main([cmd.split()[3], "--help"])
        assert exit_.value.code == 0, cmd
