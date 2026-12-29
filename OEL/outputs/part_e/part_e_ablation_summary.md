**Part E Heuristic Ablation (30 Scenarios)**

Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)

| ablation_variant | scenarios | nodes_mean | nodes_ci95 | generated_mean | runtime_mean_ms | runtime_ci95_ms | cost_mean | node_reduction_vs_manhattan_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A* + h_dakiya (Full: MST + Stop Entry) | 30 | 3235.7 | 1210.7 | 3913.2 | 428.07 | 157.53 | 87.43 | 32.1 |
| A* + h_dakiya_no_entry_cost (Ablated: MST Only) | 30 | 3522.7 | 1182.4 | 4235.4 | 395.53 | 127.93 | 82.5 | 26.1 |
| A* + h_manhattan (Baseline: Nearest Stop) | 30 | 4767.8 | 1305.6 | 5555.7 | 550.45 | 146.59 | 82.5 | 0.0 |
