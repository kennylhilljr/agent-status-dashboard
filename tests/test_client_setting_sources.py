"""create_client must not load user/project settings or CLAUDE.md into the agent."""

from pathlib import Path

import pytest

import client


def test_create_client_disables_filesystem_setting_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(client, "validate_arcade_config", lambda: None)
    arcade = {"type": "http", "url": "https://example.invalid/mcp"}
    monkeypatch.setattr(client, "_get_cached_arcade_config", lambda: arcade)
    monkeypatch.setattr(client, "_get_cached_orchestrator_prompt", lambda: "prompt")

    sdk_client = client.create_client(project_dir=tmp_path, model="sonnet")

    # SDK 0.1.53+ loads user/project settings when setting_sources is None.
    assert sdk_client.options.setting_sources == []
