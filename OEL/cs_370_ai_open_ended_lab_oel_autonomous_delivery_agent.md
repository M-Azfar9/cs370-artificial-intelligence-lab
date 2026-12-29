# CS-370 Artificial Intelligence — Open Ended Lab (OEL)

**Title:** Autonomous Delivery Agent under Uncertainty and Competition  
**Scope:** Labs 1–8 (Python/NumPy, LLM agents, PEAS agents, BFS/DFS/UCS, DLS/IDS, Greedy/$A^*$, Minimax, Alpha-Beta)  
**Group size:** 3 to 4 students (negative marking on group of 5 or above)

---

## 1. Problem Statement

Your group builds an autonomous delivery agent that operates in a grid city. The agent starts at a depot and must deliver parcels to several stops. The city has terrain with different travel costs, blocked cells, unreliable movement (the agent sometimes slips), and a rival agent that interferes with the deliveries.

Each group receives its own unique city and its own set of rules (Section 4), so no two groups solve the same problem.

You are not required to use every lab concept. The task below touches each lab family once and asks you to go deep rather than wide.

---

## 2. Rules

### Allowed
* Open internet, documentation, papers, Stack Overflow, AI assistants.
* Libraries: `numpy`, `scipy`, `pandas`, `matplotlib`, `streamlit` / `pygame` / `tkinter`, LangChain or any LLM wrapper, any hosted or local LLM.
* Visualisation helpers such as `networkx` drawing functions.

### Not allowed
* Library implementations of the core algorithms (`networkx` shortest-path functions, `simpleai`, the AIMA search module, `gym` solvers, ready-made minimax packages). BFS, UCS, IDS, Greedy, $A^*$, Minimax and Alpha-Beta must be written by your group.
* Copying a complete repository or another group's work. The rubric treats this as plagiarism (R3).

**AI assistant policy.** You may use AI assistants. Every member must be able to explain every line of the submission in the viva.

---

## 3. Making Every Group's OEL Unique

Uniqueness is built in at five levels.

1. **Generated instance.** Run the instructor-provided script `oel_instance.py` with the CMS IDs of all three members. It produces your instance, which depends only on those IDs: grid size (20–40), terrain cost table, obstacle density, start cell, 4–6 delivery stops, rival type (chaser, blocker or interceptor), slip probability (0.10–0.30) and the rival's search depth (3–6). The instance is always solvable.
2. **Two assigned twists.** The script assigns two of eight twists: fuel limit with charging stations, one-way streets, rush-hour time-varying costs, fog (limited percept radius), toll gates with a budget, teleport tunnels, wind drift, or a rival that steals parcels. Both twists must change your state space, cost function or transition model, not just the UI.
3. **A third twist proposed by your group.** Propose one extra rule in one paragraph. The instructor approves it and records it on a sheet, and no two groups may have the same one.
4. **Your own heuristic and evaluation function.** Each group designs a heuristic for Part B and an evaluation function for Part C. These must be justified in the report and be different from the standard textbook ones.
5. **Full names and CMS IDs on every output.** Every plot, table, console log, UI screen and report figure must print the full name and CMS ID of every group member (the script provides a `stamp()` helper that formats this line). An output without this stamp is not marked. Instructors can regenerate your instance from the CMS IDs and check that your reported numbers are consistent with it. Identical numbers in two reports are treated as copying.

At the viva the instructor may also change one parameter live (for example slip probability, a stop location or a twist flag). Your system must adapt and rerun within about five minutes.

---

## 4. Requirements

### Part A — World Model and Agent Formalisation (Labs 1, 3)
* Load the instance into a NumPy grid and build the cost map with vectorised operations. Benchmark it against a pure-Python loop version and report the speed-up.
* Write the PEAS description of your agent for your instance, including both twists.
* Classify your environment (observable, deterministic, episodic, static, discrete, single/multi-agent) and justify each answer with reference to your twists.
* State which agent type fits (goal-based or utility-based) and why a simple reflex agent fails here.

### Part B — Route Planning (Labs 4, 5, 6)
* Implement BFS, UCS, DLS, IDS, Greedy Best-First and $A^*$ from scratch.
* Formulate the delivery task as a single search problem. The state must include at least the position and the set of parcels already delivered, plus whatever your twists require (fuel, budget, time step).
* Design your own heuristic $h$ for this state space. Prove it is admissible, and test consistency empirically on your instance. Compare it with at least two baselines (for example plain Manhattan distance scaled by the minimum terrain cost, and a distance-to-farthest-undelivered-stop heuristic) on nodes expanded, runtime, peak memory and solution cost.
* Show one case where an inadmissible but faster variant returns a worse plan, and report the gap.
* Show how IDS behaves under a memory limit compared with $A^*$, including how you avoid revisiting states on the current path.

### Part C — The Rival Agent (Labs 7, 8)
* Model the interaction with your rival on a reduced game (for example a local window around your agent, or an abstract graph of key junctions), because full-grid game search is too large.
* Implement Minimax, then Alpha-Beta with your own move ordering. Report node counts for depths 2 to the rival's depth limit and the percentage saved by pruning.
* Apply the slip probability in the simulator, so your agent's moves sometimes slip, while Minimax and Alpha-Beta assume deterministic moves. Replan after every slip and report how often replanning is triggered, the extra cost it causes, and what the deterministic assumption gets wrong.
* Design your own evaluation function (at least four features with weights) and justify each feature, then tune the weights by experiment (for example a small grid search over game results).
* Play at least 30 games against your rival type and report win, draw and loss rates with confidence intervals.

### Part D — LLM Dispatcher (Lab 2)
* Build an LLM-based agent (LangChain or any equivalent, hosted or local model) with at least three tools: `plan_route` (calls your Part B planners), `simulate` (steps the world), and one custom tool tied to one of your twists.
* Create 20 natural-language dispatcher requests of increasing difficulty (for example: deliver stop 3 first, avoid mud, use less than 60 fuel).
* Compare the LLM agent with calling your planner directly on success rate, solution cost and number of tool calls. Record every case where the LLM chose a wrong tool, invented arguments or ignored a constraint.
* Add a validation layer that checks LLM-generated arguments against the instance before execution, and show the improvement it gives.
* Include the Thought/Action/Observation trace of at least two runs, and map them to the Sense-Reason-Act cycle from Lab 3.

### Part E — Integration, UI and Evaluation
* A working UI (Streamlit, pygame or tkinter) that shows the grid, the planned route, the rival, and lets the user choose the algorithm and change parameters. Every member's full name and CMS ID is shown on screen.
* A single command (for example `python run_all.py`) that reproduces every table and figure in the report.
* An experiment section with at least 30 generated scenarios per configuration (seeded from your CMS IDs), results as mean with 95% confidence interval, one ablation study (for example your heuristic with and without one component), and a failure analysis.
* A half-page ethics and reflection section: who is affected if the rival or the LLM dispatcher makes a wrong decision, and what safeguards your design uses.

---

## 5. Deliverables

1. Source code repository with README, requirements file and `run_all.py`.
2. Report of 8–10 pages in IEEE format.
3. Working UI demo.
4. Viva with live modification (Section 7).

---

## 6. Viva and Authenticity Checks

* Each member answers questions on any part, not only the part they wrote.
* Live change of one instance parameter and rerun.
* Questions such as: why is your heuristic admissible, what breaks if the slip probability becomes 0.5, why does pruning save fewer nodes with your move ordering, why did the LLM fail on request 14.
* Instructor regenerates the instance from the CMS IDs and checks the names, IDs and key numbers against your report.

---

## 7. Marking (mapped to the OEL rubric in the manual)

Each criterion is graded 0–3 using the rubric, then scaled to the weight below.

| OEL rubric criterion | Weight | What is looked at |
| :--- | :---: | :--- |
| Conceptual Understanding and Presentation | 20 | Viva answers, PEAS and environment analysis, heuristic proof, clarity of the demo |
| Implementation and Originality | 30 | Correct from-scratch algorithms, twist integration, own heuristic and evaluation, uniqueness |
| Model Selection and Training | 20 | Heuristic and evaluation design, tuning of evaluation weights, LLM tool design, justification of choices |
| System Deployment and UI | 15 | Working UI, one-command reproducibility, names and CMS IDs shown |
| Documentation and Reporting | 15 | Report quality, experiments with confidence intervals, ablation |

Individual marks may be adjusted using viva performance (rubric R4, Contribution/Group Participation).