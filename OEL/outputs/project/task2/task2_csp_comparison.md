[Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)]
## Task 2: Fleet Scheduling CSP Benchmark (Daily 35 vs Stress-Test 139)

### Comparative Results

| Workload | Parcels | Solver | Solved | Timed Out | Violations | Assignments Tried | Backtracks | Runtime (ms) |
| --- | ---: | --- | :---: | :---: | ---: | ---: | ---: | ---: |
| Daily (35) | 35 | Backtracking (MRV+FC) | Yes | No | 0 | 35 | 0 | 3572.87 |
| Daily (35) | 35 | Min-Conflicts | Yes | No | 0 | 35 | 0 | 1346.61 |
| Stress-Test (139) | 139 | Backtracking (MRV+FC) | No | Yes | 71 | 68 | 68 | 6188.82 |
| Stress-Test (139) | 139 | Min-Conflicts | Yes | No | 0 | 3,769 | 0 | 14659.90 |

### Algorithmic Trade-off Discussion

- **Backtracking (MRV + Forward Checking):** Guarantees completeness on feasible instances and prunes invalid `(vehicle, slot)` pairs early via domain propagation. On the **Daily (35)** workload, MRV+FC finds a 0-violation schedule deterministically. On the near-saturated **Stress-Test (139/140 capacity)** workload, global capacity and charging-bay coupling create deep thrashing across late variables, causing systematic backtracking to hit the time/step cap.
- **Min-Conflicts Local Search:** Starts from a full capability-feasible assignment and iteratively repairs conflicting parcels using load-aware slot moves, 2-parcel swaps, and stagnation restarts. Because its per-step cost stays local, it scales to **139 parcels** and resolves all 6 constraints `(a)–(f)` cleanly, trading away systematic completeness proofs for fast any-time scalability on dense schedules.
