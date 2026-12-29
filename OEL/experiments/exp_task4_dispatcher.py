"""Task 4 Part 2: 4-Tool Control Tower Dispatcher Raw vs Validated 12-Request Audit."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

import pandas as pd

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import config
from llm_agent.project_requests import PROJECT_REQUESTS, load_project_traces, replay_project_request
from world.project_instance import load_project_instance


def run_task4_dispatcher_audit(*, export: bool = True) -> pd.DataFrame:
    """Evaluate all 12 Control Tower NL requests under Raw vs Validated execution."""
    inst, ext = load_project_instance()
    traces = load_project_traces()
    rows: list[dict[str, Any]] = []

    for spec in PROJECT_REQUESTS:
        raw_res = replay_project_request(spec, inst, ext, use_validator=False, traces=traces)
        val_res = replay_project_request(spec, inst, ext, use_validator=True, traces=traces)
        rows.append(
            {
                "RequestID": spec.request_id,
                "Category": spec.category,
                "Adversarial": spec.is_adversarial,
                "RawSuccess": raw_res.success,
                "RawExecErrors": len(raw_res.execution_errors),
                "ValidatedSuccess": val_res.success,
                "ValidatorBlocks": val_res.validation_failures,
                "FailureAudit": spec.expected_failure_mode or "Clean execution",
            }
        )

    df = pd.DataFrame(rows)
    if export:
        out_dir = Path(config.OUTPUT_DIR) / "project" / "task4"
        out_dir.mkdir(parents=True, exist_ok=True)
        csv_path = out_dir / "task4_dispatcher_audit.csv"
        md_path = out_dir / "task4_dispatcher_audit.md"
        df.to_csv(csv_path, index=False)
        headers = list(df.columns)
        sep = ["---"] * len(headers)
        table_lines = [
            "| " + " | ".join(headers) + " |",
            "| " + " | ".join(sep) + " |",
            *(
                "| " + " | ".join(str(row[h]) for h in headers) + " |"
                for _, row in df.iterrows()
            ),
        ]
        md_lines = [
            "# Task 4 Part 2: 4-Tool Control Tower Dispatcher Audit (Raw vs Validated)",
            "",
            f"- **Group Stamp:** `{config.STAMP}`",
            f"- **Total Requests Audited:** `{len(df)}`",
            f"- **Raw Success:** `{int(df['RawSuccess'].sum())}/{len(df)}`",
            f"- **Validated Success:** `{int(df['ValidatedSuccess'].sum())}/{len(df)}`",
            f"- **Validator Pre-Execution Blocks:** `{int(df['ValidatorBlocks'].sum())}`",
            "",
            *table_lines,
            "",
        ]
        md_path.write_text("\n".join(md_lines), encoding="utf-8")
    return df


if __name__ == "__main__":
    audit_df = run_task4_dispatcher_audit(export=True)
    print(f"Stamp: {config.STAMP}")
    print(audit_df.to_string(index=False))
