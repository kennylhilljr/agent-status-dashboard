"""--metrics-dir must find the file that MetricsStore writes."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from metrics_store import MetricsStore

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
VIEWS = ["dashboard", "agent_detail", "leaderboard", "achievements"]
AGENT = "md-agent"  # short, so tables do not truncate it
PROJECT = "metrics-dir-project"


def _load_find_metrics_file(view: str):
    """Load a script by path, since some share module names with root files."""
    spec = importlib.util.spec_from_file_location(
        f"metrics_dir_{view}", SCRIPTS_DIR / f"{view}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.find_metrics_file


def _write_store(metrics_dir: Path) -> None:
    store = MetricsStore(PROJECT, metrics_dir=metrics_dir)
    state = store.load()
    state["agents"][AGENT] = {
        "agent_name": AGENT,
        "total_invocations": 1,
        "successful_invocations": 1,
        "failed_invocations": 0,
        "success_rate": 1.0,
        "total_tokens": 10,
        "total_cost_usd": 0.001,
        "total_duration_seconds": 1.0,
        "avg_duration_seconds": 1.0,
        "avg_tokens_per_call": 10.0,
        "cost_per_success_usd": 0.001,
        "xp": 10,
        "level": 1,
        "current_streak": 1,
        "best_streak": 1,
        "achievements": ["first_blood"],
        "strengths": [],
        "weaknesses": [],
        "recent_events": [],
        "last_error": "",
        "last_active": state["updated_at"],
    }
    store.save(state)


@pytest.mark.parametrize("view", VIEWS)
class TestFindMetricsFile:
    """The four find_metrics_file functions with an explicit directory."""

    def test_finds_store_file(self, view, tmp_path):
        _write_store(tmp_path)

        result = _load_find_metrics_file(view)(tmp_path)

        assert result == tmp_path / ".agent_metrics.json"
        assert result.exists()

    def test_falls_back_to_metrics_json(self, view, tmp_path):
        (tmp_path / "metrics.json").write_text("{}")

        result = _load_find_metrics_file(view)(tmp_path)

        assert result == tmp_path / "metrics.json"

    def test_prefers_store_file_when_both_exist(self, view, tmp_path):
        _write_store(tmp_path)
        (tmp_path / "metrics.json").write_text("{}")

        result = _load_find_metrics_file(view)(tmp_path)

        assert result == tmp_path / ".agent_metrics.json"

    def test_neither_present_returns_store_file(self, view, tmp_path):
        result = _load_find_metrics_file(view)(tmp_path)

        assert result == tmp_path / ".agent_metrics.json"


def _run_cli(metrics_dir: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if k != "FORCE_COLOR"}
    env["COLUMNS"] = "200"
    env["LINES"] = "60"
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "cli.py"), *args,
         "--metrics-dir", str(metrics_dir)],
        capture_output=True,
        encoding="utf-8",
        env=env,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.mark.parametrize(
    "args, expected",
    [
        (["--once"], AGENT),
        (["--json"], PROJECT),
        (["--agent", AGENT], AGENT),
        (["--leaderboard", "--once"], AGENT),
        (["--achievements", "--once"], AGENT),
    ],
    ids=["once", "json", "agent", "leaderboard", "achievements"],
)
def test_cli_mode_reads_store_file(tmp_path, args, expected):
    _write_store(tmp_path)

    output = _run_cli(tmp_path, *args)

    assert expected in output
    assert "Waiting for metrics file" not in output
    assert "not found" not in output


def test_cli_json_falls_back_to_metrics_json(tmp_path):
    (tmp_path / "metrics.json").write_text(
        json.dumps({"project_name": "legacy-project", "agents": {}})
    )

    assert "legacy-project" in _run_cli(tmp_path, "--json")


def test_cli_json_prefers_store_file_when_both_exist(tmp_path):
    _write_store(tmp_path)
    (tmp_path / "metrics.json").write_text(
        json.dumps({"project_name": "legacy-project", "agents": {}})
    )

    output = _run_cli(tmp_path, "--json")

    assert PROJECT in output
    assert "legacy-project" not in output


def test_cli_neither_present_waits_for_store_file(tmp_path):
    output = _run_cli(tmp_path, "--once")

    assert "Waiting for metrics file" in output
    # Rich wraps long paths, so compare with the line breaks removed.
    assert str(tmp_path / ".agent_metrics.json") in output.replace("\n", "")
