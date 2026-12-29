[Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)]
# Task 4 Control Tower Benchmark (15 Paired Days, 95% CIs)

| config | label | days | on_time_rate_95ci | total_cost_95ci | interceptions_95ci |
| --- | --- | --- | --- | --- | --- |
| C0 | C0 (OEL Only) | 15 | 22.9% [22.9%, 22.9%] | 1975.27 [1951.85, 1998.68] | 145.333 [132.590, 158.077] |
| C1 | C1 (OEL + CSP) | 15 | 100.0% [100.0%, 100.0%] | 681.00 [673.19, 688.81] | 98.000 [69.222, 126.778] |
| C2 | C2 (OEL + CSP + BN Risk) | 15 | 100.0% [100.0%, 100.0%] | 1361.26 [1345.70, 1376.83] | 99.600 [70.168, 129.032] |

## Key Observations
- `C0` (OEL only) assigns parcels round-robin without CSP horizon/capability constraints or breakdown rescheduling.
- `C1` (OEL + CSP) enforces vehicle capabilities, charging bays, and Slot 4/6/7 dynamic rescheduling.
- `C2` (OEL + CSP + BN Risk) adds Bayesian `P(delay)`-weighted A* edge penalties (`risk_lambda`) to avoid rain/jammer delay corridors.
