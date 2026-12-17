"""Delegation metrics on the production path: agent.run_agent_session.

The CLI loop and both daemons call run_agent_session, so Agent/Task delegations
must be recorded there, not only in agents.orchestrator.run_orchestrated_session.
"""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from claude_agent_sdk import (
    AssistantMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)

from agent import (
    SESSION_COMPLETE,
    SESSION_CONTINUE,
    create_metrics_collector,
    run_agent_session,
    run_tracked_agent_session,
)
from agent_metrics_collector import AgentMetricsCollector
from agents.orchestrator import run_orchestrated_session
from delegation_tracking import (
    DelegationTracker,
    extract_token_counts,
    parse_delegation_input,
)


def _client(messages: list[object]) -> MagicMock:
    """Mock SDK client whose receive_response() yields ``messages``."""
    client = MagicMock()
    client.query = AsyncMock()

    async def receive_response():
        for msg in messages:
            yield msg

    client.receive_response = receive_response
    return client


def _delegation(
    tool_id: str,
    tool_input: dict,
    result: str = "done",
    is_error: bool = False,
    tool_name: str = "Agent",
) -> list[object]:
    return [
        AssistantMessage(
            model="claude-sonnet-4-5",
            content=[
                TextBlock(text="Delegating."),
                ToolUseBlock(id=tool_id, name=tool_name, input=tool_input),
            ],
        ),
        UserMessage(
            content=[ToolResultBlock(tool_use_id=tool_id, content=result, is_error=is_error)]
        ),
    ]


@pytest.fixture
def collector(tmp_path: Path) -> AgentMetricsCollector:
    return AgentMetricsCollector(project_name="test-project", metrics_dir=tmp_path)


async def test_run_agent_session_records_agent_tool_delegation(tmp_path, collector):
    """An Agent tool_use in the production session loop becomes a per-agent event."""
    session_id = collector.start_session(session_type="continuation")
    client = _client(
        _delegation(
            "toolu_1",
            {
                "subagent_type": "coding",
                "description": "Implement AI-51",
                "prompt": "Work on AI-51: add the login form",
            },
            result="Committed abc1234",
        )
    )

    result = await run_agent_session(
        client, "go", tmp_path, session_id=session_id, metrics_collector=collector
    )

    assert result.status == SESSION_CONTINUE
    events = collector.get_state()["events"]
    assert len(events) == 1
    event = events[0]
    assert event["agent_name"] == "coding"
    assert event["ticket_key"] == "AI-51"
    assert event["status"] == "success"
    assert event["session_id"] == session_id
    assert collector.get_state()["agents"]["coding"]["total_invocations"] == 1


async def test_run_agent_session_records_legacy_task_tool(tmp_path, collector):
    """The old Task tool name and agent/task input keys are still recognised."""
    session_id = collector.start_session(session_type="continuation")
    client = _client(
        _delegation(
            "toolu_2",
            {"agent": "github", "task": "Open PR for HS-12"},
            tool_name="Task",
        )
    )

    await run_agent_session(
        client, "go", tmp_path, session_id=session_id, metrics_collector=collector
    )

    [event] = collector.get_state()["events"]
    assert event["agent_name"] == "github"
    assert event["ticket_key"] == "HS-12"


async def test_run_agent_session_records_failed_delegation(tmp_path, collector):
    session_id = collector.start_session(session_type="continuation")
    client = _client(
        _delegation(
            "toolu_3",
            {"subagent_type": "linear", "prompt": "Move AI-7 to Done"},
            result="Linear API unavailable",
            is_error=True,
        )
    )

    await run_agent_session(
        client, "go", tmp_path, session_id=session_id, metrics_collector=collector
    )

    [event] = collector.get_state()["events"]
    assert event["status"] == "error"
    assert "Linear API unavailable" in event["error_message"]


async def test_non_delegation_tools_are_not_recorded(tmp_path, collector):
    session_id = collector.start_session(session_type="continuation")
    client = _client(
        _delegation("toolu_4", {"command": "ls"}, tool_name="Bash")
    )

    await run_agent_session(
        client, "go", tmp_path, session_id=session_id, metrics_collector=collector
    )

    assert collector.get_state()["events"] == []


async def test_run_agent_session_without_collector_is_unchanged(tmp_path):
    """Callers that pass no collector keep the old behaviour and signal handling."""
    messages = _delegation("toolu_5", {"subagent_type": "coding", "prompt": "AI-1"})
    messages.append(AssistantMessage(model="m", content=[TextBlock(text="PROJECT_COMPLETE: ok")]))

    result = await run_agent_session(_client(messages), "go", tmp_path)

    assert result.status == SESSION_COMPLETE
    assert not (tmp_path / ".agent_metrics.json").exists()


async def test_collector_failure_does_not_break_session(tmp_path):
    broken = MagicMock()
    broken.track_agent.side_effect = RuntimeError("disk full")
    client = _client(_delegation("toolu_6", {"subagent_type": "coding", "prompt": "AI-2"}))

    result = await run_agent_session(
        client, "go", tmp_path, session_id="s1", metrics_collector=broken
    )

    assert result.status == SESSION_CONTINUE
    broken.track_agent.assert_called_once()


async def test_run_tracked_agent_session_wraps_a_metrics_session(tmp_path):
    """The daemon helper starts and ends a session around the delegation events."""
    collector = create_metrics_collector(tmp_path)
    assert collector is not None
    client = _client(
        _delegation("toolu_7", {"subagent_type": "coding", "prompt": "Work on AI-9"})
    )

    result = await run_tracked_agent_session(
        client, "go", tmp_path, collector, "continuation"
    )

    assert result.status == SESSION_CONTINUE
    state = collector.get_state()
    [session] = state["sessions"]
    [event] = state["events"]
    assert session["session_type"] == "continuation"
    assert session["status"] == "continue"
    assert session["agents_invoked"] == ["coding"]
    assert "AI-9" in session["tickets_worked"]
    assert event["session_id"] == session["session_id"]


async def test_run_tracked_agent_session_ends_session_on_exception(tmp_path, collector):
    client = MagicMock()
    client.query = AsyncMock(side_effect=RuntimeError("boom"))

    result = await run_tracked_agent_session(client, "go", tmp_path, collector, "initializer")

    assert result.status == "error"
    [session] = collector.get_state()["sessions"]
    assert session["status"] == "error"
    assert collector._active_sessions == {}


async def test_run_tracked_agent_session_without_collector(tmp_path):
    client = _client([AssistantMessage(model="m", content=[TextBlock(text="hi")])])

    result = await run_tracked_agent_session(client, "go", tmp_path, None, "continuation")

    assert result.status == SESSION_CONTINUE


async def test_orchestrated_session_recognises_agent_tool(tmp_path, collector):
    session_id = collector.start_session(session_type="continuation")
    client = _client(
        _delegation("toolu_8", {"subagent_type": "slack", "prompt": "Announce AI-3"})
    )

    await run_orchestrated_session(
        client, tmp_path, session_id=session_id, metrics_collector=collector
    )

    [event] = collector.get_state()["events"]
    assert event["agent_name"] == "slack"
    assert event["ticket_key"] == "AI-3"


def test_parse_delegation_input_shapes():
    # prompt wins over description, so its ticket key is the one recorded
    assert parse_delegation_input(
        {"subagent_type": "coding", "description": "Follow-up to AI-3", "prompt": "Fix AI-4"}
    ) == ("coding", "Fix AI-4")
    assert parse_delegation_input({"subagent_type": "coding", "description": "Fix AI-8"}) == (
        "coding",
        "Fix AI-8",
    )
    assert parse_delegation_input({"agent": "linear", "task": "AI-5"}) == ("linear", "AI-5")
    assert parse_delegation_input(
        {"agent": "coding", "task": "AI-10", "prompt": "AI-11", "description": "AI-12"}
    ) == ("coding", "AI-10")
    assert parse_delegation_input({}) == ("unknown", "")
    assert parse_delegation_input("not a dict") == ("unknown", "")


def test_tracker_disabled_without_session_id(collector):
    tracker = DelegationTracker(collector, None)
    for msg in _delegation("toolu_9", {"subagent_type": "coding", "prompt": "AI-6"}):
        tracker.handle_message(msg)
    assert tracker.active == {}
    assert collector.get_state()["events"] == []


def test_extract_token_counts_reads_dict_usage():
    msg = MagicMock(spec=["usage"])
    msg.usage = {"input_tokens": 12, "output_tokens": 34}
    assert extract_token_counts(msg) == (12, 34)
