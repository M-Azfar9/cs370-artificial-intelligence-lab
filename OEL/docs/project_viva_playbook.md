# Smart City Delivery Control Tower — 5-Minute Viva Playbook

**Group Stamp:** `Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)`  
**Instance:** `de0537b9` (`33 × 33`, `slip = 0.22`, `wind = 0.15`, `risk_lambda = 1.5`)

---

## 1. Live 5-Minute Parameter Modification Drill

Examiners frequently ask: *"Change a risk or slip parameter live, rerun the experiment/UI, show the updated delta, and explain why."*

### Option A (Recommended — Fastest, `< 15s`): Live `risk_lambda` Drill
1. Open `world/project_instance.py` and note `risk_lambda: float = 1.5` in `ProjectExtension`.
2. Change `risk_lambda` from `1.5` -> `3.0` (or test via `run_task3_risk_experiment()`).
3. Run:
   ```powershell
   .\.venv\Scripts\python.exe experiments\exp_task3_risk.py
   ```
   Observe `Detour found: True` and updated `risk_aware_cost` in `outputs/project/task3/task3_risk_inference.png` (and refresh `ui/app.py` -> Tab 2 `Risk BN & Routing` -> `Viva Parameter Snapshot`).
4. **Restore** `risk_lambda = 1.5` cleanly and re-run `experiments/exp_task3_risk.py`.

### Option B: Live `SLIP_PROBABILITY_OVERRIDE` Drill
1. In `config.py`, set `SLIP_PROBABILITY_OVERRIDE = 0.35` (from `None` -> `0.22` baseline).
2. Run `.\.venv\Scripts\python.exe experiments\exp_task3_risk.py` (re-learns BN CPTs from 2,500 simulator runs under higher slip!) and inspect `Q2_Delay_Calm`.
3. **Restore** `SLIP_PROBABILITY_OVERRIDE = None`.

---

## 2. Three-Member Line-by-Line Viva Q&A

### Member 1 — Muhammad Hamza Haider (454989): Architecture, CSP & Daily Control Tower
- **Q: How did you reuse OEL code without duplicating search or cost logic?**
  - **A:** `world/project_instance.py` wraps `load_instance()` into `ProjectExtension` (`V0`, `V1`, `V2`, `10` slots, `2` charging bays), and `search/api.py` exposes `plan(...)` and `cost(...)` directly over `search.algorithms.astar` and `world.cost_map`. Zero search algorithms were rewritten.
- **Q: Why does `MRV+FC` time out on Stress-Test (139) while `Min-Conflicts` succeeds?**
  - **A:** `139` parcels across `10` slots × `2` bays × `7` capacity (`140` total slot-capacity) sits right at saturation. Systematic backtracking thrashes across global charging-bay constraints (`68` backtracks in `6.19s` -> timeout), whereas `Min-Conflicts` starts from a complete assignment and repairs conflicts greedily in `3,769` steps (`14.66s`, `0` violations).

### Member 2 — Muhammad Azfar (467959): Bayesian Network, Explaining Away & Risk Routing
- **Q: Did you use `pgmpy` for sampling or only exact inference?**
  - **A:** Strictly for `DiscreteBayesianNetwork` representation and `VariableElimination` exact queries (`risk/inference.py`). Our `rejection_sampling(...)` is written 100% from scratch using topological ancestral sampling (`numpy.random.Generator`).
- **Q: Show Explaining Away in your numbers.**
  - **A:** `P(weather=Rain | delay=Delayed) = 0.330567` (`Q3`). Once competing cause `roadworks=Active` is observed (`Q4`), `P(weather=Rain | delay=Delayed, roadworks=Active)` drops to `0.309289` (`Δ = -0.021278`).

### Member 3 — Abdullah Saeed (465115): 4-Tool LLM Dispatcher, C0/C1/C2 Evaluation & 3D UI
- **Q: How does the validator stop LLM hallucinations in Control Tower Mode?**
  - **A:** `llm_agent/validator.py` validates every `plan_route`, `simulate`, `reschedule`, and `query_risk` call before execution: checking BN node/state domains (`CT09`), horizon slots `0..9` (`CT10`), live vehicle IDs/capabilities (`CT11`), and unblocked grid coordinates (`CT12`), lifting success from `8/12` (`66.7%`) to `12/12` (`100%`).
- **Q: Why is `C2` total cost (`1361.26`) higher than `C1` (`681.00`) even though both achieve `100.0%` on-time?**
  - **A:** `C2` evaluates path traversal under the Bayesian `1 + 1.5 * P(delay)` risk multiplier (`search.api.plan`), which deliberately penalizes high-delay corridors so routes avoid rain/jammer bottlenecks.

---

## 3. Pre-Demo Checklist
1. `git status` clean, `.env` untracked.
2. `.\.venv\Scripts\python.exe run_all.py --project-only` exits `0`.
3. `.\.venv\Scripts\python.exe -m pytest -q` exits `0`.
4. `.\.venv\Scripts\streamlit.exe run ui\app.py` opens in **Control Tower Mode** with Three.js 3D viewport rendering smoothly.
