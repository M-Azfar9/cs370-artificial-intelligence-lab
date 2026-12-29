**Task 3 BN Inference & Rejection Sampling**

Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)

| QueryID | QueryVar | TargetState | Evidence | ExactProb | Rej1kProb | Rej1kAbsErr | Rej1kAccepted | Rej100kProb | Rej100kAbsErr | Rej100kAccepted |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Q1_Delay_WorstCase | delay | Delayed | {"roadworks": "Active", "rush_hour": "Peak", "sensor_outage": "Outage", "weather": "Rain"} | 0.994126 | 1.0 | 0.005874 | 4 | 0.997305 | 0.003178 | 371 |
| Q2_Delay_Calm | delay | Delayed | {"roadworks": "Inactive", "rush_hour": "OffPeak", "sensor_outage": "Ok", "weather": "Clear"} | 0.581656 | 0.586319 | 0.004663 | 307 | 0.582918 | 0.001262 | 30265 |
| Q3_ExplainAway_Base | weather | Rain | {"delay": "Delayed"} | 0.330567 | 0.334988 | 0.00442 | 806 | 0.330282 | 0.000285 | 79632 |
| Q4_ExplainAway_Roadworks | weather | Rain | {"delay": "Delayed", "roadworks": "Active"} | 0.309289 | 0.320856 | 0.011567 | 187 | 0.308335 | 0.000954 | 19148 |
