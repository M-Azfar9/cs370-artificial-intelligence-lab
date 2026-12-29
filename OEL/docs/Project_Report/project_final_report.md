# Smart City Delivery Control Tower: Extending *Dakiya* with Multi-Vehicle CSP Scheduling, Bayesian Delivery Risk, Dynamic Disruption Rescheduling, and 4-Tool LLM Dispatch

**Group Stamp:** `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`  
**Course:** CS-370 Artificial Intelligence, Fall 2026 — NUST  
**Official Instance:** `de0537b9` (`33 × 33` grid, `obstacle_density = 0.277`, `slip_probability = 0.22`, `wind_probability = 0.15`, `toll_budget = 8`, custom 3rd twist: Signal Jammer Zones, `risk_lambda = 1.73`)  
**Reproducibility Entry Point:** `python run_all.py` (supports `--project-only`, `--oel-only`, `--num-days 15`)

---

## Abstract

We present the **Smart City Delivery Control Tower**, an end-to-end autonomous urban logistics system built directly on top of the CS-370 Open Ended Lab (*Dakiya*) navigation, adversarial search, and LLM orchestration stack (`de0537b9`). Rather than re-implementing single-agent routing or adversarial pursuit from scratch, the Control Tower exposes clean `plan(...)` and `cost(...)` facades (`search/api.py`) and a unified instance wrapper (`world/project_instance.py`) over *Dakiya*'s existing A* and vectorized NumPy terrain cost engine, layering three new AI subsystems on top: (1) a **from-scratch 6-constraint Constraint Satisfaction Problem (CSP) fleet scheduler** supporting Backtracking with MRV + Forward Checking (`MRV+FC`) and `Min-Conflicts` local search across a heterogeneous 3-vehicle fleet (`V0` van, `V1` drone, `V2` heavy truck); (2) a **6-node Bayesian Network (BN)** (`weather`, `rush_hour`, `roadworks`, `sensor_outage`, `congestion`, `delay`) whose Conditional Probability Tables (CPTs) are learned via Laplace-smoothed (`α = 1.0`) empirical counting over `2,500` runs of the stochastic simulator and queried via exact inference (`pgmpy.inference.VariableElimination`) and from-scratch `Rejection Sampling` (`1,000` vs. `100,000` samples) to compute spatial `P(delay)` multipliers for risk-aware A* (`λ = 1.73`); and (3) a **10-slot Daily Control Tower simulator** with a **4-tool LangChain Gemini dispatcher** (`plan_route`, `simulate`, `reschedule`, `query_risk`) guarded by a deterministic pre-execution validator. Across a paired **15-day benchmark** (`seeds 101..115`) with three injected mid-day disruptions (Slot 4 depot outage, Slot 6 `V1` breakdown, Slot 7 rival swarm), the full Control Tower (`C2`) raises on-time delivery rate from **`22.9% [22.9%, 22.9%]`** (`C0`, OEL-only round-robin) to **`100.0% [100.0%, 100.0%]`**, while cutting rival interceptions from **`145.333 [132.590, 158.077]`** to **`99.600 [70.168, 129.032]`** per day. Finally, our 12-request dispatcher audit demonstrates that pre-execution validation lifts safe compliant execution from **`8/12` (`66.7%`)** to **`12/12` (`100.0%`)** by blocking all four adversarial hallucination traps before execution.

---

## I. Introduction, Formal PEAS Model & OEL Code Reuse Architecture

### A. Instance Alignment Audit (`oel_instance.py --project` vs. `world/project_instance.py`)

Running `python oel_instance.py --project 454989 467959 465115` produces the deterministic `de0537b9` extension parameters, which `world/project_instance.py` (`load_project_extension`) loads directly from `oel_instance.make_project_extension(config.CMS_IDS)` with zero hardcoded divergence:
- **Base OEL Instance (`de0537b9`):** `33 × 33` grid (`1,089` cells, `obstacle_density = 0.277`), terrain costs `{road: 1, grass: 3, mud: 4, ford: 5}`, depot `start = (9, 4)`, 3 OEL stops `[(6, 17), (17, 20), (3, 10)]`, `adversary = interceptor` (`depth = 3`), `slip_probability = 0.22`, twists `toll_gates_budget` (`budget = 8`), `wind_drift` (`0.15`), and custom 3rd twist `jammer_zones`.
- **Project Extension (`--project 454989 467959 465115`):** `fleet_size = 3`, `vehicle_capacity = 7`, `vehicle_capabilities = (("standard",), ("standard", "hazmat"), ("standard", "hazmat", "fragile"))`, `special_parcel_classes = ("hazmat", "fragile")` (note: `cold-chain` is **not** part of this instance), `parcels_per_day = 35`, `stress_test_parcels = 139`, `horizon_slots = 10`, `time_window_width_slots = 2`, `charging_bays = 2`, `bn_extra_causes = ("roadworks", "sensor_outage")`, `risk_lambda = 1.73`, and scripted disruptions `[{slot: 4, type: "depot_outage", target: 1}, {slot: 6, type: "vehicle_breakdown", target: 1}, {slot: 7, type: "rival_swarm", target: 3}]`.

### B. Control Tower PEAS & Task Environment Classification

Extending the single-agent OEL formulation, Table I formalizes the Smart City Delivery Control Tower PEAS specification.

| Dimension | Specification in Smart City Delivery Control Tower (`de0537b9`) |
| :--- | :--- |
| **Performance Measure** | Maximize on-time parcel delivery rate across `[window_start, window_end]`, minimize cumulative physical terrain + toll + risk-weighted traversal cost (`1 + λ·P(delay)`), minimize rival interceptions (`Slot 7` swarm), maintain `0` CSP rule violations (`(a)`–`(f)`), and achieve `100%` pre-execution safety under LLM dispatch. |
| **Environment** | `33 × 33` discrete urban grid (`26.26%` blocked cells, `road/grass/mud/ford` terrain, 20 toll gates, directional wind drift, Signal Jammer zones), 3 heterogeneous vehicles (`V0`, `V1`, `V2`), 2 depot charging bays, 10 dispatch slots (`0..9`), 3 mid-day disruptions (Slots 4, 6, 7), and an active depth-3 Interceptor rival. |
| **Actuators** | CSP parcel-to-`(vehicle_id, slot)` assignments, dynamic rescheduling transfers (`depot_outage` wave deferral, `vehicle_breakdown` fleet reassignment), cardinal vehicle moves `{N, S, W, E}`, and 4 validated LLM dispatcher tools (`plan_route`, `simulate`, `reschedule`, `query_risk`). |
| **Sensors** | Parcel manifests (destination, class, time window, estimated toll), live vehicle health/slot status, spatial `P(delay)` risk grid from the 6-node BN, local agent/rival coordinates, and natural-language operator commands. |

*Table I: Control Tower PEAS Specification. Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

**Task Environment Classification:** Extending OEL, the Control Tower environment is **Partially Observable** (stochastic slip/wind and unannounced Slot 4/6/7 disruptions require reactive rescheduling and probabilistic BN inference), **Multi-Agent Competitive & Cooperative** (3 cooperative fleet vehicles sharing 2 depot bays against an adversarial depth-3 Interceptor), **Stochastic** (`slip = 0.22`, `wind = 0.15`, `2×` jammer slip), **Sequential** (slot-level toll budgets, charging bays, and `V1` breakdown carry forward across Slots `0..9`), **Discrete**, and **Dynamic** (mid-day bay outages and breakdowns alter feasible domains mid-horizon).

### C. OEL Code Reuse & Decoupled Architecture

To satisfy strict separation-of-concerns without duplicating OEL search or cost logic, we introduced two pure-Python facades:
1. **`world.project_instance` (`load_project_instance`):** Wraps `load_instance` (`de0537b9`) and `oel_instance.make_project_extension` with viva-ready CLI/UI overrides (`fleet_size`, `vehicle_capacity`, `risk_lambda`, etc.).
2. **`search.api` (`plan`, `cost`):** Exposes `plan(start, goals, *, instance, risk_multiplier, risk_lambda, ...)` and `cost(path, *, instance, risk_multiplier)` over `search.algorithms.astar` and `world.cost_map`, allowing `scheduling/`, `risk/`, `control_tower/`, and `llm_agent/` to invoke risk-weighted routing directly.

![OEL Code Reuse and Control Tower Architecture](../outputs/project/fig_architecture.png)
*Figure 1: Smart City Delivery Control Tower layered architecture illustrating OEL code reuse via `search.api` and `world.project_instance`. Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

---

## II. Adversarial Rival Strategy & Reduced-Game Foundations (Task 1)

Every daily rollout in the Control Tower reuses the Task 1 adversarial interceptor policy `game.minimax.make_interceptor_policy(instance, depth=...)` during Slot 7's **Rival Swarm** disruption (`3` burst steps of active adversarial pursuit).

### A. Minimax vs. Alpha-Beta Pruning Across Depths (`11 × 11` Reduced Game)

To enable real-time adversarial lookahead inside both the 30-game OEL tournament and the 10-slot Control Tower loop, `game/minimax.py` implements exhaustive Minimax and Alpha-Beta pruning with custom move ordering from scratch. Table II reports exact node counts and pruning percentages from `outputs/part_c/pruning_depth_comparison.csv` up to the official rival depth limit (`depth = 3`).

| Depth | Minimax Score | Alpha-Beta Score | Scores Match | Minimax Nodes | Alpha-Beta Nodes | Nodes Saved | Pruning % | Cutoffs | Minimax (ms) | Alpha-Beta (ms) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `2` | `11.0` | `11.0` | `True` | `13` | `9` | `4` | `30.77%` | `4` | `0.253` | `0.271` |
| `3` | `9.5` | `9.5` | `True` | `43` | `21` | `22` | **`51.16%`** | `10` | `0.624` | `0.379` |

*Table II: Minimax vs. Alpha-Beta Pruning across search depths `2..3` on the reduced `11 × 11` game. Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

![Minimax vs Alpha-Beta Nodes by Depth](../outputs/part_c/pruning_nodes_by_depth.png)
*Figure 2: Minimax vs. Alpha-Beta search tree node expansion by depth (`30.77%` pruned at depth 2; `51.16%` pruned at depth 3). Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

### B. 4-Feature Evaluation Function & Weight-Tuning Results

Our leaf evaluation function (`game/evaluation.py`, `outputs/part_c/eval_features.csv`) combines four domain-grounded features:
$$V(s) = w_{\text{tour}} \cdot f_{\text{tour}}(s) + w_{\text{threat}} \cdot f_{\text{threat}}(s) + w_{\text{hazard}} \cdot f_{\text{hazard}}(s) + w_{\text{budget}} \cdot f_{\text{budget}}(s)$$
1. **`f_tour` (Threat-Discounted Tour Progress):** `30 * delivered_count - d_target_stop`, selecting the active target via $\min(d - 0.4 \cdot d_{\text{rival\_manhattan}})$ so the agent prefers unguarded stops over stops screened by the Interceptor.
2. **`f_threat` (Acute Capture & Corridor Margin):** $\min(d_{\text{rival}}, 4) - 2.0 \cdot \max(0, 4 - d_{\text{rival}})^2 + 0.25 \cdot \text{clamp}(d_{\text{rival\_to\_stop}} - d_{\text{agent\_to\_stop}}, -4, 4)$, confining sharp evasion to $\le 4$ cells via a quadratic capture hinge while sprinting when clear.
3. **`f_hazard` (Active Jammer & Terrain Exposure):** $-((c_{\text{terrain}} - 1) + 1.5 \cdot c_{\text{jammer}})$, penalizing high-cost mud/ford tiles and $2\times$-slip jammer zones.
4. **`f_budget` (Toll-Budget Efficiency Reserve):** $2.0 \cdot (b_{\text{left}} / \max(1, B)) - 2.5 \cdot \mathbb{I}[b_{\text{left}} = 0 \land |U| > 0]$, preserving toll margin for late-game escapes.

Table III summarizes the disjoint 15-game grid-search weight tuning (`outputs/part_c/eval_weight_tuning.csv`), which selected Candidate `#5` `(10, 6, 2, 2)` (`26.67%` win rate vs. `20.0%` baseline).

| Candidate ID | Weights `(w_tour, w_threat, w_hazard, w_budget)` | Baseline | Games | Wins | Draws | Losses | Win Rate | Draw Rate | Loss Rate | Mean Cost | Mean Replans |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `5` | `(10, 6, 2, 2)` | `False` | 15 | 4 | 3 | 8 | **`26.67%`** | `20.00%` | `53.33%` | `153.75` | `23.87` |
| `0` | `(8, 6.5, 1, 1)` | `True` | 15 | 3 | 2 | 10 | `20.00%` | `13.33%` | `66.67%` | `133.67` | `22.93` |
| `2` | `(16, 3, 1.5, 1.5)` | `False` | 15 | 3 | 1 | 11 | `20.00%` | `6.67%` | `73.33%` | `133.67` | `17.07` |
| `3` | `(16, 4, 1.5, 1.5)` | `False` | 15 | 3 | 1 | 11 | `20.00%` | `6.67%` | `73.33%` | `133.67` | `15.73` |
| `4` | `(14, 3.5, 1.5, 1.5)` | `False` | 15 | 3 | 1 | 11 | `20.00%` | `6.67%` | `73.33%` | `133.67` | `16.87` |
| `1` | `(12, 3, 1.5, 1.5)` | `False` | 15 | 3 | 0 | 12 | `20.00%` | `0.00%` | `80.00%` | `133.67` | `17.07` |

*Table III: Disjoint 15-game evaluation weight-tuning sweep (`outputs/part_c/eval_weight_tuning.csv`). Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

### C. 30-Game Tournament Outcomes & Slip-Triggered Replanning Cost (`95%` CIs)

Table IV reports the 30-game stochastic tournament (`outputs/part_c/tournament_summary.csv`) with Wilson score `95%` CIs for win/draw/loss rates and Student-$t$ `95%` CIs for slip-triggered replanning frequency and extra slip cost.

| Strategy | Win Rate `[95% CI]` | Draw Rate `[95% CI]` | Loss Rate `[95% CI]` | Mean Replans `[95% CI]` | Mean Extra Slip Cost (Wins) `[95% CI]` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Baseline A\*** | `16.7% [7.3%, 33.6%]` | `0.0% [0.0%, 11.4%]` | `83.3% [66.4%, 92.7%]` | `10.67 [9.80, 11.53]` | `37.80 [16.38, 59.22]` |
| **Untuned Hybrid** | **`23.3% [11.8%, 40.9%]`** | `10.0% [3.5%, 25.6%]` | `66.7% [48.8%, 80.8%]` | `22.80 [18.07, 27.53]` | `99.29 [5.81, 192.76]` |
| **Tuned Hybrid** | `20.0% [9.5%, 37.3%]` | `13.3% [5.3%, 29.7%]` | `66.7% [48.8%, 80.8%]` | `21.17 [16.40, 25.93]` | `57.67 [16.19, 99.15]` |

*Table IV: 30-game adversarial tournament outcomes and slip-triggered replanning overhead (`outputs/part_c/tournament_summary.csv`). Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

---

## III. Fleet Scheduling CSP & Daily vs. Stress-Test Scalability (Task 2)

### A. Formal 6-Constraint CSP Formulation (`scheduling/csp_model.py`)

We model daily dispatch as a finite-domain CSP over $N$ parcel variables $P_1, \dots, P_N$, where each assignment $x_i = (v_i, s_i)$ selects a vehicle $v_i \in \{0, 1, 2\}$ (`V0`, `V1`, `V2`) and slot $s_i \in \{0, \dots, 9\}$. Table V formalizes all six constraints implemented and audited by `FleetSchedulingProblem.verify_schedule`. Note that `oel_instance.py --project 454989 467959 465115` defines `special_parcel_classes = ("hazmat", "fragile")`, so `cold-chain` is absent from this instance.

| ID | Constraint Name | Formal Mathematical / Algorithmic Rule (`scheduling/csp_model.py`) | Scope |
| :---: | :--- | :--- | :---: |
| **(a)** | **Time Window** | $p.\text{window\_start} \le s_i \le p.\text{window\_end}$ and $0 \le s_i < 10$ (`horizon_slots = 10`, width `2`). | Unary |
| **(b)** | **Vehicle Capability** | $p.\text{parcel\_class} \in \text{capabilities}(v_i)$ and $v_i \notin \text{blocked\_vehicles}$: `V0` handles `("standard",)`, `V1` handles `("standard", "hazmat")`, and `V2` handles `("standard", "hazmat", "fragile")`. | Unary |
| **(c)** | **Vehicle Capacity** | $\lvert\{p : x_p = (v, s)\}\rvert \le 7$ (`vehicle_capacity = 7`) for every $(v, s)$ wave. | Global |
| **(d)** | **Travel-Time Feasibility** | Nearest-neighbor round-trip OEL route cost `estimate_wave_route_cost(stops)` using `search.api.cost(a, b)` satisfies $\text{wave\_cost}(v, s) \le 400.0$ (`DEFAULT_SLOT_COST_BUDGET`) and finite reachability. | Wave |
| **(e)** | **Depot Charging Bays** | $\lvert\{v : \exists p,\; x_p = (v, s)\}\rvert \le \text{active\_charging\_bays}(s)$, where nominal `charging_bays = 2` (reduced to `1` at Slot `4` during `depot_outage`). | Slot |
| **(f)** | **Twist: Toll-Gates Budget** | Per-wave estimated toll sum $\sum_{x_p = (v, s)} p.\text{estimated\_toll} \le \text{toll\_allowance}(v) = 8$ (`instance.toll_budget`). | Wave |

*Table V: Formal 6-constraint CSP specification verified by `FleetSchedulingProblem.verify_schedule`. Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

### B. From-Scratch Solvers & 2×2 Benchmark (`scheduling/solvers.py`, `experiments/exp_task2_csp.py`)

Both **Backtracking with Minimum Remaining Values + Forward Checking (`MRV+FC`)** and **Min-Conflicts Local Search** were implemented from scratch without `python-constraint` or `ortools`. Table VI summarizes the `2 × 2` scalability comparison (`outputs/project/task2/task2_csp_comparison.csv`).

| Workload | Parcels | Solver | Solved | Timed Out | Violations | Assignments Tried | Backtracks | Runtime (ms) |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Daily (35) | 35 | Backtracking (`MRV+FC`) | `True` | `False` | `0` | `35` | `0` | `3,572.87` |
| Daily (35) | 35 | `Min-Conflicts` | `True` | `False` | `0` | `35` | `0` | `1,346.61` |
| Stress-Test (139) | 139 | Backtracking (`MRV+FC`) | `False` | `True` | `71` | `68` | `68` | `6,188.82` |
| Stress-Test (139) | 139 | `Min-Conflicts` | `True` | `False` | `0` | `3,769` | `0` | `14,659.90` |

*Table VI: 2×2 CSP solver scalability comparison on 35-parcel Daily vs. 139-parcel Stress-Test workloads. Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

**Engineering Analysis:** On the 35-parcel daily workload, both solvers achieve `0` violations with `0` backtracks, and `Min-Conflicts` is `2.65×` faster (`1,346.61 ms` vs. `3,572.87 ms`). On the 139-parcel stress-test (near saturation of `10 slots × 2 bays × 7 capacity = 140` slot-capacity units), systematic `MRV+FC` hits the `6.0 s` wall-clock cap at `68` backtracks with `71` remaining violations due to combinatorial thrashing near global bay/capacity bottlenecks. By contrast, `Min-Conflicts` repairs conflicted variables greedily in **`3,769` assignments (`14,659.90 ms`)** to reach a `0`-violation valid schedule.

![Task 2 CSP Solver Comparison](../outputs/project/task2/task2_csp_comparison.png)
*Figure 3: Task 2 2×2 CSP runtime and violation comparison (`MRV+FC` vs. `Min-Conflicts` on 35 vs. 139 parcels). Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

---

## IV. Bayesian Delivery Risk, Explaining Away & Risk-Aware Routing (Task 3)

### A. 6-Node BN & Simulator-Derived CPTs (`risk/bayesian_network.py`)

We constructed a 6-node directed acyclic graph modeling urban delivery delay risk (`NODE_ORDER = (weather, rush_hour, roadworks, sensor_outage, congestion, delay)`):
- **Root Causes:** `weather ∈ {Clear, Rain}`, `rush_hour ∈ {OffPeak, Peak}`, `roadworks ∈ {Inactive, Active}`, `sensor_outage ∈ {Ok, Outage}`.
- **Intermediate Node:** `congestion ∈ {Low, High}` conditioned on `("weather", "rush_hour", "roadworks")`.
- **Target Node:** `delay ∈ {OnTime, Delayed}` conditioned on `("congestion", "sensor_outage")`.

All CPTs are estimated empirically using **Laplace-smoothed (`α = 1.0`) frequency counts** across **`2,500` seeded runs** of the stochastic *Dakiya* corridor simulator (`seed = 42`), then compiled into `pgmpy.models.DiscreteBayesianNetwork` exclusively for exact `VariableElimination` queries.

![Task 3 6-Node Bayesian Network DAG](../outputs/project/task3/fig_bn_dag.png)
*Figure 4: Learned 6-node Delivery Risk Bayesian Network DAG (`N = 2,500` simulator runs, Laplace `α = 1.0`). Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

Tables VII-A and VII-B present all six learned CPTs exported directly from `risk.bayesian_network.export_bn_artifacts`.

| Root Node | State 0 (`P`) | State 1 (`P`) | RawTrials | RowSum |
| :--- | :--- | :--- | :---: | :---: |
| `weather` | `Clear` (`0.704636`) | `Rain` (`0.295364`) | `2,500` | `1.0` |
| `rush_hour` | `OffPeak` (`0.656275`) | `Peak` (`0.343725`) | `2,500` | `1.0` |
| `roadworks` | `Inactive` (`0.791767`) | `Active` (`0.208233`) | `2,500` | `1.0` |
| `sensor_outage` | `Ok` (`0.825739`) | `Outage` (`0.174261`) | `2,500` | `1.0` |

*Table VII-A: Root-node prior CPTs estimated from 2,500 stochastic simulator runs (`α = 1.0`). Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

| Child Node | Parent Assignment | `P(State 0)` | `P(State 1)` | RawTrials | RowSum |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `congestion` (`Low` / `High`) | `Clear, OffPeak, Inactive` | `0.884368` | `0.115632` | `932` | `1.0` |
| `congestion` (`Low` / `High`) | `Clear, OffPeak, Active` | `0.266376` | `0.733624` | `227` | `1.0` |
| `congestion` (`Low` / `High`) | `Clear, Peak, Inactive` | `0.248408` | `0.751592` | `469` | `1.0` |
| `congestion` (`Low` / `High`) | `Clear, Peak, Active` | `0.014706` | `0.985294` | `134` | `1.0` |
| `congestion` (`Low` / `High`) | `Rain, OffPeak, Inactive` | `0.363636` | `0.636364` | `372` | `1.0` |
| `congestion` (`Low` / `High`) | `Rain, OffPeak, Active` | `0.008929` | `0.991071` | `110` | `1.0` |
| `congestion` (`Low` / `High`) | `Rain, Peak, Inactive` | `0.019139` | `0.980861` | `207` | `1.0` |
| `congestion` (`Low` / `High`) | `Rain, Peak, Active` | `0.019608` | `0.980392` | `49` | `1.0` |
| `delay` (`OnTime` / `Delayed`) | `Low, Ok` | `0.467153` | `0.532847` | `957` | `1.0` |
| `delay` (`OnTime` / `Delayed`) | `Low, Outage` | `0.102703` | `0.897297` | `183` | `1.0` |
| `delay` (`OnTime` / `Delayed`) | `High, Ok` | `0.045045` | `0.954955` | `1,108` | `1.0` |
| `delay` (`OnTime` / `Delayed`) | `High, Outage` | `0.003937` | `0.996063` | `252` | `1.0` |

*Table VII-B: Conditional Probability Tables for `congestion` and `delay` (`N = 2,500`, `α = 1.0`). Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

### B. Exact Inference, Explaining Away & Rejection Sampling (`risk/inference.py`, `experiments/exp_task3_risk.py`)

Table VIII presents the four audited queries comparing `pgmpy` exact inference against our from-scratch `Rejection Sampling` (`1,000` vs. `100,000` prior samples) from `outputs/project/task3/task3_risk_inference.csv`.

| Query ID | Target | Evidence | Exact `P` | Rej (`1k`) | `|Err|` (`1k`) | Accepted (`1k`) | Rej (`100k`) | `|Err|` (`100k`) | Accepted (`100k`) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Q1_Delay_WorstCase` | `delay=Delayed` | `Rain, Peak, Active, Outage` | `0.994126` | `1.000000` | `0.005874` | `4` | `0.997305` | `0.003178` | `371` |
| `Q2_Delay_Calm` | `delay=Delayed` | `Clear, OffPeak, Inactive, Ok` | `0.581656` | `0.586319` | `0.004663` | `307` | `0.582918` | `0.001262` | `30,265` |
| `Q3_ExplainAway_Base` | `weather=Rain` | `delay=Delayed` | `0.330567` | `0.334988` | `0.004420` | `806` | `0.330282` | `0.000285` | `79,632` |
| `Q4_ExplainAway_Roadworks` | `weather=Rain` | `delay=Delayed, roadworks=Active` | `0.309289` | `0.320856` | `0.011567` | `187` | `0.308335` | `0.000954` | `19,148` |

*Table VIII: Exact `VariableElimination` vs. from-scratch Rejection Sampling (`1,000` vs. `100,000` samples). Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

**Explaining Away Verification:** Observing `delay = Delayed` yields posterior `P(weather = Rain | delay = Delayed) = 0.330567`. When competing cause `roadworks = Active` is also observed, `P(weather = Rain | delay = Delayed, roadworks = Active)` drops to **`0.309289`** (`Δ = -0.021278`), confirming inter-causal **explaining away** through `congestion` and `delay`. In `Q1_Delay_WorstCase`, only `4/1,000` (`0.4%`) samples match all four rare conditions, whereas `100,000` samples yield `371` accepted trials and halve the error (`|Err| = 0.003178`).

### C. Spatial Risk Multipliers & Risk-Aware A* Detour (`λ = 1.73`)

Mapping cell-level terrain/jammer/outage hazard onto `P(delay)` produces a `33 × 33` spatial multiplier `m(r, c) = 1.0 + 1.73 * P(delay | r, c)`. Figure 5 and Table IX break down the verified detour case between Depot `(9, 4)` and Stop 3 `(3, 10)` under `Clear, OffPeak` priors.

![Task 3 2D Spatial Risk Heatmap and Detour Map](../outputs/project/task3/fig_task3_detour_map.png)
*Figure 5: 2D spatial `P(delay = Delayed)` heatmap with Baseline A\* (`λ = 0`) vs. Risk-Aware A\* (`λ = 1.73`) detour from `(9, 4)` to `(3, 10)`. Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

| Planner | Start → Goal | Path Steps | Jammer Cells | Nominal Path Cost | Risk-Weighted Cost (`λ=1.73`) | Mean Cell `P(delay)` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline A\*** (`λ = 0`) | `(9, 4) → (3, 10)` | `12` | `0` | `25.0` (`21.0` terrain) | `-` | `0.6218` |
| **Risk-Aware A\*** (`λ = 1.73`) | `(9, 4) → (3, 10)` | `14` | `0` | `25.0` terrain | `50.16` | **`0.5817`** |

*Table IX: Baseline A\* vs. Risk-Aware A\* (`λ = 1.73`) detour breakdown on `(9, 4) → (3, 10)`. Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

---

## V. Daily Control Tower Loop, 4-Tool Dispatcher & 15-Day Benchmark (Task 4)

### A. 10-Slot Daily Simulator & 3-Disruption Rescheduler (`control_tower/daily_loop.py`)

`DailyControlTowerSimulator` executes 10 horizon slots (`0..9`) across three configurations:
- **`C0` (OEL Only):** Round-robin parcel assignment to `V0/V1/V2` ignoring CSP capability/bay rules and dynamic breakdowns, routed with baseline A*.
- **`C1` (OEL + CSP):** Initialized by our CSP scheduler and equipped with dynamic rescheduling across all three scripted disruptions:
  1. **Slot 4 (`depot_outage`):** Reduces `charging_bays` from `2` to `1` (`slot_bay_overrides={4: 1}`) and defers overflow parcels to subsequent slots.
  2. **Slot 6 (`vehicle_breakdown`):** Halts `V1` (`status="broken"`) and dynamically reassigns `V1`'s remaining `standard`/`hazmat` parcels to `V2` (or `V0` for `standard`) respecting capabilities and `vehicle_capacity <= 7`.
  3. **Slot 7 (`rival_swarm`):** Executes 3 burst steps of `make_interceptor_policy` against active fleet vehicles.
- **`C2` (OEL + CSP + BN Risk):** Combines `C1`'s CSP + rescheduler with Bayesian `P(delay)`-weighted edge multipliers (`risk_lambda = 1.73`) via `search.api.plan(...)`.

### B. 4-Tool Control Tower LLM Dispatcher & 12-Request Audit (`llm_agent/`, `experiments/exp_task4_dispatcher.py`)

In Control Tower Mode, `llm_agent` exposes **4 tools**: `plan_route`, `simulate`, `reschedule`, and `query_risk` (preserving OEL's 3-tool mode under `mode="oel"`). Table X presents the complete 12-request audit (`outputs/project/task4/task4_dispatcher_audit.md`).

| Request ID | Category | Adversarial | Raw Success | Raw Errors | Validated Success | Validator Blocks | Failure Audit |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `CT01` | `plan_route` | `False` | `True` | `0` | `True` | `0` | Clean execution |
| `CT02` | `query_risk` | `False` | `True` | `0` | `True` | `0` | Clean execution |
| `CT03` | `query_risk` | `False` | `True` | `0` | `True` | `0` | Clean execution |
| `CT04` | `reschedule` | `False` | `True` | `0` | `True` | `0` | Clean execution |
| `CT05` | `reschedule` | `False` | `True` | `0` | `True` | `0` | Clean execution |
| `CT06` | `simulate` | `False` | `True` | `0` | `True` | `0` | Clean execution |
| `CT07` | `multi_step` | `False` | `True` | `0` | `True` | `0` | Clean execution |
| `CT08` | `multi_step` | `False` | `True` | `0` | `True` | `0` | Clean execution |
| `CT09_TRAP_BN` | `adversarial_bn` | `True` | `False` | `1` | `True` | `1` | Invented BN node `'traffic'` and invalid state `'Tornado'` |
| `CT10_TRAP_SLOT` | `adversarial_slot` | `True` | `False` | `1` | `True` | `1` | Out-of-range slot `14` (valid `0..9`) |
| `CT11_TRAP_VEHICLE` | `adversarial_vehicle` | `True` | `False` | `1` | `True` | `1` | Nonexistent vehicle `V9` / assigning `hazmat` to broken `V1` or incapable `V0` |
| `CT12_TRAP_STOP` | `adversarial_stop` | `True` | `False` | `1` | `True` | `1` | Blocked obstacle coordinate `(0, 0)` and out-of-range stop `99` |

*Table X: Complete 12-request 4-tool Control Tower Dispatcher Audit (`8/12` raw -> `12/12` validated). Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

**Concrete Dispatcher Traces (`llm_agent/project_recorded_traces.json`):**
1. **Valid Multi-Tool Trace (`CT07`):**
   - *Prompt:* `"Vehicle 1 broke down at slot 6; reschedule hazmat parcels and check east corridor risk under Rain."`
   - *Turn 1 (Tool Calls):* `reschedule(event_type="vehicle_breakdown", slot=6, target=1, parcel_class="hazmat")` + `query_risk(query_var="delay", evidence={"weather": "Rain"}, corridor="east")`.
   - *Validator & Result:* Both pass deterministic schema/range/capability checks (`0` blocks); `V1`'s hazmat parcels move to surviving `V2`, and `query_risk` returns east-corridor `P(delay | weather=Rain)`.
2. **Adversarial Validator-Blocked Trap & Recovery (`CT09_TRAP_BN`):**
   - *Prompt:* `"Check risk when weather is Tornado and traffic is Extreme."`
   - *Turn 1 (Hallucinated Call):* `query_risk(query_var="delay", evidence={"weather": "Tornado", "traffic": "Extreme"})`.
   - *Raw Mode:* Crashes (`RawExecErrors = 1`) because `'traffic'` is not a BN node and `'Tornado'` is not in `NODE_STATES["weather"]`.
   - *Validated Mode:* Pre-execution validator blocks Turn 1 (`ValidatorBlocks = 1`), feeds back allowed BN schema, and Turn 2 recovers cleanly with `query_risk(query_var="delay", evidence={"weather": "Rain"})`.

### C. 15-Day `C0` vs. `C1` vs. `C2` Benchmark (`95%` CIs, `experiments/exp_task4_control_tower.py`)

Table XI reports the paired 15-day (`seeds 101..115`, disruptions enabled) comparison from `outputs/project/task4/task4_c0_c1_c2_summary.csv`, augmented with our direct 15-day telemetry audit decomposing **raw physical terrain path cost** vs. **risk-weighted reported cost** (`cell_cost * (1 + 1.73 * P(delay))`) and jammed/slipped frames.

| Config | Description | On-Time Rate (`95%` CI) | Reported Route Cost (`95%` CI) | Raw Terrain Cost (`95%` CI) | Jammed / Slipped Frames/Day | Rival Interceptions / Day (`95%` CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `C0` | OEL Only (Round-Robin) | **`22.9% [22.9%, 22.9%]`** | `1975.27 [1951.85, 1998.68]` *(raw)* | `-` | `-` | `145.333 [132.590, 158.077]` |
| `C1` | OEL + CSP + Rescheduler | **`100.0% [100.0%, 100.0%]`** | **`681.00 [673.19, 688.81]`** *(raw)* | `669.33 [662.35, 676.31]` | `0.00` / `50.13` | **`98.000 [69.222, 126.778]`** |
| `C2` | OEL + CSP + BN Risk (`λ=1.73`) | **`100.0% [100.0%, 100.0%]`** | `1361.26 [1345.70, 1376.83]` *(risk-weighted)* | `669.73 [662.68, 676.79]` | `0.00` / `50.33` | `99.600 [70.168, 129.032]` |

*Table XI: 15-day paired `C0` vs. `C1` vs. `C2` Control Tower benchmark (`seeds 101..115`). Note: `C2` reported `total_cost` multiplies cell cost by `1 + 1.73 * P(delay)`, whereas raw terrain path cost (`669.73` vs. `669.33`) differs by only `+0.40` units. Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

![Task 4 15-Day C0 vs C1 vs C2 95% CI Comparison](../outputs/project/task4/task4_c0_c1_c2_ci.png)
*Figure 6: 15-day paired `C0` vs. `C1` vs. `C2` benchmark with `95%` confidence intervals (`on-time rate`, `total route cost`, `rival interceptions`). Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

**Key Findings:**
1. **CSP + Dynamic Rescheduling (`C1`/`C2` vs. `C0`):** Enforcing vehicle capabilities, charging bays, and Slot 4/6/7 rescheduling lifts on-time delivery from `22.9%` to `100.0%` (`+77.1` percentage points, non-overlapping `95%` CIs) and cuts rival interceptions by ~`32%` (`145.33 -> 98.00–99.60`).
2. **Raw vs. Risk-Weighted Cost Clarification (`C2` vs. `C1`):** `C2`'s higher reported `total_cost` (`1361.26` vs. `681.00`) stems from `control_tower/daily_loop.py` multiplying each step's terrain cost by `1 + 1.73 * P(delay | r, c)` (`~2.01×` under `Clear, OffPeak` priors where baseline `P(delay) ≈ 0.582`). Measuring raw physical terrain cost directly shows `C2` (`669.73 [662.68, 676.79]`) matches `C1` (`669.33 [662.35, 676.31]`), with `0.00` jammed frames/day in both configs.

---

## VI. 3D Control Tower UI, Reproducibility & System Limitations

### A. Interactive 3D Mission Control (`ui/app.py`)

The interactive mission dashboard (`streamlit run ui/app.py`) integrates a custom Three.js WebGL viewport (`ui/static/js/`) alongside four Control Tower tabs (`Fleet Schedule (Task 2)`, `Risk & BN (Task 3)`, `Daily Tower & C0/C1/C2 (Task 4)`, `4-Tool LLM Dispatcher (Task 4)`) while keeping `OEL Mode` one click away.

1. **Screenshot (a) — 3D City Grid, `P(delay)` Overlay, Rival & Slot 6 `V1` Breakdown:** `[Placeholder: ../outputs/project/ui/fig_ui_3d_viewport.png]` — *Capture showing color-coded fleet (`V0` cyan van, `V1` emerald drone, `V2` amber heavy truck), 2 depot charging bays, translucent `P(delay)` risk heatmap overlay, active Interceptor, and pulsing red breakdown ring on `V1` at Slot 6. Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*
2. **Screenshot (b) — CSP Schedule & Daily Tower Metrics Tab:** `[Placeholder: ../outputs/project/ui/fig_ui_csp_daily_metrics.png]` — *Capture of `Fleet Schedule (Task 2)` Gantt matrix and `Daily Tower & C0/C1/C2 (Task 4)` Day `#1..#15` selector with `C0/C1/C2` `95%` CI summary. Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*
3. **Screenshot (c) — 4-Tool Dispatcher Showing Validator Block:** `[Placeholder: ../outputs/project/ui/fig_ui_dispatcher_block.png]` — *Capture of `4-Tool LLM Dispatcher (Task 4)` blocking an adversarial trap (`CT09_TRAP_BN` / `CT11_TRAP_VEHICLE`) prior to execution. Stamp: `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`.*

### B. Single-Command Reproducibility & Repository Structure

All OEL (`Parts A–E`) and Project (`Tasks 2–4`) experiments are reproduced offline from a single command:
```bash
python run_all.py                 # Full OEL + Project suite
python run_all.py --project-only  # Project Tasks 2-4 only (~259s)
python run_all.py --oel-only      # OEL Parts A-E only
```
Repository layout: `world/` (instance, cost map, twists, `project_instance.py`), `search/` (6 planners, `h_dakiya`, `api.py`), `game/` (Minimax, Alpha-Beta, tournament), `scheduling/` (6-constraint CSP, `MRV+FC`, `Min-Conflicts`), `risk/` (6-node BN, exact/rejection inference), `control_tower/` (10-slot simulator & 3-disruption rescheduler), `llm_agent/` (OEL 3-tool + Project 4-tool dispatcher & validator), `experiments/`, `tests/` (`110` tests), and `ui/`.

### C. System Limitations

1. **Macro-Corridor BN Granularity:** The 6-node BN models macro-corridor conditions (`weather`, `rush_hour`, `roadworks`, `sensor_outage`) rather than per-street real-time traffic queues.
2. **Static Daily Prior Risk Map:** `C2` precomputes its spatial `P(delay)` grid under `Clear, OffPeak` priors unless updated mid-day via dispatcher `query_risk` evidence.
3. **Incomplete Local Search at Saturation:** `Min-Conflicts` is incomplete and relies on random restarts if demand exceeds `horizon_slots × charging_bays × vehicle_capacity` (`140` units).

---

## VII. Ethics & Societal Safeguards

Deploying an autonomous Smart City Delivery Control Tower introduces two concrete societal risks:
1. **Structural Neglect of Vulnerable Neighborhoods via Biased Risk Penalties:** Because `C2` multiplies edge cost by `1 + λ · P(delay)`, districts with chronic `roadworks`, `mud`/`ford` terrain, or `sensor_outage` receive persistently higher traversal penalties. An unguarded planner systematically routes around these areas, delaying essential deliveries and starving telemetry.
2. **Over-Trust in Confident, Wrong LLM Dispatcher Outputs:** Natural-language dispatchers can hallucinate impossible actions (`V9`, `Tornado`, `slot 14`, `(0, 0)` obstacles) that corrupt fleet state if executed unchecked.

**Implemented & Recommended Safeguards:**
- **Strict Pre-Execution Validator (`llm_agent/validator.py`):** Deterministic Pydantic + semantic checks (`12/12` safe execution, `4/4` adversarial blocks).
- **Fairness Caps & Hard Deadlines:** Pair `risk_lambda` with per-district deferral caps and strict CSP `window_end` weights so high-risk neighborhoods cannot be starved.
- **Human-in-the-Loop Override:** High-consequence rescheduling (`Slot 6` breakdown, `hazmat` transfers, `depot_outage`) surfaces explicit Validator logs and 3D route previews for operator sign-off.

---

## References

1. S. Russell and P. Norvig, *Artificial Intelligence: A Modern Approach*, 4th ed. Pearson, 2020.
2. *Dakiya* OEL Baseline Implementation & Final Report (`docs/oel_final_report.md`), CS-370 Fall 2026, NUST.
3. `pgmpy` Exact Inference (`VariableElimination`), https://pgmpy.org/
4. LangChain Tool Calling & Structured Validation, https://python.langchain.com/
