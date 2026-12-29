"""End-to-end integration tests for Sprint P09 (C0/C1/C2 benchmark & unified run_all.py)."""

from __future__ import annotations

import json
from pathlib import Path
import sys

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import config
from experiments.exp_task4_control_tower import run_task4_control_tower
import run_all as run_all_mod


def test_task4_control_tower_benchmark_artifacts(tmp_path: Path) -> None:
    res = run_task4_control_tower(output_dir=tmp_path / "task4", num_days=2, base_seed=101)
    summary_df = res["summary_df"]
    days_df = res["days_df"]

    assert list(summary_df["config"]) == ["C0", "C1", "C2"]
    assert len(days_df) == 6
    for key in ("days_csv", "summary_csv", "summary_md", "ci_png"):
        p = Path(res["paths"][key])
        assert p.exists(), f"Missing artifact {key}: {p}"
        if p.suffix in {".csv", ".md"}:
            assert config.STAMP.split("|")[0] in p.read_text(encoding="utf-8")


def test_run_all_project_only_end_to_end(tmp_path: Path) -> None:
    res = run_all_mod.run_all(
        output_dir=tmp_path / "out",
        num_days=2,
        run_oel=False,
        run_project=True,
    )
    manifest_path = Path(res["manifest_path"])
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    parts = [p["part"] for p in manifest["parts"]]
    assert parts == ["Task 2", "Task 3", "Task 4 (Dispatcher)", "Task 4 (Control Tower)"]
    assert Path(res["summary_csv"]).exists()
    assert Path(res["summary_md"]).exists()
