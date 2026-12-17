"""
Delegation Tracking
===================

Records per-agent delegation events from a Claude Agent SDK message stream.

Both session runners share this code: ``agent.run_agent_session`` (used by the
CLI loop and the daemons) and ``agents.orchestrator.run_orchestrated_session``.
"""

import time
from typing import Any, Final, NamedTuple

from claude_agent_sdk import AssistantMessage, ToolResultBlock, ToolUseBlock, UserMessage

from artifact_detector import get_artifact_detector
from ticket_keys import extract_ticket_key

# Claude Code 2.1.63+ names the subagent tool "Agent"; "Task" is the older name
# and is still accepted as an alias.
DELEGATION_TOOL_NAMES: Final[frozenset[str]] = frozenset({"Agent", "Task"})

# Model recorded for delegation events until the SDK reports the subagent model (AI-51).
DEFAULT_DELEGATION_MODEL: Final[str] = "claude-haiku-4-5"

# Fallback token counts when the SDK message carries no usage metadata.
DEFAULT_TOKEN_COUNTS: Final[tuple[int, int]] = (500, 1000)


def _usage_pair(usage: Any) -> tuple[int, int] | None:
    """Return (input, output) tokens from a usage object or dict, or None."""
    if isinstance(usage, dict):

        def get(key: str) -> Any:
            return usage.get(key)
    else:

        def get(key: str) -> Any:
            return getattr(usage, key, None)

    input_tokens = get("input_tokens")
    if input_tokens is None:
        input_tokens = get("prompt_tokens")
    output_tokens = get("output_tokens")
    if output_tokens is None:
        output_tokens = get("completion_tokens")
    if input_tokens is None or output_tokens is None:
        return None
    return (int(input_tokens), int(output_tokens))


def extract_token_counts(msg: AssistantMessage) -> tuple[int, int]:
    """
    Extract token counts from a Claude SDK AssistantMessage.

    Looks at ``msg.usage`` (dict or object), ``msg.model.usage``, ``msg.metadata``
    and ``msg._usage``, accepting both input/output and prompt/completion names.

    Args:
        msg: AssistantMessage from the Claude SDK

    Returns:
        Tuple of (input_tokens, output_tokens); DEFAULT_TOKEN_COUNTS if unavailable
    """
    try:
        candidates: list[Any] = []
        if getattr(msg, "usage", None):
            candidates.append(msg.usage)
        model_obj = getattr(msg, "model", None)
        if model_obj and hasattr(model_obj, "usage"):
            candidates.append(model_obj.usage)
        metadata = getattr(msg, "metadata", None)
        if metadata and (isinstance(metadata, dict) or hasattr(metadata, "input_tokens")):
            candidates.append(metadata)
        if getattr(msg, "_usage", None):
            candidates.append(msg._usage)

        for usage in candidates:
            pair = _usage_pair(usage)
            if pair is not None:
                return pair
    except (AttributeError, TypeError, ValueError):
        pass

    return DEFAULT_TOKEN_COUNTS


class PendingDelegation(NamedTuple):
    """A delegation whose tool result has not arrived yet."""

    agent_name: str
    ticket_key: str
    task_description: str
    input_tokens: int
    output_tokens: int
    start_time: float


def parse_delegation_input(tool_input: object) -> tuple[str, str]:
    """
    Return (agent_name, task_description) from a subagent tool_use input.

    The SDK's Agent/Task tool sends ``subagent_type``, ``description`` and
    ``prompt``. The older ``agent`` / ``task`` keys are accepted too. The task
    text is the first non-empty of ``task``, ``prompt`` and ``description``.

    Args:
        tool_input: The ``input`` of the ToolUseBlock

    Returns:
        (agent_name, task_description); agent_name is "unknown" when absent
    """
    if not isinstance(tool_input, dict):
        return ("unknown", "")

    agent_name = tool_input.get("subagent_type") or tool_input.get("agent") or "unknown"
    # The full prompt is authoritative; the short description is a fallback.
    task_description = (
        tool_input.get("task") or tool_input.get("prompt") or tool_input.get("description") or ""
    )
    return (str(agent_name), str(task_description))


class DelegationTracker:
    """
    Turns Agent/Task tool_use and tool_result blocks into collector events.

    Feed every message from ``client.receive_response()`` to
    :meth:`handle_message`. Tracking is a no-op unless both a metrics collector
    and a session id are given, and a tracking failure never interrupts the
    session.
    """

    def __init__(self, metrics_collector: Any | None, session_id: str | None) -> None:
        self.metrics_collector = metrics_collector
        self.session_id = session_id
        self.active: dict[str, PendingDelegation] = {}

    @property
    def enabled(self) -> bool:
        """True when delegation events can be recorded."""
        return bool(self.metrics_collector) and bool(self.session_id)

    def handle_message(self, msg: object) -> None:
        """Process one SDK message; ignores anything that is not a delegation."""
        if not self.enabled:
            return
        if isinstance(msg, AssistantMessage):
            self._handle_assistant(msg)
        elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
            for block in msg.content:
                if isinstance(block, ToolResultBlock):
                    self._handle_result(block)

    def _handle_assistant(self, msg: AssistantMessage) -> None:
        delegations = [
            block
            for block in msg.content
            if isinstance(block, ToolUseBlock) and block.name in DELEGATION_TOOL_NAMES
        ]
        if not delegations:
            return

        input_tokens, output_tokens = extract_token_counts(msg)
        for block in delegations:
            try:
                agent_name, task_description = parse_delegation_input(block.input)
                ticket_key = extract_ticket_key(task_description)
                # Record the start time now: track_agent() only runs when the
                # result arrives, so its own clock would measure result handling.
                self.active[block.id] = PendingDelegation(
                    agent_name=agent_name,
                    ticket_key=ticket_key,
                    task_description=task_description,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    start_time=time.time(),
                )
                print(f"   [Delegation tracked: {agent_name} on {ticket_key}]", flush=True)
            except Exception as e:
                print(f"   [Warning: Failed to track delegation: {e}]", flush=True)

    def _handle_result(self, block: ToolResultBlock) -> None:
        pending = self.active.pop(getattr(block, "tool_use_id", None), None)
        if pending is None:
            return

        try:
            is_error = bool(getattr(block, "is_error", False))
            result_content = str(block.content) if block.content is not None else ""

            with self.metrics_collector.track_agent(
                agent_name=pending.agent_name,
                ticket_key=pending.ticket_key,
                model_used=DEFAULT_DELEGATION_MODEL,
                session_id=self.session_id,
                start_time=pending.start_time,
            ) as tracker:
                tracker.add_tokens(
                    input_tokens=pending.input_tokens, output_tokens=pending.output_tokens
                )
                if is_error:
                    tracker.set_error(result_content or "Unknown error")
                else:
                    for artifact in get_artifact_detector().detect_artifacts(
                        agent_name=pending.agent_name,
                        tool_results=result_content,
                        additional_context=pending.task_description,
                    ):
                        tracker.add_artifact(artifact)

            status = "error" if is_error else "success"
            print(f"   [Delegation completed: {pending.agent_name} - {status}]", flush=True)
        except Exception as e:
            print(f"   [Warning: Failed to record delegation: {e}]", flush=True)
