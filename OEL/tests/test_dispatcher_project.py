"""Unit tests for Task 4 Part 2: 4-Tool Control Tower Dispatcher & Validator."""

from __future__ import annotations

from experiments.exp_task4_dispatcher import run_task4_dispatcher_audit
from llm_agent import (
    PROJECT_SUPPORTED_TOOLS,
    SUPPORTED_TOOLS,
    build_langchain_tools,
    dispatch_command,
    validate_tool_call,
)
from llm_agent.project_requests import PROJECT_REQUESTS
from world import load_project_instance


def test_mode_aware_tool_registration_preserves_oel_and_exposes_4_project_tools() -> None:
    oel_names = tuple(t.name for t in build_langchain_tools(mode="oel"))
    ct_names = tuple(t.name for t in build_langchain_tools(mode="control_tower"))
    assert oel_names == SUPPORTED_TOOLS
    assert ct_names == PROJECT_SUPPORTED_TOOLS
    assert ct_names == ("plan_route", "simulate", "reschedule", "query_risk")


def test_control_tower_validator_blocks_all_illegal_arguments() -> None:
    inst, ext = load_project_instance()

    # 1. Invalid BN node & state
    v_bn = validate_tool_call(
        "query_risk",
        {"query_var": "delay", "evidence": {"weather": "Tornado", "traffic": "Extreme"}},
        inst,
        allowed_tools=PROJECT_SUPPORTED_TOOLS,
        project_extension=ext,
    )
    assert not v_bn.valid
    assert any("Tornado" in e or "traffic" in e for e in v_bn.errors)

    # 2. Out-of-range disruption slot (not in 0..9)
    v_slot = validate_tool_call(
        "reschedule",
        {"event_type": "vehicle_breakdown", "slot": 12, "target": 1},
        inst,
        allowed_tools=PROJECT_SUPPORTED_TOOLS,
        project_extension=ext,
    )
    assert not v_slot.valid
    assert any("out of range" in e for e in v_slot.errors)

    # 3. Nonexistent vehicle ID
    v_missing = validate_tool_call(
        "reschedule",
        {"event_type": "vehicle_breakdown", "slot": 6, "target": 1, "reassign_to_vehicle": 9},
        inst,
        allowed_tools=PROJECT_SUPPORTED_TOOLS,
        project_extension=ext,
    )
    assert not v_missing.valid

    # 4. Broken vehicle reassignment & incompatible capability (hazmat -> V0)
    v_broken = validate_tool_call(
        "reschedule",
        {"event_type": "vehicle_breakdown", "slot": 6, "target": 1, "reassign_to_vehicle": 1},
        inst,
        allowed_tools=PROJECT_SUPPORTED_TOOLS,
        project_extension=ext,
    )
    assert not v_broken.valid

    v_cap = validate_tool_call(
        "reschedule",
        {"event_type": "vehicle_breakdown", "slot": 6, "target": 1, "parcel_class": "hazmat", "reassign_to_vehicle": 0},
        inst,
        allowed_tools=PROJECT_SUPPORTED_TOOLS,
        project_extension=ext,
    )
    assert not v_cap.valid

    # 5. Blocked stop coordinate
    v_stop = validate_tool_call(
        "plan_route",
        {"algorithm": "A*", "stops": [[0, 0]]},
        inst,
        allowed_tools=PROJECT_SUPPORTED_TOOLS,
        project_extension=ext,
    )
    assert not v_stop.valid


def test_offline_control_tower_dispatch_and_12_request_audit() -> None:
    inst, ext = load_project_instance()
    res = dispatch_command(
        "Vehicle 1 broke down at slot 6, reschedule hazmat parcels and check east corridor risk under Rain.",
        inst,
        use_validator=True,
        force_offline=True,
        mode="control_tower",
        project_extension=ext,
    )
    assert res.success
    assert res.last_reschedule is not None
    assert res.last_risk_query is not None

    df = run_task4_dispatcher_audit(export=False)
    assert len(df) == len(PROJECT_REQUESTS) >= 12
    # All 12 validated runs succeed after catching & recovering from the 4 adversarial traps
    assert int(df["ValidatedSuccess"].sum()) == len(df)
    assert int(df["ValidatorBlocks"].sum()) >= 4
    # Raw execution fails on the 4 adversarial traps while Validated catches and recovers them
    assert int(df["RawSuccess"].sum()) < int(df["ValidatedSuccess"].sum())
