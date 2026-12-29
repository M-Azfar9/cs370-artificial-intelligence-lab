**Part B Search Benchmark (de0537b9)**

Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)

| planner | heuristic | weight | success | total_cost | optimality_gap_pct | path_length | nodes_expanded | nodes_generated | runtime_ms | peak_memory_kb | budget_used | failure_reason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BFS | - | - | True | 91.0 | 15.19 | 38.0 | 14618 | 15823 | 621.31 | 2133.41 | 5.0 | ok |
| UCS | - | - | True | 79.0 | 0.0 | 38.0 | 14804 | 16138 | 687.85 | 2257.49 | 5.0 | ok |
| DLS (d<=25, cap=20000) | - | - | False | nan | nan | nan | 20000 | 46796 | 1206.99 | 30.85 | nan | node_budget_exceeded |
| IDS (max=60, cap=20000) | - | - | False | nan | nan | nan | 20000 | 43256 | 1140.17 | 22.21 | nan | node_budget_exceeded |
| Greedy Best-First | h_dakiya | - | True | 101.0 | 27.85 | 40.0 | 44 | 97 | 5.25 | 28.38 | 6.0 | ok |
| A* | h_manhattan | 1.0 | True | 79.0 | 0.0 | 38.0 | 8986 | 10692 | 732.69 | 1480.63 | 5.0 | ok |
| A* | h_farthest | 1.0 | True | 79.0 | 0.0 | 40.0 | 6241 | 7543 | 504.5 | 1180.3 | 1.0 | ok |
| A* | h_dakiya | 1.0 | True | 79.0 | 0.0 | 38.0 | 3631 | 4563 | 360.1 | 672.58 | 5.0 | ok |
| Weighted A* (w=1.25) | h_dakiya | 1.25 | True | 79.0 | 0.0 | 38.0 | 2421 | 3151 | 183.33 | 596.63 | 5.0 | ok |
| Weighted A* (w=1.5) | h_dakiya | 1.5 | True | 79.0 | 0.0 | 38.0 | 1517 | 2215 | 126.57 | 336.65 | 5.0 | ok |
| Weighted A* (w=2.0) | h_dakiya | 2.0 | True | 79.0 | 0.0 | 38.0 | 430 | 735 | 34.63 | 114.51 | 5.0 | ok |
| Weighted A* (w=3.0) | h_dakiya | 3.0 | True | 84.0 | 6.33 | 38.0 | 81 | 157 | 6.72 | 28.48 | 8.0 | ok |
