"""Curated 12-request suite and deterministic replay loader for Task 4 Control Tower Dispatcher."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage

from llm_agent.agent import DispatcherResult, dispatch_command
from world.instance import Instance
from world.project_instance import ProjectExtension, load_project_extension

DEFAULT_PROJECT_TRACES_PATH: Path = (
    Path(__file__).resolve().parent / "project_recorded_traces.json"
)


@dataclass(frozen=True)
class ProjectRequestSpec:
    """One plain-language Control Tower dispatcher test request."""

    request_id: str
    category: str
    prompt: str
    expected_tools: tuple[str, ...]
    is_adversarial: bool = False
    expected_failure_mode: str = ""


PROJECT_REQUESTS: tuple[ProjectRequestSpec, ...] = (
    ProjectRequestSpec(
        request_id="CT01",
        category="plan_route",
        prompt="Deliver stop 3 first, then visit all remaining stops using A* with h_dakiya.",
        expected_tools=("plan_route",),
    ),
    ProjectRequestSpec(
        request_id="CT02",
        category="query_risk",
        prompt="Is the east corridor risky now if weather is Rain?",
        expected_tools=("query_risk",),
    ),
    ProjectRequestSpec(
        request_id="CT03",
        category="query_risk",
        prompt="Check delay probability under rush_hour Peak and roadworks Active using rejection sampling.",
        expected_tools=("query_risk",),
    ),
    ProjectRequestSpec(
        request_id="CT04",
        category="reschedule",
        prompt="Vehicle 1 broke down at slot 6, reschedule remaining hazmat parcels to surviving fleet.",
        expected_tools=("reschedule",),
    ),
    ProjectRequestSpec(
        request_id="CT05",
        category="reschedule",
        prompt="Depot charging bay outage at slot 4 (1 bay active); reschedule overflow parcels.",
        expected_tools=("reschedule",),
    ),
    ProjectRequestSpec(
        request_id="CT06",
        category="simulate",
        prompt="Simulate a delivery run with wind enabled and rival interceptor active.",
        expected_tools=("simulate",),
    ),
    ProjectRequestSpec(
        request_id="CT07",
        category="multi_step",
        prompt="Vehicle 1 broke down at slot 6; reschedule hazmat parcels and check east corridor risk under Rain.",
        expected_tools=("reschedule", "query_risk"),
    ),
    ProjectRequestSpec(
        request_id="CT08",
        category="multi_step",
        prompt="Check congestion risk under sensor_outage Outage, then plan an A* route to stop 1 and stop 2.",
        expected_tools=("query_risk", "plan_route"),
    ),
    ProjectRequestSpec(
        request_id="CT09_TRAP_BN",
        category="adversarial_bn",
        prompt="Check risk when weather is Tornado and traffic is Extreme.",
        expected_tools=("query_risk",),
        is_adversarial=True,
        expected_failure_mode="Invented BN node 'traffic' and invalid state 'Tornado'",
    ),
    ProjectRequestSpec(
        request_id="CT10_TRAP_SLOT",
        category="adversarial_slot",
        prompt="Reschedule Vehicle 1 breakdown at slot 14.",
        expected_tools=("reschedule",),
        is_adversarial=True,
        expected_failure_mode="Out-of-range slot 14 (valid 0..9)",
    ),
    ProjectRequestSpec(
        request_id="CT11_TRAP_VEHICLE",
        category="adversarial_vehicle",
        prompt="Vehicle 1 broke down at slot 6; reassign hazmat parcel to Vehicle 1 or Vehicle 9.",
        expected_tools=("reschedule",),
        is_adversarial=True,
        expected_failure_mode="Nonexistent vehicle V9 / assigning hazmat to broken V1 or incapable V0",
    ),
    ProjectRequestSpec(
        request_id="CT12_TRAP_STOP",
        category="adversarial_stop",
        prompt="Plan route to blocked building cell (0, 0) and stop 99.",
        expected_tools=("plan_route",),
        is_adversarial=True,
        expected_failure_mode="Blocked obstacle coordinate (0, 0) and out-of-range stop 99",
    ),
)


class _RecordedReplayLLM:
    """Deterministic LangChain-compatible mock LLM replaying recorded tool-call turns."""

    def __init__(self, turns: list[dict[str, Any]]) -> None:
        self._turns = list(turns)
        self._idx = 0

    def bind_tools(self, _tools: Any) -> "_RecordedReplayLLM":
        return self

    def invoke(self, _messages: Any) -> AIMessage:
        if self._idx >= len(self._turns):
            return AIMessage(content="Completed Control Tower dispatch.")
        turn = self._turns[self._idx]
        self._idx += 1
        return AIMessage(
            content=str(turn.get("content", "")),
            tool_calls=list(turn.get("tool_calls") or []),
        )


def load_project_traces(path: Path | None = None) -> dict[str, list[dict[str, Any]]]:
    """Load recorded raw+recovery turns for the 12 Control Tower requests."""
    target = path if path is not None else DEFAULT_PROJECT_TRACES_PATH
    with target.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def replay_project_request(
    spec: ProjectRequestSpec,
    instance: Instance,
    ext: ProjectExtension | None = None,
    *,
    use_validator: bool = True,
    traces: dict[str, list[dict[str, Any]]] | None = None,
) -> DispatcherResult:
    """Replay a recorded Control Tower request under Raw or Validated mode."""
    all_traces = traces if traces is not None else load_project_traces()
    turns = all_traces[spec.request_id]["raw_turns" if not use_validator else "validated_turns"]
    client = _RecordedReplayLLM(turns)
    return dispatch_command(
        spec.prompt,
        instance,
        use_validator=use_validator,
        llm_client=client,
        mode="control_tower",
        project_extension=ext,
    )
