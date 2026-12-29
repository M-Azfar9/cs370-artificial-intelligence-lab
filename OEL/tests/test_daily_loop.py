"""Unit tests for Task 4 Part 1: 10-slot Multi-Vehicle Daily Loop & 3-Disruption Rescheduler."""

from __future__ import annotations

from control_tower import CONFIG_NAMES, DailyControlTowerSimulator
from scheduling import generate_daily_parcels
from ui.payloads import build_scene_payload
from world import load_project_instance


def test_daily_loop_c0_c1_c2_complete_and_emit_multi_vehicle_frames() -> None:
    inst, ext = load_project_instance()
    sim = DailyControlTowerSimulator(inst, ext)

    for cfg in CONFIG_NAMES:
        res = sim.run_day(config_name=cfg, seed=42, enable_disruptions=True)
        assert res.config_name == cfg
        assert res.parcels_total == ext.parcels_per_day
        assert res.parcels_delivered == res.parcels_total
        assert 0.0 <= res.on_time_rate <= 1.0
        assert res.total_cost > 0.0
        assert len(res.frames) >= ext.horizon_slots
        assert all(len(frame["vehicles"]) == ext.fleet_size for frame in res.frames)

        # Verify all 3 official disruptions triggered
        triggered_types = {d["type"] for d in res.disruptions_triggered}
        assert triggered_types == {"depot_outage", "vehicle_breakdown", "rival_swarm"}


def test_slot6_v1_breakdown_reassigns_without_capability_or_capacity_violations() -> None:
    inst, ext = load_project_instance()
    parcels = generate_daily_parcels(inst, ext)
    parcel_by_id = {p.parcel_id: p for p in parcels}
    sim = DailyControlTowerSimulator(inst, ext)

    res = sim.run_day(config_name="C2", seed=7, parcels=parcels, enable_disruptions=True)
    assert 1 in res.broken_vehicles

    # Check V1 breakdown reschedule event or slot 6+ schedule validity
    slot_v_counts: dict[tuple[int, int], int] = {}
    for pid, (vid, slot) in res.final_schedule.items():
        if pid in res.reassigned_parcels:
            assert vid != 1, "Broken V1 must not receive reassigned parcels"
            assert parcel_by_id[pid].parcel_class in ext.vehicle_capabilities[vid]
        if slot >= 6:
            assert vid != 1, "No parcel should remain on V1 from slot 6 onward"
        slot_v_counts[(vid, slot)] = slot_v_counts.get((vid, slot), 0) + 1

    # Verify per-slot vehicle capacity <= ext.vehicle_capacity (7) for all surviving waves
    for (vid, slot), count in slot_v_counts.items():
        if slot >= 6 or vid != 1:
            assert count <= ext.vehicle_capacity

    # Verify V1 status is 'broken' in slot >= 6 frames
    slot6_frames = [f for f in res.frames if f["slot"] >= 6]
    assert slot6_frames
    assert all(f["vehicles"][1]["status"] == "broken" for f in slot6_frames)


def test_slot4_outage_and_slot7_rival_swarm_plus_payload() -> None:
    inst, ext = load_project_instance()
    sim = DailyControlTowerSimulator(inst, ext)
    res = sim.run_day(config_name="C1", seed=42, enable_disruptions=True)

    slot4_disruptions = [f for f in res.frames if f["slot"] == 4 and f["disruption"] is not None]
    slot7_frames = [f for f in res.frames if f["slot"] == 7]
    assert slot4_disruptions and slot4_disruptions[0]["disruption"]["type"] == "depot_outage"
    # Slot 7 must contain >= 3 rival swarm burst frames
    assert len(slot7_frames) >= 3
    assert slot7_frames[0]["disruption"]["type"] == "rival_swarm"

    payload = build_scene_payload(
        instance=inst,
        project_mode=True,
        project_extension=ext,
        project_daily_result=res,
    )
    assert payload["project_mode"]["enabled"] is True
    assert payload["project_mode"]["daily_summary"]["config_name"] == "C1"
    assert len(payload["simulation"]["timeline"]) == len(res.frames)
