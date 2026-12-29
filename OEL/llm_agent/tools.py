"""Domain tools (`plan_route`, `simulate`, `inspect_tolls_and_jammers`) for the Part D dispatcher."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from langchain_core.tools import StructuredTool

import config
from game.evaluation import BASELINE_EVAL_WEIGHTS, make_hybrid_agent_policy
from llm_agent.validator import (
    InspectTollsAndJammersArgs,
    PlanRouteArgs,
    QueryRiskArgs,
    RescheduleArgs,
    SimulateArgs,
    normalize_algorithm,
    normalize_heuristic,
)
from oel_instance import TERRAINS
from risk.bayesian_network import build_delivery_risk_bn
from risk.inference import build_risk_multiplier_map, exact_query, rejection_sampling
from scheduling.csp_model import FleetSchedulingProblem, generate_daily_parcels
from scheduling.solvers import solve_min_conflicts
from world.project_instance import ProjectExtension, load_project_extension
from search.informed import INFORMED_ALGORITHMS, solve_informed
from search.problem import DeliverySearchProblem, DeliveryState, SearchResult
from search.uninformed import UNINFORMED_ALGORITHMS, solve_uninformed
from world.instance import BLOCKED_CELL, Instance
from world.simulator import SimulationResult, StochasticSimulator
from world.twists import generate_twists_for_grid, is_in_jammer_zone, minimum_toll_for_all_stops


@dataclass
class ToolExecutionArtifacts:
    """Mutable per-run container holding typed outputs from Part D tool executions."""

    last_search_result: SearchResult | None = None
    last_simulation_result: SimulationResult | None = None
    last_inspection: dict[str, Any] | None = None
    last_reschedule: dict[str, Any] | None = None
    last_risk_query: dict[str, Any] | None = None
    last_effective_instance: Instance | None = None
    effective_tolls_enabled: bool | None = None
    effective_wind_enabled: bool | None = None
    effective_third_twist_enabled: bool | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


def _resolve_stops_flexible(
    raw_stops: list[Any] | None,
    instance: Instance,
) -> tuple[tuple[int, int], ...]:
    """Resolve 1-based stop indices or ``(row, col)`` pairs (raw execution path)."""
    if raw_stops is None:
        return instance.delivery_stops

    resolved: list[tuple[int, int]] = []
    for item in raw_stops:
        if isinstance(item, int) and not isinstance(item, bool):
            idx = item - 1
            if not (0 <= idx < len(instance.delivery_stops)):
                raise IndexError(
                    f"Stop index {item} is out of range 1..{len(instance.delivery_stops)}."
                )
            resolved.append(instance.delivery_stops[idx])
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            r, c = int(item[0]), int(item[1])
            resolved.append((r, c))
        else:
            raise ValueError(f"Unsupported stop specification: {item!r}")
    return tuple(resolved)


def build_constrained_instance(
    instance: Instance,
    *,
    stops_override: tuple[tuple[int, int], ...] | None = None,
    start_override: tuple[int, int] | None = None,
    avoid_terrains: tuple[str, ...] | list[str] = (),
    toll_budget_override: int | None = None,
    slip_probability: float | None = None,
    wind_enabled: bool | None = None,
    tolls_enabled: bool | None = None,
    third_twist_enabled: bool | None = None,
) -> Instance:
    """Construct a derived immutable ``Instance`` honoring requested constraint overrides."""
    grid = instance.grid.copy()
    if avoid_terrains:
        for terrain_name in avoid_terrains:
            key = terrain_name.strip().lower()
            if key not in TERRAINS:
                raise ValueError(f"Unknown terrain {terrain_name!r}; expected one of {TERRAINS}.")
            t_idx = TERRAINS.index(key)
            grid[grid == t_idx] = BLOCKED_CELL
    grid.setflags(write=False)

    active_start = start_override if start_override is not None else instance.start
    active_stops = stops_override if stops_override is not None else instance.delivery_stops

    size = int(grid.shape[0])
    for name, cell in [("start", active_start), *[(f"stop[{i}]", s) for i, s in enumerate(active_stops)]]:
        r, c = cell
        if not (0 <= r < size and 0 <= c < size):
            raise IndexError(f"{name}={cell} is outside {size}x{size} grid.")
        if int(grid[r, c]) == BLOCKED_CELL:
            raise ValueError(f"{name}={cell} lies on a blocked or avoided terrain cell.")

    use_tolls = bool(instance.toll_gates) if tolls_enabled is None else bool(tolls_enabled)
    use_wind = instance.wind_probability > 0.0 if wind_enabled is None else bool(wind_enabled)
    use_jammers = (
        bool(instance.jammer_towers)
        if third_twist_enabled is None
        else bool(third_twist_enabled)
    )

    if use_tolls and instance.toll_gates:
        toll_gates = dict(instance.toll_gates)
        default_budget = int(instance.toll_budget)
    elif use_tolls:
        twists = generate_twists_for_grid(
            grid,
            active_start,
            active_stops,
            tolls_enabled=True,
            wind_enabled=use_wind,
            third_twist_enabled=use_jammers,
        )
        toll_gates = twists.toll_gates
        default_budget = twists.toll_budget
    else:
        toll_gates = {}
        default_budget = 0

    budget = default_budget if toll_budget_override is None else int(toll_budget_override)
    if budget < 0:
        raise ValueError(f"toll_budget cannot be negative (got {budget}).")

    if use_wind and instance.wind_direction != (0, 0):
        wind_dir = instance.wind_direction
        wind_prob = float(instance.wind_probability) if instance.wind_probability > 0.0 else float(config.WIND_PROBABILITY)
    elif use_wind:
        twists = generate_twists_for_grid(
            grid,
            active_start,
            active_stops,
            tolls_enabled=use_tolls,
            wind_enabled=True,
            third_twist_enabled=use_jammers,
        )
        wind_dir = twists.wind_direction
        wind_prob = twists.wind_probability
    else:
        wind_dir = (0, 0)
        wind_prob = 0.0

    if use_jammers and instance.jammer_towers:
        jammer_towers = instance.jammer_towers
        jammer_radius = int(instance.jammer_radius) or int(config.JAMMER_RADIUS)
        rival_jammer_radius = int(instance.rival_jammer_radius) or int(config.RIVAL_JAMMER_RADIUS)
        jammer_shield_cost = int(instance.jammer_shield_cost) or int(config.JAMMER_COST)
    elif use_jammers:
        twists = generate_twists_for_grid(
            grid,
            active_start,
            active_stops,
            tolls_enabled=use_tolls,
            wind_enabled=use_wind,
            third_twist_enabled=True,
        )
        jammer_towers = twists.jammer_towers
        jammer_radius = twists.jammer_radius
        rival_jammer_radius = twists.rival_jammer_radius
        jammer_shield_cost = twists.jammer_shield_cost
    else:
        jammer_towers = ()
        jammer_radius = 0
        rival_jammer_radius = 0
        jammer_shield_cost = 0

    eff_slip = (
        float(instance.slip_probability)
        if slip_probability is None
        else float(slip_probability)
    )
    if eff_slip < 0.0 or eff_slip > 1.0:
        raise ValueError(f"slip_probability must lie in [0.0, 1.0] (got {eff_slip}).")

    return replace(
        instance,
        grid=grid,
        start=active_start,
        delivery_stops=active_stops,
        slip_probability=eff_slip,
        toll_gates=toll_gates,
        toll_budget=budget,
        wind_direction=wind_dir,
        wind_probability=wind_prob,
        jammer_towers=jammer_towers,
        jammer_radius=jammer_radius,
        rival_jammer_radius=rival_jammer_radius,
        jammer_shield_cost=jammer_shield_cost,
    )


def _solve_single_problem(
    problem: DeliverySearchProblem,
    *,
    algorithm: str,
    heuristic: str,
    wa_weight: float,
    dls_depth_limit: int,
) -> SearchResult:
    """Dispatch one validated/raw ``DeliverySearchProblem`` to the chosen Part B planner."""
    canonical_algo = normalize_algorithm(algorithm) or algorithm
    canonical_heur = normalize_heuristic(heuristic) or heuristic

    if canonical_algo in UNINFORMED_ALGORITHMS:
        return solve_uninformed(
            canonical_algo,
            problem,
            depth_limit=int(dls_depth_limit),
        )
    if canonical_algo in INFORMED_ALGORITHMS:
        return solve_informed(
            problem,
            canonical_algo,
            heuristic=canonical_heur,
            weight=float(wa_weight),
        )
    raise ValueError(
        f"Unsupported algorithm {algorithm!r}; expected one of {UNINFORMED_ALGORITHMS + INFORMED_ALGORITHMS}."
    )


def _solve_strict_order(
    constrained_instance: Instance,
    ordered_stops: tuple[tuple[int, int], ...],
    *,
    algorithm: str,
    heuristic: str,
    wa_weight: float,
    dls_depth_limit: int,
) -> SearchResult:
    """Chain Part B planners leg-by-leg to strictly satisfy sequential stop ordering."""
    cur_pos = constrained_instance.start
    cur_budget = int(constrained_instance.toll_budget) if constrained_instance.toll_gates else 0
    stop_to_bit = {stop: idx for idx, stop in enumerate(ordered_stops)}
    delivered_mask = (1 << stop_to_bit[cur_pos]) if cur_pos in stop_to_bit else 0

    full_path: list[tuple[int, int]] = [cur_pos]
    full_states: list[DeliveryState] = [
        DeliveryState(cur_pos[0], cur_pos[1], delivered_mask, cur_budget)
    ]
    expanded_order: list[tuple[int, int]] = []
    seen_expanded: set[tuple[int, int]] = set()
    total_cost = 0
    nodes_expanded = 0
    nodes_generated = 0
    runtime_ms = 0.0
    peak_memory_kb = 0.0
    budget_used = 0
    algo_name = normalize_algorithm(algorithm) or algorithm

    for target_stop in ordered_stops:
        bit = 1 << stop_to_bit[target_stop]
        if delivered_mask & bit:
            continue

        leg_instance = replace(
            constrained_instance,
            start=cur_pos,
            delivery_stops=(target_stop,),
            toll_budget=cur_budget,
        )
        leg_problem = DeliverySearchProblem(leg_instance)
        leg_res = _solve_single_problem(
            leg_problem,
            algorithm=algorithm,
            heuristic=heuristic,
            wa_weight=wa_weight,
            dls_depth_limit=dls_depth_limit,
        )
        algo_name = leg_res.algorithm
        nodes_expanded += leg_res.nodes_expanded
        nodes_generated += leg_res.nodes_generated
        runtime_ms += leg_res.runtime_ms
        peak_memory_kb = max(peak_memory_kb, leg_res.peak_memory_kb)

        for cell in leg_res.expanded_order:
            if cell not in seen_expanded:
                seen_expanded.add(cell)
                expanded_order.append(cell)

        if not leg_res.success or not leg_res.path:
            return SearchResult(
                algorithm=algo_name,
                success=False,
                path=tuple(full_path),
                states_path=tuple(full_states),
                expanded_order=tuple(expanded_order),
                total_cost=0,
                path_length=max(0, len(full_path) - 1),
                nodes_expanded=nodes_expanded,
                nodes_generated=nodes_generated,
                runtime_ms=runtime_ms,
                peak_memory_kb=peak_memory_kb,
                budget_used=budget_used,
                failure_reason=leg_res.failure_reason or f"Leg to {target_stop} failed.",
            )

        total_cost += leg_res.total_cost
        budget_used += leg_res.budget_used
        for st in leg_res.states_path[1:]:
            cell = (st.row, st.col)
            if cell in stop_to_bit:
                delivered_mask |= 1 << stop_to_bit[cell]
            full_path.append(cell)
            full_states.append(
                DeliveryState(st.row, st.col, delivered_mask, st.budget_left)
            )
            cur_pos = cell
            cur_budget = st.budget_left

    return SearchResult(
        algorithm=algo_name,
        success=True,
        path=tuple(full_path),
        states_path=tuple(full_states),
        expanded_order=tuple(expanded_order),
        total_cost=total_cost,
        path_length=max(0, len(full_path) - 1),
        nodes_expanded=nodes_expanded,
        nodes_generated=nodes_generated,
        runtime_ms=runtime_ms,
        peak_memory_kb=peak_memory_kb,
        budget_used=budget_used,
        failure_reason=None,
    )


def run_plan_route(
    instance: Instance,
    args: dict[str, Any],
    artifacts: ToolExecutionArtifacts | None = None,
) -> dict[str, Any]:
    """Execute ``plan_route`` against Part B planners and return structured route telemetry."""
    resolved_stops = _resolve_stops_flexible(args.get("stops"), instance)
    if not resolved_stops:
        raise ValueError("stops cannot be empty.")

    algorithm = str(args.get("algorithm", "A*"))
    heuristic = str(args.get("heuristic", "h_dakiya"))
    wa_weight = float(args.get("wa_weight", 1.5))
    dls_depth_limit = int(args.get("dls_depth_limit", 25))
    strict_order = bool(args.get("strict_order", False))
    avoid_terrains = list(args.get("avoid_terrains") or [])
    toll_budget = args.get("toll_budget")
    tolls_enabled = args.get("tolls_enabled")
    third_twist_enabled = args.get("third_twist_enabled")

    constrained = build_constrained_instance(
        instance,
        stops_override=resolved_stops,
        avoid_terrains=avoid_terrains,
        toll_budget_override=toll_budget,
        tolls_enabled=tolls_enabled,
        third_twist_enabled=third_twist_enabled,
    )

    if strict_order and len(resolved_stops) > 1:
        res = _solve_strict_order(
            constrained,
            resolved_stops,
            algorithm=algorithm,
            heuristic=heuristic,
            wa_weight=wa_weight,
            dls_depth_limit=dls_depth_limit,
        )
    else:
        problem = DeliverySearchProblem(constrained)
        res = _solve_single_problem(
            problem,
            algorithm=algorithm,
            heuristic=heuristic,
            wa_weight=wa_weight,
            dls_depth_limit=dls_depth_limit,
        )

    tolls_crossed = [
        {"cell": list(cell), "fee": int(constrained.toll_gates[cell])}
        for cell in res.path
        if cell in constrained.toll_gates
    ]
    jammer_cells_crossed = [
        list(cell)
        for cell in res.path
        if is_in_jammer_zone(
            cell,
            constrained.jammer_towers,
            jammer_radius=constrained.jammer_radius,
        )
    ]

    if artifacts is not None:
        artifacts.last_search_result = res
        artifacts.last_effective_instance = constrained
        artifacts.effective_tolls_enabled = bool(constrained.toll_gates)
        artifacts.effective_third_twist_enabled = bool(constrained.jammer_towers)

    summary = {
        "tool": "plan_route",
        "success": res.success,
        "algorithm": res.algorithm,
        "heuristic": normalize_heuristic(heuristic) or heuristic,
        "strict_order": strict_order,
        "stops_planned": [list(s) for s in resolved_stops],
        "avoid_terrains": avoid_terrains,
        "toll_budget": constrained.toll_budget,
        "budget_used": res.budget_used,
        "total_cost": res.total_cost,
        "path_length": res.path_length,
        "nodes_expanded": res.nodes_expanded,
        "nodes_generated": res.nodes_generated,
        "runtime_ms": round(res.runtime_ms, 3),
        "tolls_crossed_count": len(tolls_crossed),
        "jammer_cells_crossed_count": len(jammer_cells_crossed),
        "path_preview": [list(c) for c in res.path[:12]],
        "failure_reason": res.failure_reason,
    }
    if artifacts is not None:
        artifacts.tool_calls.append(summary)
    return summary


def run_simulate(
    instance: Instance,
    args: dict[str, Any],
    artifacts: ToolExecutionArtifacts | None = None,
) -> dict[str, Any]:
    """Execute ``simulate`` using ``StochasticSimulator`` under requested twists/rivals."""
    resolved_stops = _resolve_stops_flexible(args.get("stops"), instance)
    if not resolved_stops:
        raise ValueError("stops cannot be empty.")

    algorithm = str(args.get("algorithm", "A*"))
    heuristic = str(args.get("heuristic", "h_dakiya"))
    wa_weight = float(args.get("wa_weight", 1.5))
    dls_depth_limit = int(args.get("dls_depth_limit", 25))
    strict_order = bool(args.get("strict_order", False))
    avoid_terrains = list(args.get("avoid_terrains") or [])
    toll_budget = args.get("toll_budget")
    slip_probability = args.get("slip_probability")
    wind_enabled = args.get("wind_enabled")
    tolls_enabled = args.get("tolls_enabled")
    third_twist_enabled = args.get("third_twist_enabled")
    enable_rival = bool(args.get("enable_rival", False))
    use_hybrid_policy = bool(args.get("use_hybrid_policy", False))
    max_steps = int(args.get("max_steps", 155))
    seed = int(args.get("seed", 42))
    explicit_route = args.get("route_cells")

    constrained = build_constrained_instance(
        instance,
        stops_override=resolved_stops,
        avoid_terrains=avoid_terrains,
        toll_budget_override=toll_budget,
        slip_probability=slip_probability,
        wind_enabled=wind_enabled,
        tolls_enabled=tolls_enabled,
        third_twist_enabled=third_twist_enabled,
    )

    if strict_order and len(resolved_stops) > 1:
        initial_plan = _solve_strict_order(
            constrained,
            resolved_stops,
            algorithm=algorithm,
            heuristic=heuristic,
            wa_weight=wa_weight,
            dls_depth_limit=dls_depth_limit,
        )
    else:
        problem = DeliverySearchProblem(constrained)
        initial_plan = _solve_single_problem(
            problem,
            algorithm=algorithm,
            heuristic=heuristic,
            wa_weight=wa_weight,
            dls_depth_limit=dls_depth_limit,
        )

    if explicit_route:
        route_tup = tuple((int(c[0]), int(c[1])) for c in explicit_route)
        initial_plan = replace(
            initial_plan,
            success=True,
            path=route_tup,
            path_length=max(0, len(route_tup) - 1),
        )

    def _custom_planner(inst: Instance, state: DeliveryState) -> SearchResult:
        if strict_order and len(resolved_stops) > 1:
            remaining = tuple(
                stop
                for idx, stop in enumerate(resolved_stops)
                if not (state.delivered_mask & (1 << idx))
            )
            if not remaining:
                remaining = (resolved_stops[-1],)
            step_inst = replace(
                inst,
                start=(state.row, state.col),
                delivery_stops=remaining,
                toll_budget=state.budget_left,
            )
            return _solve_strict_order(
                step_inst,
                remaining,
                algorithm=algorithm,
                heuristic=heuristic,
                wa_weight=wa_weight,
                dls_depth_limit=dls_depth_limit,
            )
        prob = DeliverySearchProblem(inst, initial_state=state)
        return _solve_single_problem(
            prob,
            algorithm=algorithm,
            heuristic=heuristic,
            wa_weight=wa_weight,
            dls_depth_limit=dls_depth_limit,
        )

    agent_policy = (
        make_hybrid_agent_policy(
            constrained,
            weights=BASELINE_EVAL_WEIGHTS,
        )
        if (enable_rival and use_hybrid_policy)
        else None
    )

    simulator = StochasticSimulator(
        constrained,
        planner_fn=_custom_planner,
        enable_rival=enable_rival,
        agent_policy=agent_policy,
        max_steps=max_steps,
    )
    sim_res = simulator.run(rng=seed, initial_plan=initial_plan)

    if sim_res.success and not sim_res.captured:
        outcome = "delivered_safely"
    elif sim_res.captured:
        outcome = "intercepted"
    else:
        outcome = "failed_or_timed_out"

    if artifacts is not None:
        artifacts.last_search_result = initial_plan
        artifacts.last_simulation_result = sim_res
        artifacts.last_effective_instance = constrained
        artifacts.effective_tolls_enabled = bool(constrained.toll_gates)
        artifacts.effective_wind_enabled = constrained.wind_probability > 0.0
        artifacts.effective_third_twist_enabled = bool(constrained.jammer_towers)

    summary = {
        "tool": "simulate",
        "outcome": outcome,
        "success": sim_res.success,
        "captured": sim_res.captured,
        "algorithm": initial_plan.algorithm,
        "strict_order": strict_order,
        "wind_enabled": constrained.wind_probability > 0.0,
        "wind_direction": list(constrained.wind_direction),
        "slip_probability": round(constrained.slip_probability, 3),
        "enable_rival": enable_rival,
        "steps_taken": sim_res.steps_taken,
        "total_cost": round(sim_res.total_cost, 2)
        if sim_res.total_cost != float("inf")
        else None,
        "slip_count": sim_res.slip_count,
        "wind_push_count": sim_res.wind_push_count,
        "replan_count": sim_res.replan_count,
        "tolls_paid": sim_res.tolls_paid,
        "budget_remaining": sim_res.budget_remaining,
        "jammer_steps": sim_res.jammer_steps,
        "delivered_stops": [list(s) for s in sim_res.delivered_stops],
        "failure_reason": sim_res.failure_reason,
    }
    if artifacts is not None:
        artifacts.tool_calls.append(summary)
    return summary


def run_inspect_tolls_and_jammers(
    instance: Instance,
    args: dict[str, Any],
    artifacts: ToolExecutionArtifacts | None = None,
) -> dict[str, Any]:
    """Execute custom twist tool ``inspect_tolls_and_jammers``."""
    resolved_stops = _resolve_stops_flexible(args.get("stops"), instance)
    toll_budget = args.get("toll_budget")
    tolls_enabled = args.get("tolls_enabled")
    wind_enabled = args.get("wind_enabled")
    third_twist_enabled = args.get("third_twist_enabled")
    route_cells = args.get("route_cells")
    include_all_gates = bool(args.get("include_all_gates", True))
    include_jammer_cells = bool(args.get("include_jammer_cells", True))

    constrained = build_constrained_instance(
        instance,
        stops_override=resolved_stops,
        toll_budget_override=toll_budget,
        tolls_enabled=tolls_enabled,
        wind_enabled=wind_enabled,
        third_twist_enabled=third_twist_enabled,
    )

    min_toll = minimum_toll_for_all_stops(
        constrained.grid,
        constrained.start,
        constrained.delivery_stops,
        constrained.toll_gates,
    )
    budget = int(constrained.toll_budget)
    margin = (budget - min_toll) if min_toll is not None else None

    gates_list = [
        {"cell": [r, c], "fee": int(fee)}
        for (r, c), fee in sorted(constrained.toll_gates.items())
    ]

    jammer_zone_cells: list[list[int]] = []
    if constrained.jammer_towers and constrained.jammer_radius > 0:
        for r in range(constrained.grid_size):
            for c in range(constrained.grid_size):
                if int(constrained.grid[r, c]) >= 0 and is_in_jammer_zone(
                    (r, c),
                    constrained.jammer_towers,
                    jammer_radius=constrained.jammer_radius,
                ):
                    jammer_zone_cells.append([r, c])

    route_analysis: dict[str, Any] | None = None
    cells_to_check: list[tuple[int, int]] | None = None
    if route_cells:
        cells_to_check = [(int(c[0]), int(c[1])) for c in route_cells]
    elif resolved_stops:
        prob = DeliverySearchProblem(constrained)
        plan = solve_informed(prob, "A*", heuristic="h_dakiya", track_memory=False)
        if plan.success:
            cells_to_check = list(plan.path)

    if cells_to_check is not None:
        crossed_gates = [
            {"cell": list(cell), "fee": int(constrained.toll_gates[cell])}
            for cell in cells_to_check
            if cell in constrained.toll_gates
        ]
        jammed = [
            list(cell)
            for cell in cells_to_check
            if is_in_jammer_zone(
                cell,
                constrained.jammer_towers,
                jammer_radius=constrained.jammer_radius,
            )
        ]
        route_analysis = {
            "path_length": max(0, len(cells_to_check) - 1),
            "tolls_crossed": crossed_gates,
            "total_route_toll": sum(item["fee"] for item in crossed_gates),
            "jammer_zone_steps": len(jammed),
        }

    summary: dict[str, Any] = {
        "tool": "inspect_tolls_and_jammers",
        "tolls_enabled": bool(constrained.toll_gates),
        "toll_gate_count": len(gates_list),
        "toll_budget": budget,
        "minimum_required_toll": min_toll,
        "budget_feasible": (min_toll is not None and budget >= min_toll)
        if constrained.toll_gates
        else True,
        "budget_margin": margin,
        "toll_gates": gates_list if include_all_gates else gates_list[:8],
        "wind": {
            "enabled": constrained.wind_probability > 0.0,
            "direction": list(constrained.wind_direction),
            "probability": round(constrained.wind_probability, 3),
        },
        "jammers": {
            "enabled": bool(constrained.jammer_towers),
            "towers": [list(t) for t in constrained.jammer_towers],
            "fixed_radius": constrained.jammer_radius,
            "rival_radius": constrained.rival_jammer_radius,
            "shield_cost": constrained.jammer_shield_cost,
            "jammer_zone_cell_count": len(jammer_zone_cells),
            "jammer_zone_sample": jammer_zone_cells[:15] if include_jammer_cells else [],
        },
        "route_analysis": route_analysis,
    }
    if artifacts is not None:
        artifacts.last_inspection = summary
        artifacts.last_effective_instance = constrained
        artifacts.tool_calls.append(summary)
    return summary


def run_reschedule(
    instance: Instance,
    args: dict[str, Any],
    artifacts: ToolExecutionArtifacts | None = None,
    *,
    project_extension: ProjectExtension | None = None,
) -> dict[str, Any]:
    """Execute dynamic Control Tower CSP rescheduling under a disruption."""
    ext = project_extension if project_extension is not None else load_project_extension()
    slot = int(args.get("slot", 6))
    if not (0 <= slot < ext.horizon_slots):
        raise ValueError(f"Slot {slot} out of range 0..{ext.horizon_slots - 1}.")
    ev_type = str(args.get("event_type", "vehicle_breakdown")).strip()
    broken = {int(v) for v in (args.get("broken_vehicles") or [])}
    if ev_type == "vehicle_breakdown":
        tgt = int(args.get("target") if args.get("target") is not None else (args.get("vehicle_id") if args.get("vehicle_id") is not None else 1))
        if not (0 <= tgt < ext.fleet_size):
            raise ValueError(f"Vehicle ID {tgt} out of range 0..{ext.fleet_size - 1}.")
        broken.add(tgt)
    if args.get("reassign_to_vehicle") is not None:
        rv = int(args["reassign_to_vehicle"])
        if not (0 <= rv < ext.fleet_size) or rv in broken:
            raise ValueError(f"Invalid reassign_to_vehicle V{rv}; broken={sorted(broken)}, fleet_size={ext.fleet_size}.")
    slot_bays = {slot: max(1, int(args.get("target") or 1))} if ev_type == "depot_outage" else {}

    parcels = generate_daily_parcels(instance, ext)
    target_class = args.get("parcel_class")
    scoped_parcels = [
        p for p in parcels
        if p.window_end >= slot and (target_class is None or p.parcel_class == str(target_class).lower())
    ]
    if not scoped_parcels:
        scoped_parcels = [p for p in parcels if p.window_end >= slot]

    problem = FleetSchedulingProblem(
        instance,
        ext,
        scoped_parcels,
        blocked_vehicles=broken,
        slot_bay_overrides=slot_bays,
    )
    solve_res = solve_min_conflicts(problem, max_steps=1200, seed=int(args.get("seed", 42)))
    summary: dict[str, Any] = {
        "tool": "reschedule",
        "event_type": ev_type,
        "slot": slot,
        "broken_vehicles": sorted(broken),
        "parcels_rescheduled": len(scoped_parcels),
        "solved": bool(solve_res.solved),
        "runtime_ms": round(float(solve_res.runtime_ms), 2),
        "sample_assignments": {
            pid: {"vehicle_id": val[0], "slot": val[1]}
            for pid, val in list(solve_res.schedule.items())[:8]
        },
    }
    if artifacts is not None:
        artifacts.last_reschedule = summary
        artifacts.tool_calls.append(summary)
    return summary


def run_query_risk(
    instance: Instance,
    args: dict[str, Any],
    artifacts: ToolExecutionArtifacts | None = None,
    *,
    project_extension: ProjectExtension | None = None,
) -> dict[str, Any]:
    """Query the Task 3 Bayesian Network for exact/sampling risk & optional corridor summary."""
    ext = project_extension if project_extension is not None else load_project_extension()
    bn = build_delivery_risk_bn(instance, ext, num_runs=1500, alpha=1.0, seed=42)
    q_var = str(args.get("query_var", "delay")).strip()
    evidence = dict(args.get("evidence") or {})
    method = str(args.get("method", "exact")).strip().lower()
    if method == "rejection":
        rej_res = rejection_sampling(bn, q_var, evidence, num_samples=int(args.get("num_samples", 1000)), seed=42)
        dist = rej_res.probs
    else:
        dist = exact_query(bn, q_var, evidence)

    corridor = args.get("corridor")
    corridor_mean_p_delay: float | None = None
    if corridor is not None:
        p_delay_grid, _ = build_risk_multiplier_map(bn, instance, evidence=evidence, risk_lambda=ext.risk_lambda)
        n = instance.grid_size
        mid = n // 2
        corr_l = str(corridor).strip().lower()
        vals: list[float] = []
        for r in range(n):
            for c in range(n):
                if int(instance.grid[r, c]) < 0:
                    continue
                if (
                    (corr_l == "east" and c >= mid)
                    or (corr_l == "west" and c < mid)
                    or (corr_l == "north" and r < mid)
                    or (corr_l == "south" and r >= mid)
                    or (corr_l == "center" and n // 4 <= r <= 3 * n // 4 and n // 4 <= c <= 3 * n // 4)
                ):
                    vals.append(float(p_delay_grid[r, c]))
        corridor_mean_p_delay = round(sum(vals) / len(vals), 4) if vals else 0.0

    summary: dict[str, Any] = {
        "tool": "query_risk",
        "query_var": q_var,
        "evidence": evidence,
        "method": method,
        "distribution": {str(k): round(float(v), 4) for k, v in dist.items()},
        "corridor": corridor,
        "corridor_mean_p_delay": corridor_mean_p_delay,
    }
    if artifacts is not None:
        artifacts.last_risk_query = summary
        artifacts.tool_calls.append(summary)
    return summary


RAW_TOOL_EXECUTORS = {
    "plan_route": run_plan_route,
    "simulate": run_simulate,
    "inspect_tolls_and_jammers": run_inspect_tolls_and_jammers,
}
PROJECT_TOOL_EXECUTORS = {
    "plan_route": run_plan_route,
    "simulate": run_simulate,
    "reschedule": run_reschedule,
    "query_risk": run_query_risk,
}


def build_langchain_tools(mode: str = "oel") -> list[StructuredTool]:
    """Return LangChain ``StructuredTool`` definitions for OEL (3-tool) or Control Tower (4-tool)."""
    plan_tool = StructuredTool.from_function(
        func=lambda **kwargs: kwargs,
        name="plan_route",
        description=(
            "Plan a deterministic multi-stop delivery route on the Dakiya city grid using a Part B "
            "algorithm (BFS, UCS, DLS, IDS, Greedy, A*, Weighted A*). Supports custom stop order "
            f"(strict_order=True), avoid_terrains ({', '.join(TERRAINS)}), and custom toll_budget."
        ),
        args_schema=PlanRouteArgs,
    )
    sim_tool = StructuredTool.from_function(
        func=lambda **kwargs: kwargs,
        name="simulate",
        description=(
            "Run a closed-loop stochastic delivery simulation under slip uncertainty, wind drift, "
            "toll gates, jammer zones, and optional moving Interceptor rival."
        ),
        args_schema=SimulateArgs,
    )
    if mode == "control_tower":
        resched_tool = StructuredTool.from_function(
            func=lambda **kwargs: kwargs,
            name="reschedule",
            description=(
                "Dynamically reschedule fleet parcels across surviving vehicles and slots 0..9 "
                "after a disruption (vehicle_breakdown, depot_outage, rival_swarm, or manual_reassign)."
            ),
            args_schema=RescheduleArgs,
        )
        risk_tool = StructuredTool.from_function(
            func=lambda **kwargs: kwargs,
            name="query_risk",
            description=(
                "Query the 6-node Delivery Risk Bayesian Network (weather, rush_hour, roadworks, "
                "sensor_outage, congestion, delay) using exact VariableElimination or rejection sampling."
            ),
            args_schema=QueryRiskArgs,
        )
        return [plan_tool, sim_tool, resched_tool, risk_tool]

    inspect_tool = StructuredTool.from_function(
        func=lambda **kwargs: kwargs,
        name="inspect_tolls_and_jammers",
        description=(
            "Inspect active toll gates, minimum required toll vs toll_budget feasibility, wind vector, "
            "and fixed/rival Signal Jammer Tower zones (3rd custom twist), optionally analyzing a route."
        ),
        args_schema=InspectTollsAndJammersArgs,
    )
    return [plan_tool, sim_tool, inspect_tool]
