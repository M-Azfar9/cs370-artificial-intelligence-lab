**Part C 4-Feature Evaluation Design & Justifications**

Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)

| feature_key | name | formula | justification |
| --- | --- | --- | --- |
| f_tour | Threat-Discounted Remaining Tour Progress | 30 * delivered_count - d_target_stop, choosing target via min(d - 0.4 * d_rival_manhattan) | Combines parcel completion rewards with obstacle-aware BFS distance to the selected undelivered stop while dynamically preferring unguarded stops over stops currently screened by the Interceptor. |
| f_threat | Interceptor Acute Capture & Corridor Margin | min(d_rival, 4) - 2.0 * max(0, 4 - d_rival)^2 + 0.25 * clamp(d_rival_to_stop - d_agent_to_stop, -4, 4) | Confines threat evasion to an acute <=4-cell radius with a quadratic capture hinge plus corridor lead margin so Dakiya sprints cleanly when clear and executes sharp close-quarters dodges when pressed. |
| f_hazard | Active Jammer & Terrain Exposure | -((terrain_cost - 1) + 1.5 * jammer_step_cost) | Penalizes high-cost mud/ford tiles and 2x-slip signal/rival jammer zones where deterministic search ignores elevated skid risk and extra stabilization cost. |
| f_budget | Toll-Budget Efficiency Reserve | 2.0 * (budget_left / max(1, toll_budget)) - 2.5 * I[budget_left == 0 and rem_stops > 0] | Preserves toll-gate spending margin for late-game Interceptor escapes and penalizes zero-budget lockouts when parcels remain undelivered. |
