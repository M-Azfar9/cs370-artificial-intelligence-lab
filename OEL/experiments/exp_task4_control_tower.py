"""Task 4 Part 3: 15-Day Control Tower Benchmark (C0 vs C1 vs C2) with 95% CIs.

Compares:
- ``C0``: OEL only (round-robin parcel dispatch + baseline A*, no CSP, no BN risk)
- ``C1``: OEL + CSP fleet scheduling (3-vehicle MRV/Min-Conflicts) + standard A*
- ``C2``: Full Smart City Control Tower (OEL + CSP + BN Risk-Aware A* + 3-disruption rescheduler)

Usage:
    python experiments/exp_task4_control_tower.py
    python experiments/exp_task4_control_tower.py --num-days 15
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import config
from control_tower.daily_loop import CONFIG_NAMES, DailyControlTowerSimulator
from game.tournament import format_pct_ci, format_val_ci, mean_t_ci, wilson_ci
from risk.bayesian_network import build_delivery_risk_bn
from risk.inference import build_risk_multiplier_map
from utils.stamping import print_stamped, save_stamped_figure, save_stamped_table, stamped_text
from world.instance import Instance
from world.project_instance import ProjectExtension, load_project_instance


def _df_to_markdown_table(df: pd.DataFrame) -> str:
    """Render a DataFrame as a GitHub-flavored Markdown table without tabulate."""
    headers = [str(c) for c in df.columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for _, row in df.iterrows():
        vals = [str(row[c]) for c in df.columns]
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def _build_ci_figure(summary_df: pd.DataFrame, num_days: int) -> plt.Figure:
    """Build 3-panel C0 vs C1 vs C2 95% CI comparison figure."""
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.6), dpi=150)
    configs = summary_df["config"].tolist()
    x = np.arange(len(configs))
    colors = ["#64748b", "#0ea5e9", "#10b981"]

    # Panel 1: On-Time Delivery Rate (%)
    ot_means = (summary_df["on_time_rate_mean"] * 100.0).to_numpy()
    ot_err_lo = np.maximum(0.0, ot_means - (summary_df["on_time_rate_ci_low"] * 100.0).to_numpy())
    ot_err_hi = np.maximum(0.0, (summary_df["on_time_rate_ci_high"] * 100.0).to_numpy() - ot_means)
    axes[0].bar(x, ot_means, yerr=[ot_err_lo, ot_err_hi], capsize=5, color=colors, alpha=0.9)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(configs)
    axes[0].set_ylim(0, 108)
    axes[0].set_ylabel("On-Time Rate (%)")
    axes[0].set_title(f"On-Time Delivery Rate ({num_days}d, 95% CI)")
    axes[0].grid(axis="y", linestyle="--", alpha=0.4)

    # Panel 2: Total Route Cost
    c_means = summary_df["total_cost_mean"].to_numpy()
    c_err_lo = np.maximum(0.0, c_means - summary_df["total_cost_ci_low"].to_numpy())
    c_err_hi = np.maximum(0.0, summary_df["total_cost_ci_high"].to_numpy() - c_means)
    axes[1].bar(x, c_means, yerr=[c_err_lo, c_err_hi], capsize=5, color=colors, alpha=0.9)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(configs)
    axes[1].set_ylabel("Total Cost")
    axes[1].set_title(f"Total Daily Route Cost ({num_days}d, 95% CI)")
    axes[1].grid(axis="y", linestyle="--", alpha=0.4)

    # Panel 3: Rival Interceptions
    i_means = summary_df["interceptions_mean"].to_numpy()
    i_err_lo = np.maximum(0.0, i_means - summary_df["interceptions_ci_low"].to_numpy())
    i_err_hi = np.maximum(0.0, summary_df["interceptions_ci_high"].to_numpy() - i_means)
    axes[2].bar(x, i_means, yerr=[i_err_lo, i_err_hi], capsize=5, color=colors, alpha=0.9)
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(configs)
    axes[2].set_ylabel("Interceptions / Day")
    axes[2].set_title(f"Rival Interceptions ({num_days}d, 95% CI)")
    axes[2].grid(axis="y", linestyle="--", alpha=0.4)

    fig.tight_layout()
    return fig


def run_task4_control_tower(
    instance: Instance | None = None,
    extension: ProjectExtension | None = None,
    output_dir: str | Path | None = None,
    num_days: int = 15,
    base_seed: int = 101,
    enable_disruptions: bool = True,
) -> dict[str, Any]:
    """Run the paired multi-day C0 vs C1 vs C2 benchmark with 95% CIs."""
    t0 = time.perf_counter()
    if instance is None or extension is None:
        inst, ext = load_project_instance()
    else:
        inst, ext = instance, extension

    out_dir = (
        Path(output_dir)
        if output_dir is not None
        else Path(config.OUTPUT_DIR) / "project" / "task4"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    bn = build_delivery_risk_bn(inst, ext, num_runs=2500, alpha=1.0, seed=42)
    _, multiplier_grid = build_risk_multiplier_map(
        bn,
        inst,
        evidence={"weather": "Clear", "rush_hour": "OffPeak"},
        risk_lambda=ext.risk_lambda,
    )
    sim = DailyControlTowerSimulator(inst, ext, bn=bn, risk_map=multiplier_grid)

    day_rows: list[dict[str, Any]] = []
    for day_idx in range(1, int(num_days) + 1):
        seed = int(base_seed) + day_idx - 1
        for cfg in CONFIG_NAMES:
            res = sim.run_day(
                config_name=cfg,
                seed=seed,
                enable_disruptions=enable_disruptions,
            )
            day_rows.append(
                {
                    "day": day_idx,
                    "seed": seed,
                    "config": cfg,
                    "on_time_rate": round(float(res.on_time_rate), 6),
                    "on_time_deliveries": int(res.on_time_deliveries),
                    "parcels_total": int(res.parcels_total),
                    "total_cost": round(float(res.total_cost), 3),
                    "interceptions": int(res.interceptions),
                    "reschedule_events": len(res.reschedule_events),
                }
            )

    days_df = pd.DataFrame(day_rows)
    days_csv = save_stamped_table(
        days_df,
        out_dir / "task4_c0_c1_c2_days.csv",
        title=f"Task 4 Control Tower {num_days}-Day Paired Benchmark",
    )

    summary_rows: list[dict[str, Any]] = []
    labels = {
        "C0": "C0 (OEL Only)",
        "C1": "C1 (OEL + CSP)",
        "C2": "C2 (OEL + CSP + BN Risk)",
    }
    for cfg in CONFIG_NAMES:
        sub = days_df[days_df["config"] == cfg]
        ot_mu, ot_lo, ot_hi = mean_t_ci(sub["on_time_rate"].tolist())
        ot_lo = max(0.0, ot_lo)
        ot_hi = min(1.0, ot_hi)

        succ = int(sub["on_time_deliveries"].sum())
        tot = int(sub["parcels_total"].sum())
        w_lo, w_hi = wilson_ci(succ, tot)

        c_mu, c_lo, c_hi = mean_t_ci(sub["total_cost"].tolist())
        c_lo = max(0.0, c_lo)
        i_mu, i_lo, i_hi = mean_t_ci(sub["interceptions"].tolist())
        i_lo = max(0.0, i_lo)

        summary_rows.append(
            {
                "config": cfg,
                "label": labels.get(cfg, cfg),
                "days": int(len(sub)),
                "on_time_rate_mean": round(ot_mu, 4),
                "on_time_rate_ci_low": round(ot_lo, 4),
                "on_time_rate_ci_high": round(ot_hi, 4),
                "on_time_rate_95ci": format_pct_ci(ot_mu, ot_lo, ot_hi),
                "pooled_on_time_95ci": format_pct_ci(succ / max(1, tot), w_lo, w_hi),
                "total_cost_mean": round(c_mu, 2),
                "total_cost_ci_low": round(c_lo, 2),
                "total_cost_ci_high": round(c_hi, 2),
                "total_cost_95ci": format_val_ci(c_mu, c_lo, c_hi, decimals=2),
                "interceptions_mean": round(i_mu, 3),
                "interceptions_ci_low": round(i_lo, 3),
                "interceptions_ci_high": round(i_hi, 3),
                "interceptions_95ci": format_val_ci(i_mu, i_lo, i_hi, decimals=3),
            }
        )

    summary_df = pd.DataFrame(summary_rows)
    summary_csv = save_stamped_table(
        summary_df,
        out_dir / "task4_c0_c1_c2_summary.csv",
        title=f"Task 4 Control Tower C0 vs C1 vs C2 Summary ({num_days} Days, 95% CIs)",
    )

    display_df = summary_df[
        ["config", "label", "days", "on_time_rate_95ci", "total_cost_95ci", "interceptions_95ci"]
    ]
    md_text = "\n".join(
        [
            f"# Task 4 Control Tower Benchmark ({num_days} Paired Days, 95% CIs)",
            "",
            _df_to_markdown_table(display_df),
            "",
            "## Key Observations",
            "- `C0` (OEL only) assigns parcels round-robin without CSP horizon/capability constraints or breakdown rescheduling.",
            "- `C1` (OEL + CSP) enforces vehicle capabilities, charging bays, and Slot 4/6/7 dynamic rescheduling.",
            "- `C2` (OEL + CSP + BN Risk) adds Bayesian `P(delay)`-weighted A* edge penalties (`risk_lambda`) to avoid rain/jammer delay corridors.",
        ]
    )
    summary_md = out_dir / "task4_c0_c1_c2_summary.md"
    summary_md.write_text(stamped_text(md_text) + "\n", encoding="utf-8")

    fig = _build_ci_figure(summary_df, num_days=int(num_days))
    ci_png = save_stamped_figure(fig, out_dir / "task4_c0_c1_c2_ci.png")
    plt.close(fig)

    runtime_s = round(time.perf_counter() - t0, 2)
    print_stamped(
        f"Task 4 Control Tower ({num_days} days) complete in {runtime_s:.2f}s:\n"
        + _df_to_markdown_table(display_df)
    )
    return {
        "summary_df": summary_df,
        "days_df": days_df,
        "runtime_s": runtime_s,
        "paths": {
            "days_csv": str(days_csv),
            "summary_csv": str(summary_csv),
            "summary_md": str(summary_md),
            "ci_png": str(ci_png),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Task 4 C0 vs C1 vs C2 15-day benchmark.")
    parser.add_argument("--num-days", type=int, default=15, help="Number of paired days (>= 10).")
    parser.add_argument("--base-seed", type=int, default=101, help="Starting day seed.")
    parser.add_argument("--no-disruptions", action="store_true", help="Disable Slot 4/6/7 disruptions.")
    parser.add_argument("--output-dir", default=None, help="Override output directory.")
    args = parser.parse_args(argv)
    run_task4_control_tower(
        output_dir=args.output_dir,
        num_days=args.num_days,
        base_seed=args.base_seed,
        enable_disruptions=not args.no_disruptions,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
