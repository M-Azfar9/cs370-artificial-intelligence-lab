**Part A Cost-Map Benchmark (Official de0537b9 = 33x33)**

Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)

| grid_size | cells | repeats | vectorized_ms | vectorized_std_ms | loop_ms | loop_std_ms | speedup_x | identical |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 20x20 | 400 | 50 | 0.01003 | 0.00033 | 0.16014 | 0.02179 | 15.96 | True |
| 33x33 | 1089 | 50 | 0.01369 | 0.00018 | 0.40365 | 0.02592 | 29.48 | True |
| 64x64 | 4096 | 50 | 0.0215 | 0.00046 | 1.44838 | 0.07605 | 67.35 | True |
| 128x128 | 16384 | 50 | 0.064 | 0.00655 | 5.02783 | 0.45172 | 78.56 | True |
| 256x256 | 65536 | 50 | 0.16918 | 0.00677 | 20.61051 | 1.23289 | 121.83 | True |
