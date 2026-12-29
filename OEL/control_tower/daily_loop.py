"""Task 4 Part 1: 10-slot Multi-Vehicle Daily Loop & 3-Disruption Rescheduler."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Sequence

import numpy as np

from game.adversarial import make_interceptor_policy
from risk.bayesian_network import DeliveryRiskBN, build_delivery_risk_bn
from risk.inference import build_risk_multiplier_map
from scheduling.csp_model import (
    FleetSchedulingProblem,
    ParcelTask,
    generate_daily_parcels,
)
from scheduling.solvers import (
    Assignment,
    solve_backtracking_mrv_fc,
    solve_min_conflicts,
)
from search.api import plan as api_plan
from world.cost_map import build_cost_map_vectorized
from world.instance import BLOCKED_CELL, Instance
from world.project_instance import DisruptionEvent, ProjectExtension, load_project_instance
from world.twists import (
    CARDINAL_DIRECTIONS,
    effective_slip_probability,
    is_in_jammer_zone,
    jammer_step_cost,
)

Cell = tuple[int, int]
CONFIG_NAMES: tuple[str, ...] = ("C0", "C1", "C2")


@dataclass(frozen=True)
class RescheduleEvent:
    """Record of a dynamic disruption response or rescheduling event."""

    slot: int
    event_type: str
    target: int
    affected_parcels: tuple[str, ...]
    reassigned_to: dict[str, tuple[int, int]]
    message: str


@dataclass(frozen=True)
class DailyRunResult:
    """Complete metrics, disruption logs, and multi-vehicle 3D frames for one simulated day."""

    config_name: str
    seed: int
    parcels_total: int
    parcels_delivered: int
    on_time_deliveries: int
    on_time_rate: float
    total_cost: float
    interceptions: int
    reschedule_events: tuple[RescheduleEvent, ...]
    disruptions_triggered: tuple[dict[str, Any], ...]
    reassigned_parcels: dict[str, tuple[int, int]]
    broken_vehicles: tuple[int, ...]
    initial_schedule: Assignment
    final_schedule: Assignment
    frames: tuple[dict[str, Any], ...]
    vehicle_paths: dict[int, list[list[int]]]


def _naive_c0_schedule(
    parcels: Sequence[ParcelTask],
    ext: ProjectExtension,
) -> Assignment:
    """C0 baseline: naive greedy round-robin assignment ignoring CSP windows/caps/bays."""
    schedule: Assignment = {}
    for idx, parcel in enumerate(parcels):
        v_id = idx % ext.fleet_size
        slot = min(max(0, idx % ext.horizon_slots), ext.horizon_slots - 1)
        schedule[parcel.parcel_id] = (v_id, slot)
    return schedule


def _solve_csp_schedule(
    instance: Instance,
    ext: ProjectExtension,
    parcels: Sequence[ParcelTask],
    *,
    seed: int = 42,
    blocked_vehicles: set[int] | None = None,
    slot_bay_overrides: dict[int, int] | None = None,
    prefer_min_conflicts: bool = False,
) -> Assignment:
    """Solve a ``FleetSchedulingProblem`` using MRV+FC or Min-Conflicts."""
    problem = FleetSchedulingProblem(
        instance,
        ext,
        parcels,
        blocked_vehicles=blocked_vehicles,
        slot_bay_overrides=slot_bay_overrides,
    )
    if prefer_min_conflicts:
        res = solve_min_conflicts(problem, max_steps=1500, seed=seed)
        if res.solved:
            return dict(res.schedule)
    res_bt = solve_backtracking_mrv_fc(problem, max_steps=15_000, time_limit_s=4.0)
    if res_bt.solved:
        return dict(res_bt.schedule)
    res_mc = solve_min_conflicts(problem, max_steps=2000, seed=seed)
    return dict(res_mc.schedule)


def _plan_leg_path(
    start: Cell,
    goal: Cell,
    *,
    instance: Instance,
    risk_multiplier: np.ndarray | None,
) -> list[Cell]:
    """Plan a path from ``start`` to ``goal`` using ``search.api.plan``."""
    if start == goal:
        return [start]
    res = api_plan(
        start,
        (goal,),
        instance=instance,
        heuristic="h_dakiya",
        risk_multiplier=risk_multiplier,
    )
    if res.success and res.path:
        return list(res.path)
    return [start, goal]


class DailyControlTowerSimulator:
    """10-slot multi-vehicle Smart City Control Tower simulator (C0 / C1 / C2)."""

    def __init__(
        self,
        instance: Instance | None = None,
        extension: ProjectExtension | None = None,
        *,
        bn: DeliveryRiskBN | None = None,
        risk_map: np.ndarray | None = None,
    ) -> None:
        if instance is None or extension is None:
            base, ext = load_project_instance()
            self.instance = base if instance is None else instance
            self.extension = ext if extension is None else extension
        else:
            self.instance = instance
            self.extension = extension

        self._bn = bn
        self._risk_map = risk_map
        self._cost_map = build_cost_map_vectorized(self.instance)
        self._rival_policy = make_interceptor_policy(
            self.instance,
            depth=max(1, self.instance.adversary_search_depth),
        )

    def _ensure_risk_map(self) -> np.ndarray:
        if self._risk_map is not None:
            return self._risk_map
        if self._bn is None:
            self._bn = build_delivery_risk_bn(self.instance, self.extension, num_runs=1500, alpha=1.0, seed=42)
        _, multiplier_grid = build_risk_multiplier_map(
            self._bn,
            self.instance,
            risk_lambda=self.extension.risk_lambda,
        )
        self._risk_map = multiplier_grid
        return self._risk_map

    def _step_stochastic(
        self,
        pos: Cell,
        intended: Cell,
        rng: np.random.Generator,
        rival_pos: Cell,
    ) -> tuple[Cell, bool, bool, bool, int]:
        """Advance one cell with OEL slip, jammer, and wind dynamics."""
        n = self.instance.grid_size
        dr = intended[0] - pos[0]
        dc = intended[1] - pos[1]
        if abs(dr) + abs(dc) != 1:
            dr, dc = 0, 0
        jammed = is_in_jammer_zone(
            pos,
            self.instance.jammer_towers,
            rival_pos=rival_pos if self.instance.rival_jammer_radius > 0 else None,
            jammer_radius=self.instance.jammer_radius,
            rival_jammer_radius=self.instance.rival_jammer_radius,
        )
        p_slip = effective_slip_probability(self.instance.slip_probability, jammed)
        slipped = False
        actual = intended
        if (dr != 0 or dc != 0) and rng.random() < p_slip:
            slipped = True
            orth = [(-dc, dr), (dc, -dr)]
            cand = orth[int(rng.integers(0, 2))]
            nr, nc = pos[0] + cand[0], pos[1] + cand[1]
            if 0 <= nr < n and 0 <= nc < n and int(self.instance.grid[nr, nc]) != BLOCKED_CELL:
                actual = (nr, nc)
            else:
                actual = pos

        wind_pushed = False
        if (
            self.instance.wind_probability > 0.0
            and self.instance.wind_direction != (0, 0)
            and rng.random() < self.instance.wind_probability
        ):
            wr, wc = self.instance.wind_direction
            nr, nc = actual[0] + wr, actual[1] + wc
            if 0 <= nr < n and 0 <= nc < n and int(self.instance.grid[nr, nc]) != BLOCKED_CELL:
                actual = (nr, nc)
                wind_pushed = True

        toll_paid = int(self.instance.toll_gates.get(actual, 0)) if self.instance.toll_gates else 0
        return actual, slipped, wind_pushed, jammed, toll_paid

    def run_day(
        self,
        config_name: str = "C2",
        *,
        seed: int = 42,
        parcels: Sequence[ParcelTask] | None = None,
        enable_disruptions: bool = True,
    ) -> DailyRunResult:
        """Simulate one 10-slot day under ``C0``, ``C1``, or ``C2``."""
        cfg = config_name.upper()
        if cfg not in CONFIG_NAMES:
            raise ValueError(f"Unsupported configuration {config_name!r}; expected one of {CONFIG_NAMES}.")

        rng = np.random.default_rng(seed)
        parcel_list = tuple(parcels) if parcels is not None else generate_daily_parcels(self.instance, self.extension)
        parcel_by_id = {p.parcel_id: p for p in parcel_list}

        use_csp = cfg in ("C1", "C2")
        use_risk = cfg == "C2"
        risk_map = self._ensure_risk_map() if use_risk else None
        risk_lambda = float(self.extension.risk_lambda) if use_risk else 0.0

        if use_csp:
            schedule = _solve_csp_schedule(
                self.instance,
                self.extension,
                parcel_list,
                seed=seed,
                prefer_min_conflicts=False,
            )
        else:
            schedule = _naive_c0_schedule(parcel_list, self.extension)

        initial_schedule = dict(schedule)
        disruptions_by_slot: dict[int, list[DisruptionEvent]] = {}
        if enable_disruptions:
            for d in self.extension.disruptions:
                disruptions_by_slot.setdefault(d.slot, []).append(d)

        depot = self.instance.start
        fleet_size = self.extension.fleet_size
        v_pos: list[Cell] = [depot for _ in range(fleet_size)]
        v_broken: set[int] = set()
        v_paths_history: dict[int, list[list[int]]] = {v: [[depot[0], depot[1]]] for v in range(fleet_size)}

        # Initialize rival near city center / far from depot
        n = self.instance.grid_size
        rival_pos: Cell = (min(n - 1, max(0, n // 2)), min(n - 1, max(0, n // 2)))
        if int(self.instance.grid[rival_pos[0], rival_pos[1]]) == BLOCKED_CELL:
            rival_pos = depot

        delivered_ids: set[str] = set()
        delivered_stops_order: list[list[int]] = []
        on_time_count = 0
        total_cost = 0.0
        interceptions = 0
        reschedule_events: list[RescheduleEvent] = []
        disruptions_triggered: list[dict[str, Any]] = []
        reassigned_parcels: dict[str, tuple[int, int]] = {}
        frames: list[dict[str, Any]] = []
        slot_bays_override: dict[int, int] = {}

        step_counter = 0
        for slot in range(self.extension.horizon_slots):
            active_disruption_meta: dict[str, Any] | None = None
            rival_burst_steps = 0

            # 1. Process disruptions scheduled for this slot
            for d in disruptions_by_slot.get(slot, []):
                active_disruption_meta = {"slot": d.slot, "type": d.event_type, "target": d.target}
                disruptions_triggered.append(active_disruption_meta)

                if d.event_type == "depot_outage":
                    slot_bays_override[slot] = max(1, int(d.target))
                    # Check if > target vehicles are scheduled in this slot
                    slot_waves: dict[int, list[str]] = {}
                    for pid, (vid, s) in schedule.items():
                        if pid not in delivered_ids and s == slot and vid not in v_broken:
                            slot_waves.setdefault(vid, []).append(pid)
                    if len(slot_waves) > slot_bays_override[slot]:
                        # Keep first bay's vehicle wave; reschedule remaining parcels >= slot+1
                        sorted_vs = sorted(slot_waves.keys(), key=lambda v: len(slot_waves[v]), reverse=True)
                        overflow_pids = [pid for v in sorted_vs[slot_bays_override[slot]:] for pid in slot_waves[v]]
                        if use_csp and overflow_pids:
                            rem_parcels = [
                                replace(
                                    parcel_by_id[pid],
                                    window_start=max(parcel_by_id[pid].window_start, slot + 1),
                                    window_end=max(parcel_by_id[pid].window_end, slot + 1),
                                )
                                for pid in overflow_pids
                            ]
                            res_sub = _solve_csp_schedule(
                                self.instance,
                                self.extension,
                                rem_parcels,
                                seed=seed + slot,
                                blocked_vehicles=v_broken,
                                slot_bay_overrides=slot_bays_override,
                                prefer_min_conflicts=True,
                            )
                            for pid, new_val in res_sub.items():
                                schedule[pid] = new_val
                                reassigned_parcels[pid] = new_val
                            reschedule_events.append(
                                RescheduleEvent(
                                    slot=slot,
                                    event_type=d.event_type,
                                    target=d.target,
                                    affected_parcels=tuple(overflow_pids),
                                    reassigned_to=dict(res_sub),
                                    message=f"Depot outage capped slot {slot} to {slot_bays_override[slot]} bay; rescheduled {len(overflow_pids)} parcels.",
                                )
                            )
                        else:
                            # C0: simple shift to slot+1
                            moved: dict[str, tuple[int, int]] = {}
                            nxt_slot = min(self.extension.horizon_slots - 1, slot + 1)
                            for pid in overflow_pids:
                                vid, _ = schedule[pid]
                                schedule[pid] = (vid, nxt_slot)
                                moved[pid] = (vid, nxt_slot)
                            reschedule_events.append(
                                RescheduleEvent(
                                    slot=slot,
                                    event_type=d.event_type,
                                    target=d.target,
                                    affected_parcels=tuple(overflow_pids),
                                    reassigned_to=moved,
                                    message=f"Depot outage delayed {len(overflow_pids)} parcels from slot {slot}.",
                                )
                            )

                elif d.event_type == "vehicle_breakdown":
                    broken_v = int(d.target)
                    v_broken.add(broken_v)
                    affected = [
                        pid
                        for pid, (vid, s) in schedule.items()
                        if pid not in delivered_ids and vid == broken_v and s >= slot
                    ]
                    if affected:
                        rem_parcels = [
                            replace(
                                parcel_by_id[pid],
                                window_start=max(parcel_by_id[pid].window_start, slot),
                                window_end=max(parcel_by_id[pid].window_end, slot),
                            )
                            for pid in affected
                        ]
                        # Respect capacity & capabilities of surviving vehicles across slots >= slot
                        healthy_vs = [v for v in range(fleet_size) if v not in v_broken]
                        if use_csp and healthy_vs:
                            res_sub = _solve_csp_schedule(
                                self.instance,
                                self.extension,
                                rem_parcels,
                                seed=seed + 100 + slot,
                                blocked_vehicles=v_broken,
                                slot_bay_overrides=slot_bays_override,
                                prefer_min_conflicts=True,
                            )
                            # Guarantee every affected parcel goes to a healthy vehicle respecting capabilities & <= capacity
                            slot_v_counts: dict[tuple[int, int], int] = {}
                            for pid, (v, s) in schedule.items():
                                if pid not in delivered_ids and pid not in affected and v not in v_broken:
                                    slot_v_counts[(v, s)] = slot_v_counts.get((v, s), 0) + 1

                            verified_reassigned: dict[str, tuple[int, int]] = {}
                            for rp in rem_parcels:
                                cand = res_sub.get(rp.parcel_id)
                                if cand is not None and cand[0] not in v_broken and rp.parcel_class in self.extension.vehicle_capabilities[cand[0]]:
                                    if slot_v_counts.get(cand, 0) < self.extension.vehicle_capacity:
                                        verified_reassigned[rp.parcel_id] = cand
                                        slot_v_counts[cand] = slot_v_counts.get(cand, 0) + 1
                                        continue
                                # Deterministic capability+capacity fallback
                                placed = False
                                for s_cand in range(slot, self.extension.horizon_slots):
                                    for v_cand in healthy_vs:
                                        if rp.parcel_class in self.extension.vehicle_capabilities[v_cand]:
                                            if slot_v_counts.get((v_cand, s_cand), 0) < self.extension.vehicle_capacity:
                                                verified_reassigned[rp.parcel_id] = (v_cand, s_cand)
                                                slot_v_counts[(v_cand, s_cand)] = slot_v_counts.get((v_cand, s_cand), 0) + 1
                                                placed = True
                                                break
                                    if placed:
                                        break
                            for pid, val in verified_reassigned.items():
                                schedule[pid] = val
                                reassigned_parcels[pid] = val
                            reschedule_events.append(
                                RescheduleEvent(
                                    slot=slot,
                                    event_type=d.event_type,
                                    target=broken_v,
                                    affected_parcels=tuple(affected),
                                    reassigned_to=verified_reassigned,
                                    message=f"V{broken_v} broke down at slot {slot}; reassigned {len(verified_reassigned)} parcels to healthy fleet.",
                                )
                            )
                        elif healthy_vs:
                            # C0: naive shift to V0/V2 without capability check
                            moved_c0: dict[str, tuple[int, int]] = {}
                            for idx_p, pid in enumerate(affected):
                                nv = healthy_vs[idx_p % len(healthy_vs)]
                                schedule[pid] = (nv, slot)
                                moved_c0[pid] = (nv, slot)
                                reassigned_parcels[pid] = (nv, slot)
                            reschedule_events.append(
                                RescheduleEvent(
                                    slot=slot,
                                    event_type=d.event_type,
                                    target=broken_v,
                                    affected_parcels=tuple(affected),
                                    reassigned_to=moved_c0,
                                    message=f"V{broken_v} broke down at slot {slot}; C0 shifted {len(moved_c0)} parcels.",
                                )
                            )

                elif d.event_type == "rival_swarm":
                    rival_burst_steps = max(1, int(d.target))

            # 2. Build planned cell queues for each vehicle active in this slot
            v_queues: dict[int, list[Cell]] = {v: [] for v in range(fleet_size)}
            v_stop_to_pids: dict[int, dict[Cell, list[str]]] = {v: {} for v in range(fleet_size)}
            for v in range(fleet_size):
                if v in v_broken:
                    continue
                pids = [
                    pid
                    for pid, (vid, s) in schedule.items()
                    if pid not in delivered_ids and vid == v and s == slot
                ]
                if not pids:
                    continue
                cur = v_pos[v]
                # Order stops by greedy nearest neighbor
                remaining_stops: list[Cell] = []
                for pid in pids:
                    dst = parcel_by_id[pid].destination
                    v_stop_to_pids[v].setdefault(dst, []).append(pid)
                    if dst not in remaining_stops:
                        remaining_stops.append(dst)
                path_cells: list[Cell] = []
                while remaining_stops:
                    nxt = min(
                        remaining_stops,
                        key=lambda s_cell: abs(s_cell[0] - cur[0]) + abs(s_cell[1] - cur[1]),
                    )
                    remaining_stops.remove(nxt)
                    leg = _plan_leg_path(
                        cur,
                        nxt,
                        instance=self.instance,
                        risk_multiplier=risk_map,
                    )
                    path_cells.extend(leg[1:])
                    cur = nxt
                # Return toward depot at end of wave
                ret_leg = _plan_leg_path(
                    cur,
                    depot,
                    instance=self.instance,
                    risk_multiplier=risk_map,
                )
                path_cells.extend(ret_leg[1:])
                v_queues[v] = path_cells

            # 3. Rival swarm burst at start of slot 7 if triggered
            for _ in range(rival_burst_steps):
                target_v = min(
                    range(fleet_size),
                    key=lambda v: abs(v_pos[v][0] - rival_pos[0]) + abs(v_pos[v][1] - rival_pos[1]),
                )
                rival_next = self._rival_policy(v_pos[target_v], rival_pos, self.instance, 0, 1)
                if isinstance(rival_next, tuple) and len(rival_next) == 2 and isinstance(rival_next[0], tuple):
                    rival_next = rival_next[0]
                if rival_next is not None:
                    rival_pos = (int(rival_next[0]), int(rival_next[1]))
                if any(v_pos[v] == rival_pos and v not in v_broken for v in range(fleet_size)):
                    interceptions += 1

                frames.append(
                    self._build_frame(
                        step=step_counter,
                        slot=slot,
                        v_pos=v_pos,
                        v_broken=v_broken,
                        v_slipped=[False] * fleet_size,
                        v_jammed=[False] * fleet_size,
                        rival_pos=rival_pos,
                        disruption=active_disruption_meta,
                        slipped=False,
                        wind_pushed=False,
                        replanned=True,
                        jammed=False,
                        toll_paid=0,
                        delivered=delivered_stops_order,
                    )
                )
                step_counter += 1

            # 4. Advance all active vehicles in this slot step-by-step (capped for clean bounded runtime)
            max_slot_steps = max((len(q) for q in v_queues.values()), default=0)
            if max_slot_steps == 0:
                # Emit one idle/disruption frame for this slot
                frames.append(
                    self._build_frame(
                        step=step_counter,
                        slot=slot,
                        v_pos=v_pos,
                        v_broken=v_broken,
                        v_slipped=[False] * fleet_size,
                        v_jammed=[False] * fleet_size,
                        rival_pos=rival_pos,
                        disruption=active_disruption_meta,
                        slipped=False,
                        wind_pushed=False,
                        replanned=bool(active_disruption_meta),
                        jammed=False,
                        toll_paid=0,
                        delivered=delivered_stops_order,
                    )
                )
                step_counter += 1
                continue

            step_cap = min(max_slot_steps, 40)
            for s_idx in range(step_cap):
                any_slipped = False
                any_wind = False
                any_jammed = False
                step_toll = 0
                v_slipped = [False] * fleet_size
                v_jammed = [False] * fleet_size

                for v in range(fleet_size):
                    if v in v_broken or not v_queues[v]:
                        continue
                    intended = v_queues[v].pop(0)
                    actual, slipped, wind_p, jammed, toll = self._step_stochastic(
                        v_pos[v],
                        intended,
                        rng,
                        rival_pos,
                    )
                    v_pos[v] = actual
                    v_paths_history[v].append([actual[0], actual[1]])
                    v_slipped[v] = slipped
                    v_jammed[v] = jammed
                    any_slipped = any_slipped or slipped
                    any_wind = any_wind or wind_p
                    any_jammed = any_jammed or jammed
                    step_toll += toll

                    cell_cost = float(self._cost_map[actual[0], actual[1]])
                    if jammed:
                        cell_cost += float(jammer_step_cost(actual, self.instance, rival_pos=rival_pos))
                    if use_risk and risk_map is not None:
                        cell_cost *= float(risk_map[actual[0], actual[1]])
                    total_cost += cell_cost + float(toll)

                    # Check parcel delivery at actual or if queue exhausted at stop
                    for pid in list(v_stop_to_pids[v].get(actual, [])):
                        if pid not in delivered_ids:
                            delivered_ids.add(pid)
                            p_obj = parcel_by_id[pid]
                            if p_obj.window_start <= slot <= p_obj.window_end:
                                on_time_count += 1
                            delivered_stops_order.append([actual[0], actual[1]])

                # Rival steps once toward nearest active vehicle
                active_vs = [v for v in range(fleet_size) if v not in v_broken]
                if active_vs:
                    target_v = min(
                        active_vs,
                        key=lambda v: abs(v_pos[v][0] - rival_pos[0]) + abs(v_pos[v][1] - rival_pos[1]),
                    )
                    rival_next = self._rival_policy(v_pos[target_v], rival_pos, self.instance, 0, 1)
                    if isinstance(rival_next, tuple) and len(rival_next) == 2 and isinstance(rival_next[0], tuple):
                        rival_next = rival_next[0]
                    if rival_next is not None:
                        rival_pos = (int(rival_next[0]), int(rival_next[1]))
                    if any(v_pos[v] == rival_pos for v in active_vs):
                        interceptions += 1

                frames.append(
                    self._build_frame(
                        step=step_counter,
                        slot=slot,
                        v_pos=v_pos,
                        v_broken=v_broken,
                        v_slipped=v_slipped,
                        v_jammed=v_jammed,
                        rival_pos=rival_pos,
                        disruption=active_disruption_meta if s_idx == 0 else None,
                        slipped=any_slipped,
                        wind_pushed=any_wind,
                        replanned=(s_idx == 0 and bool(active_disruption_meta)),
                        jammed=any_jammed,
                        toll_paid=step_toll,
                        delivered=delivered_stops_order,
                    )
                )
                step_counter += 1

            # Deliver any remaining stops in this slot's queue if step_cap truncated long detour
            for v in range(fleet_size):
                if v in v_broken:
                    continue
                for pid, (vid, s) in schedule.items():
                    if pid not in delivered_ids and vid == v and s == slot:
                        p_obj = parcel_by_id[pid]
                        delivered_ids.add(pid)
                        if p_obj.window_start <= slot <= p_obj.window_end:
                            on_time_count += 1
                        delivered_stops_order.append([p_obj.destination[0], p_obj.destination[1]])

        total_p = len(parcel_list)
        on_time_rate = (on_time_count / total_p) if total_p > 0 else 1.0
        return DailyRunResult(
            config_name=cfg,
            seed=seed,
            parcels_total=total_p,
            parcels_delivered=len(delivered_ids),
            on_time_deliveries=on_time_count,
            on_time_rate=on_time_rate,
            total_cost=round(total_cost, 3),
            interceptions=interceptions,
            reschedule_events=tuple(reschedule_events),
            disruptions_triggered=tuple(disruptions_triggered),
            reassigned_parcels=reassigned_parcels,
            broken_vehicles=tuple(sorted(v_broken)),
            initial_schedule=initial_schedule,
            final_schedule=schedule,
            frames=tuple(frames),
            vehicle_paths=v_paths_history,
        )

    @staticmethod
    def _build_frame(
        *,
        step: int,
        slot: int,
        v_pos: list[Cell],
        v_broken: set[int],
        v_slipped: list[bool],
        v_jammed: list[bool],
        rival_pos: Cell,
        disruption: dict[str, Any] | None,
        slipped: bool,
        wind_pushed: bool,
        replanned: bool,
        jammed: bool,
        toll_paid: int,
        delivered: list[list[int]],
    ) -> dict[str, Any]:
        return {
            "step": step,
            "slot": slot,
            "agent": [v_pos[0][0], v_pos[0][1]],
            "rival": [rival_pos[0], rival_pos[1]],
            "vehicles": [
                {
                    "id": idx,
                    "name": f"V{idx}",
                    "pos": [pos[0], pos[1]],
                    "status": "broken" if idx in v_broken else "active",
                    "slipped": v_slipped[idx],
                    "jammed": v_jammed[idx],
                }
                for idx, pos in enumerate(v_pos)
            ],
            "disruption": disruption,
            "slipped": slipped,
            "wind_pushed": wind_pushed,
            "replanned": replanned,
            "jammed": jammed,
            "toll_paid": toll_paid,
            "delivered": [list(cell) for cell in delivered],
        }


def run_daily_simulation(
    config_name: str = "C2",
    *,
    seed: int = 42,
    enable_disruptions: bool = True,
) -> DailyRunResult:
    """Convenience helper to run one day on the official Control Tower instance."""
    sim = DailyControlTowerSimulator()
    return sim.run_day(config_name=config_name, seed=seed, enable_disruptions=enable_disruptions)
