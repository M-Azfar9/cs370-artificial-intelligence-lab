| Item | Details |
| :--- | :--- |
| Assessment type | Semester project (demonstrated in Lab 15) |
| Group size | 3 or 4 students (same group as the OEL) |

# CS-370 Artificial Intelligence

## Semester Project: Smart City Delivery Control Tower

### 1. Introduction

In the OEL you modelled a delivery agent and planned its routes. In this project the same city becomes a small delivery company. Your system must compete with a rival, schedule several vehicles, estimate the risk of delays, and answer requests from a user in plain language. The OEL code is reused as the core of the system, and every new task calls it.

Each task asks for a few core techniques that are implemented, tested and evaluated carefully. Before you start, organise your OEL code so that other parts can call it: a function `plan(start, goals)` that returns a route, and a function $cost(a,b)$ that returns the travel cost between two cells.

### 2. Learning Objectives

After completing this project you will be able to:

1. Combine search, game playing, constraint solving and probabilistic reasoning in one working system.
2. Compare design choices through experiments reported with confidence intervals.
3. Discuss the ethical effects of automated decisions and describe safeguards.

### 3. Your Instance

1. **Same city as the OEL.** Run `python oel_instance.py --project` followed by the CMS IDs of all three members. The output contains your OEL city and the project settings: fleet size, vehicle capacity, special parcel classes, parcels per day, number of time slots, charging bays, two extra risk causes, a risk factor and three disruption events. The same IDs always give the same instance.
2. **Your own models.** Your heuristic from the OEL, your evaluation function for the rival and your Bayesian network tables must be your own work and must be justified in the report.
3. **Identification on every output.** Every table, plot, console output, dashboard screen and report figure must show the full name and CMS ID of every group member (use the `stamp()` helper). Output without this line is not marked.

At the viva, the instructor may change one parameter of your instance and you must rerun your system.

### 4. Tasks

Each task is introduced briefly, followed by the steps you must complete and the results you must include in your report.

#### Task 1: Rival Agent

In your city a rival agent now tries to block or intercept your vehicle. Your vehicle must choose its moves by looking ahead: it considers its own move, the best reply of the rival, its next move, and so on. This is called adversarial search. Complete the following steps.

1. Build a small game from your city (for example a $7\times7$ window around your vehicle) in which your vehicle and the rival move in turns. Implement Minimax and then Alpha-Beta pruning. The rival type (chaser, blocker or interceptor) and its search depth are given in your instance.
2. Write your own evaluation function that scores a game position for your vehicle. Use at least four features, for example distance to the next stop, distance to the rival, remaining fuel and parcels delivered. Tune the feature weights with a small experiment.
3. Let your vehicle slip with the slip probability of your instance. When a slip happens, the vehicle plans again from its new position.

In your report, include the number of nodes searched by Minimax and by Alpha-Beta at each depth, the results of at least 30 games (wins, draws and losses) with 95% confidence intervals, and how often replanning was needed.

#### Task 2: Fleet Scheduling

A delivery company has several vehicles and many parcels every day. Each parcel must be given to one vehicle and one time slot so that all rules are satisfied. This is a constraint satisfaction problem (CSP). Complete the following steps.

1. Model the problem. The variables are the vehicle and the time slot of each parcel. Write the rules (constraints) in a table: (a) the delivery happens inside the time window of the parcel; (b) special parcels (fragile, cold-chain, hazmat) go only to vehicles that can carry them; (c) a vehicle never carries more than its capacity; (d) a vehicle has enough time to drive from one parcel to the next, which you check with the cost function of your OEL planner; (e) only a limited number of vehicles can use the depot in the same slot; (f) one extra rule that comes from one of your twists.
2. Solve the daily instance with backtracking search that uses the MRV heuristic and forward checking.
3. Solve the larger stress-test instance (its size is given in your instance) with the min-conflicts local search.

In your report, include a table with the number of assignments tried and the run time of each method on both instances, and a short discussion of when each method works better.

#### Task 3: Delivery Risk

Some deliveries are more likely to be late than others, depending on weather, rush hour, congestion and other causes. A Bayesian network lets you compute the probability of a delay from the situation you observe, even when some information is missing. Complete the following steps.

1. Build a Bayesian network with at least six nodes: weather, rush hour, congestion, the two extra causes given in your instance, and delay. Draw the graph. Run your simulator at least 2,000 times and estimate every probability table by counting.
2. Answer at least three questions with exact inference in `pgmpy` (for example: what is the probability of a delay on a rainy rush-hour day?). One question must show explaining away. Then implement rejection sampling yourself and compare its answers with the exact ones for 1,000 and 100,000 samples.
3. Use the result for planning: multiply the cost $c$ of a road by $(1+\lambda\times P(delay))$, where $\lambda$ is given in your instance, and let your planner use these risk-aware costs.

In your report, include the graph, the probability tables, the query results, the comparison between sampling and exact inference, and one example of a route that changes because of the risk.

#### Task 4: Integrated System and Dispatcher

In this final task you connect all parts into one control tower and add a natural-language interface, so that a user can talk to the system. Complete the following steps.

1. Build a daily simulation loop. For each simulated day: the CSP creates the schedule, the planner routes each vehicle with risk-aware costs, the vehicles move (with slips and the rival), and the system schedules again whenever one of your three disruption events occurs.
2. Build an LLM dispatcher: an LLM agent that can call four tools (`plan_route`, `simulate`, `reschedule` and `query_risk`). Test it with 10 requests written in plain language (for example: deliver stop 3 first, or is the east corridor risky now). Check the arguments produced by the LLM before a tool is executed, and note every case where the LLM chose a wrong tool or invented a value.
3. Compare three configurations over at least 10 simulated days: C0 (OEL planner only), C1 (C0 with CSP scheduling) and C2 (C1 with risk-aware costs). Measure the on-time delivery rate, the total route cost and the number of rival interceptions.

In your report, include a table with mean and 95% confidence interval for the three configurations, and your findings on the failures of the dispatcher.

### 5. Rules and Academic Integrity

* **Allowed:** open internet, documentation, papers, numpy, scipy, pandas, matplotlib, Streamlit, pygame, tkinter; any LLM library; pgmpy for building the network and for exact inference.
* **Not allowed:** library implementations of the core algorithms (networkx path functions, simpleai, the AIMA code, python-constraint, OR-Tools, ready-made Minimax packages). You write your search algorithms, Minimax, Alpha-Beta, backtracking, forward checking, min-conflicts and rejection sampling yourself.
* **Not allowed:** copying a repository or another group's work.
* Every member must be able to explain every line of the submission in the viva.

### 6. Deliverables

| Item | Description |
| :--- | :--- |
| Source code | Repository with README, requirements file and one command (for example `python run_all.py`) that reproduces all results |
| Dashboard | Streamlit, pygame or tkinter interface that shows the map, routes, schedule, risk values, rival and the dispatcher |
| Report | 8-10 pages in IEEE format: formal models, implementation, results, limitations, and a half-page discussion of ethics (who is affected if the risk model delays some neighbourhoods or the dispatcher gives a confident but wrong answer, and which safeguards you use) |
| Demonstration | Live demo (5-7 minutes) of a normal day, a day with a disruption and one dispatcher request; technical walkthrough (3-5 minutes); questions (3-5 minutes) |

### 7. Assessment

Each criterion is graded from 0 to 3 using the OEL rubric in the manual, and then scaled to the weight shown below.

| OEL rubric criterion | Weight | What is assessed |
| :--- | :--- | :--- |
| Conceptual Understanding and Presentation | 20 | Viva answers, formal models (PEAS, CSP, network), clarity of the demonstration |
| Implementation and Originality | 30 | Correct from-scratch algorithms, reuse of the OEL work, twist integration, uniqueness |
| Model Selection and Training | 20 | Heuristic and evaluation design, CSP solver choices, probability tables, risk-aware costs |
| System Deployment and UI | 15 | Working dashboard, one-command reproducibility, identification on outputs |
| Documentation and Reporting | 15 | Report quality, configuration comparison with confidence intervals, ethics discussion |

Individual marks may be adjusted according to viva performance (rubric R4, Contribution/Group Participation).