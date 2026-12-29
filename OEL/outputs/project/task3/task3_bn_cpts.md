**Task 3: 6-Node Delivery Risk CPTs**

Muhammad Hamza Haider (454989) | Muhammad Azfar (467959) | Abdullah Saeed (465115)

| Node | Parents | State | Probability | RawTrials | RowSum |
| --- | --- | --- | --- | --- | --- |
| weather | (prior) | Clear | 0.704636 | 2500 | 1.0 |
| weather | (prior) | Rain | 0.295364 | 2500 | 1.0 |
| rush_hour | (prior) | OffPeak | 0.656275 | 2500 | 1.0 |
| rush_hour | (prior) | Peak | 0.343725 | 2500 | 1.0 |
| roadworks | (prior) | Inactive | 0.791767 | 2500 | 1.0 |
| roadworks | (prior) | Active | 0.208233 | 2500 | 1.0 |
| sensor_outage | (prior) | Ok | 0.825739 | 2500 | 1.0 |
| sensor_outage | (prior) | Outage | 0.174261 | 2500 | 1.0 |
| congestion | weather=Clear, rush_hour=OffPeak, roadworks=Inactive | Low | 0.884368 | 932 | 1.0 |
| congestion | weather=Clear, rush_hour=OffPeak, roadworks=Inactive | High | 0.115632 | 932 | 1.0 |
| congestion | weather=Clear, rush_hour=OffPeak, roadworks=Active | Low | 0.266376 | 227 | 1.0 |
| congestion | weather=Clear, rush_hour=OffPeak, roadworks=Active | High | 0.733624 | 227 | 1.0 |
| congestion | weather=Clear, rush_hour=Peak, roadworks=Inactive | Low | 0.248408 | 469 | 1.0 |
| congestion | weather=Clear, rush_hour=Peak, roadworks=Inactive | High | 0.751592 | 469 | 1.0 |
| congestion | weather=Clear, rush_hour=Peak, roadworks=Active | Low | 0.014706 | 134 | 1.0 |
| congestion | weather=Clear, rush_hour=Peak, roadworks=Active | High | 0.985294 | 134 | 1.0 |
| congestion | weather=Rain, rush_hour=OffPeak, roadworks=Inactive | Low | 0.363636 | 372 | 1.0 |
| congestion | weather=Rain, rush_hour=OffPeak, roadworks=Inactive | High | 0.636364 | 372 | 1.0 |
| congestion | weather=Rain, rush_hour=OffPeak, roadworks=Active | Low | 0.008929 | 110 | 1.0 |
| congestion | weather=Rain, rush_hour=OffPeak, roadworks=Active | High | 0.991071 | 110 | 1.0 |
| congestion | weather=Rain, rush_hour=Peak, roadworks=Inactive | Low | 0.019139 | 207 | 1.0 |
| congestion | weather=Rain, rush_hour=Peak, roadworks=Inactive | High | 0.980861 | 207 | 1.0 |
| congestion | weather=Rain, rush_hour=Peak, roadworks=Active | Low | 0.019608 | 49 | 1.0 |
| congestion | weather=Rain, rush_hour=Peak, roadworks=Active | High | 0.980392 | 49 | 1.0 |
| delay | congestion=Low, sensor_outage=Ok | OnTime | 0.467153 | 957 | 1.0 |
| delay | congestion=Low, sensor_outage=Ok | Delayed | 0.532847 | 957 | 1.0 |
| delay | congestion=Low, sensor_outage=Outage | OnTime | 0.102703 | 183 | 1.0 |
| delay | congestion=Low, sensor_outage=Outage | Delayed | 0.897297 | 183 | 1.0 |
| delay | congestion=High, sensor_outage=Ok | OnTime | 0.045045 | 1108 | 1.0 |
| delay | congestion=High, sensor_outage=Ok | Delayed | 0.954955 | 1108 | 1.0 |
| delay | congestion=High, sensor_outage=Outage | OnTime | 0.003937 | 252 | 1.0 |
| delay | congestion=High, sensor_outage=Outage | Delayed | 0.996063 | 252 | 1.0 |
