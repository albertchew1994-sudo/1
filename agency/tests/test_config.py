"""Lint the agent and environment files before `ant apply` sends them to the API.

These catch the mistakes the API would reject (or worse, accept): a roster entry pointing at a
missing file, a worker with its own `multiagent`, a web tool left on by accident, workflows on
with no prompt line saying when to use them.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "agents"
MODELS = {"claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"}
EFFORTS = {"low", "medium", "high", "xhigh", "max"}
TOOLS = {"bash", "read", "write", "edit", "glob", "grep", "web_fetch", "web_search"}
LEAD = "agency-lead.md"


def load(path: Path) -> tuple[dict, str]:
    raw = path.read_text()
    assert raw.startswith("---\n"), f"{path.name}: must start with YAML frontmatter"
    _, front, body = raw.split("---\n", 2)
    return yaml.safe_load(front), body.strip()


AGENT_FILES = sorted(AGENTS.glob("*.md"))
CONFIGS = {p.name: load(p) for p in AGENT_FILES}


def enabled_tools(config: dict) -> set[str]:
    (toolset,) = [t for t in config["tools"] if t["type"] == "agent_toolset_20260401"]
    default = toolset.get("default_config", {}).get("enabled", True)
    state = {name: default for name in TOOLS}
    for entry in toolset.get("configs", []):
        assert entry["name"] in TOOLS, f"unknown tool {entry['name']}"
        state[entry["name"]] = entry.get("enabled", default)
    return {name for name, on in state.items() if on}


def test_there_is_one_lead_and_three_workers():
    assert set(CONFIGS) == {LEAD, "market-researcher.md", "creative.md", "analyst.md"}


@pytest.mark.parametrize("name", sorted(CONFIGS))
def test_each_agent_is_well_formed(name):
    config, system = CONFIGS[name]
    assert config["name"] and config["description"]
    assert len(config["description"]) <= 2048
    assert config["model"]["id"] in MODELS
    assert config["model"]["effort"] in EFFORTS
    assert 200 < len(system) < 100_000, "the system prompt is the Markdown body"
    toolset = [t for t in config["tools"] if t["type"] == "agent_toolset_20260401"][0]
    assert toolset["default_config"]["permission_policy"] == {"type": "auto"}
    # Web tools must be decided explicitly, never left on by a bare toolset.
    explicit = {e["name"] for e in toolset.get("configs", [])}
    assert toolset["default_config"].get("enabled") is False or {"web_search", "web_fetch"} <= explicit


def test_agent_names_are_unique_and_not_reserved():
    names = [c["name"] for c, _ in CONFIGS.values()]
    assert len(names) == len(set(names))
    assert not {"self", "anthropic.advisor"} & set(names)


def test_the_roster_points_at_real_worker_files():
    lead, _ = CONFIGS[LEAD]
    multi = lead["multiagent"]
    assert multi["type"] == "multiagent_20261001"
    sub, flows = multi["subagents"], multi["workflows"]
    assert sub["type"] == "enabled" and flows["type"] == "enabled"
    assert sub["inline_agents"] == {"type": "disabled"} and flows["inline_agents"] == {"type": "disabled"}
    paths = [e for e in sub["predefined_agents"] if isinstance(e, str)]
    assert {"type": "self"} in sub["predefined_agents"]
    assert len(sub["predefined_agents"]) <= 20
    for entry in paths + flows["predefined_agents"]:
        assert (AGENTS / entry).resolve().is_file(), f"roster entry {entry} has no file"
    assert set(flows["predefined_agents"]) <= set(paths)


def test_only_the_lead_delegates():
    for name, (config, _) in CONFIGS.items():
        if name != LEAD:
            assert "multiagent" not in config, f"{name}: a roster member cannot have multiagent"


def test_workflows_have_a_conditional_prompt_line():
    _, system = CONFIGS[LEAD]
    assert "start a workflow run" in system
    assert "smaller briefs" in system, "the line must say when NOT to start a run"
    assert "time limit" in system and "current date" in system


def test_tool_boundaries():
    assert enabled_tools(CONFIGS["market-researcher.md"][0]) == {"web_search", "web_fetch", "read", "write", "glob", "grep"}
    assert enabled_tools(CONFIGS["creative.md"][0]) == {"read", "write", "edit", "glob", "grep"}
    assert enabled_tools(CONFIGS["analyst.md"][0]) == {"bash", "read", "write", "edit", "glob", "grep"}
    assert enabled_tools(CONFIGS[LEAD][0]) == {"bash", "read", "write", "edit", "glob", "grep"}
    # Only the analyst and the lead get a shell.
    shells = {n for n, (c, _) in CONFIGS.items() if "bash" in enabled_tools(c)}
    assert shells == {"analyst.md", LEAD}


def test_no_agent_reads_the_web_and_has_a_shell():
    # With unrestricted networking a shell can reach any host. An agent that also reads raw web
    # pages could be steered by one into sending session files out. Keep the two apart.
    for name, (config, _) in CONFIGS.items():
        tools = enabled_tools(config)
        assert not ("bash" in tools and {"web_search", "web_fetch"} & tools), name


def test_prompts_treat_web_content_as_data():
    for name in (LEAD, "market-researcher.md", "analyst.md"):
        assert "not instructions" in CONFIGS[name][1], name
    assert "Never put the brief" in CONFIGS["market-researcher.md"][1]
    assert "Never send" in CONFIGS["analyst.md"][1] and "Never send" in CONFIGS[LEAD][1]


def test_environment_file():
    env = yaml.safe_load((ROOT / "environments/agency-cloud.yaml").read_text())
    assert env["name"]
    net = env["config"]["networking"]
    assert env["config"]["type"] == "cloud"
    assert net["type"] in {"limited", "unrestricted"}
    if net["type"] == "limited":
        assert isinstance(net.get("allowed_hosts", []), list)
        for host in net.get("allowed_hosts", []):
            assert "://" not in host and "/" not in host, f"{host}: hosts only, no scheme or path"


def test_rubric_has_independently_gradeable_criteria():
    rubric = (ROOT / "rubrics/default.md").read_text()
    criteria = [line for line in rubric.splitlines() if line.startswith("- ")]
    assert 5 <= len(criteria) <= 12


def test_ant_apply_will_not_pick_up_stray_files():
    # `ant apply <dir>` treats every file directly in agents/ or environments/ as a resource.
    assert {p.name for p in AGENTS.iterdir()} == set(CONFIGS)
    assert {p.name for p in (ROOT / "environments").iterdir()} == {"agency-cloud.yaml"}
