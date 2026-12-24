# Agent status dashboard

A live view of what a team of AI coding agents is doing, what it costs and how well each agent performs. It shows the numbers in a terminal, as JSON and in a browser page.

The repository began life as the Agent Engineers harness: an orchestrator that hands tickets to specialised Claude agents (Linear, coding, GitHub, pull request review, Slack) and to bridges for other model providers. The harness code is still here, and the dashboard is built into it. Agent Engineers itself is retired as a platform and its repository is archived, so treat this repository as the home of the dashboard and of the harness code the dashboard reads from.

It is for the person who runs agents and wants to answer plain questions. Which agent is busy? How many tokens and dollars has each one used? Which ones succeed, which ones fail, and on what kind of work?

## What you get

- Per-agent counts of invocations, successes and failures, with token use and estimated cost in US dollars.
- Artifacts each agent produced: commits, pull requests, files, tests and issues.
- Gamification: experience points, levels, success streaks and achievement badges, plus a leaderboard.
- Strengths and weaknesses per agent, derived from success rate, speed and cost.
- Three ways to look at it: a terminal dashboard, a JSON dump and a web page backed by a small HTTP and WebSocket server.

## Status

- Last commit on `main` in this clone: 17 December 2026. The most recent work records delegation metrics on the `run_agent_session` and daemon path, and adds Dependabot updates.
- Python 3.11 is the version CI uses (`.github/workflows/ci.yml`) and the ruff target (`pyproject.toml`).
- Dependencies are pinned and hashed in `requirements.txt`, generated from `requirements.in`. That file pins `claude-agent-sdk==0.2.193`.
- License: MIT, see [LICENSE](LICENSE).

## Where it fits

This repository is one piece of a wider agent platform. The migration plan lives in `agent-control-plane-infra`, the runtime in `openclaw-ecc-orchestrator`, and the research tooling in `research-mcp`. Nothing in this repository calls those projects. The dashboard reads one file of metrics, so any runner that writes that file in the same format can feed it.

## Quick start

You need Python 3.11 or newer. The commands below show the dashboard without running any agent, so no credentials are involved.

```bash
git clone https://github.com/kennylhilljr/agent-status-dashboard.git
cd agent-status-dashboard
python3 -m venv .venv && source .venv/bin/activate
python3 -m pip install --require-hashes -r requirements.txt
```

Terminal views read `.agent_metrics.json`. Look at the options first:

```bash
python3 scripts/cli.py --help
```

With a metrics file in place, these work:

```bash
python3 scripts/cli.py --once                 # one dashboard frame
python3 scripts/cli.py                        # live view, refreshes every 500 ms
python3 scripts/cli.py --json                 # metrics as JSON on stdout
python3 scripts/cli.py --agent coding         # detail for one agent
python3 scripts/cli.py --leaderboard --once   # ranking by XP
python3 scripts/cli.py --achievements --once  # achievement view
```

Without a metrics file the CLI prints `Metrics file not found or invalid`. Point it at another folder with `--metrics-dir`.

To serve the web page and the API:

```bash
python3 dashboard_server.py --metrics-dir /path/to/folder/with/metrics
```

The server listens on `127.0.0.1:8080` by default. Open `http://localhost:8080/` in a browser. The page calls the origin it was loaded from, so another `--port` or `--host` needs no edit. Live updates from a non-loopback origin (for example `http://dashboard.example.com:8080`) work only if that origin is listed in `CORS_ALLOWED_ORIGINS`. The page cannot supply a token: when `DASHBOARD_API_TOKEN` is set, which a non-loopback `--host` requires, it loads but shows that a token is required instead of data. Run `python3 dashboard_server.py --help` for `--port`, `--host`, `--metrics-dir` and `--project-name`.

| Endpoint | Returns |
|---|---|
| `GET /` | The dashboard page, always open |
| `GET /health` | Health check, always open |
| `GET /api/metrics` | The full dashboard state |
| `GET /api/agents/<name>` | One agent profile, with recent events when `include_events` is set |
| `WS /ws` | Live metrics stream |

```bash
curl http://localhost:8080/api/metrics
```

## How it works

Agent sessions emit events: a delegation starts, ends or fails. `AgentMetricsCollector` (`agent_metrics_collector.py`) records each event with timing, tokens, cost and artifacts, then updates the per-agent profile, including XP, level, achievements and strengths. `MetricsStore` (`metrics_store.py`) saves everything to `.agent_metrics.json`, with a `.agent_metrics.json.bak` backup beside it. The CLI and the server both read that file.

`agent.py` and `agents/orchestrator.py` create the collector and feed it. The data types are described in `metrics.py` and in the Agent Status Dashboard section of `CLAUDE.md`.

## Layout

| Path | Purpose |
|---|---|
| `scripts/cli.py` | Unified terminal dashboard (live, `--once`, `--json`, agent, leaderboard, achievements) |
| `scripts/dashboard.py`, `agent_detail.py`, `leaderboard.py`, `achievements.py` | Renderers used by the CLI |
| `dashboard_server.py`, `dashboard.html` | HTTP and WebSocket server and the browser page |
| `metrics.py`, `metrics_store.py`, `agent_metrics_collector.py` | Data types, storage and the collector |
| `xp_calculations.py`, `achievements.py`, `strengths_weaknesses.py` | Gamification and analysis rules |
| `agent.py`, `client.py`, `agents/`, `prompts/` | The agent harness the dashboard is wired into |
| `bridges/` | Bridges to ChatGPT, Gemini, Groq, KIMI and Windsurf |
| `daemon/`, `scripts/daemon.py`, `scripts/daemon_v2.py` | Ticket-polling daemons and a control plane |
| `security.py` | Allowlist check for shell commands the agents run |
| `tests/` | pytest suite, including browser tests |
| `docs/` | Reports from earlier tickets and the [AI provider reference](docs/ai-providers.md) |
| `specs/agent_status_dashboard.md` | The original feature spec |

The root folder also holds many dated verification reports and test output files (`VERIFICATION_REPORT.md`, `FINAL_REPORT_AI-62.txt` and similar). They are history from past tickets, not documentation of the current code.

## Running the agent harness

The harness is optional. It needs the Claude Code CLI, Node.js, an Arcade API key and gateway, and it makes live calls to Linear, GitHub and Slack. Read `CLAUDE.md` before running it.

```bash
cp .env.example .env     # then fill in the values yourself
python3 scripts/authorize_arcade.py
python3 scripts/autonomous_agent_demo.py --project-dir my-app --max-iterations 3
```

`scripts/autonomous_agent_demo.py` was not run while writing this README, because it needs the Agent SDK and live credentials.

## Configuration

The server and CLI need no settings on a local machine. Variable names only:

- `DASHBOARD_API_TOKEN`: when set, `/api/*` and `/ws` require `Authorization: Bearer <token>`. On a loopback host it is optional. With a non-loopback `--host` such as `0.0.0.0`, the server refuses to start without it.
- `CORS_ALLOWED_ORIGINS`: allowed browser origins. The default is localhost.

The harness reads, among others, `ARCADE_API_KEY`, `ARCADE_GATEWAY_SLUG`, `ARCADE_USER_ID`, `GENERATIONS_BASE_PATH`, `GITHUB_REPO`, `SLACK_CHANNEL`, `ORCHESTRATOR_MODEL` and one `<AGENT>_AGENT_MODEL` variable per agent. `.env.example` and the table in `CLAUDE.md` list the rest. Provider settings are in [docs/ai-providers.md](docs/ai-providers.md).

## Safety notes

- The server binds to localhost by default and refuses a public bind without a token. `/ws` rejects browser origins that are not allowed.
- Agents run shell commands only through the allowlist in `security.py`, inside a sandbox configured per generated project.
- Never commit `.env`. Keep tokens and API keys in the environment.
- Some docs and bridges still mention KIMI. Treat KIMI as retired in the wider platform until the code here is cleaned up.

## Tests and checks

CI runs `ruff check .` and `python3 -m pytest` on Python 3.11 for every pull request and push to `main`. The tests need no provider credentials.

```bash
python3 -m pip install --require-hashes -r requirements.txt
python3 -m pip check
python3 -m playwright install chromium
ruff check .
python3 -m pytest
```

On Linux, CI installs Chromium with `python3 -m playwright install --with-deps chromium`, which uses `sudo apt-get`. Browser tests start their own server on a free port.

`requirements.in` is the only hand-edited dependency list. After changing it, regenerate the lock on Python 3.11:

```bash
python3 -m pip install pip-tools==7.7.0
pip-compile --generate-hashes --strip-extras --output-file=requirements.txt requirements.in
```

## Contributing

Open a pull request against `main`. Keep ruff clean (line length 100) and add tests for new behaviour. `CLAUDE.md` describes conventions and how to add an agent or an allowed shell command.

## License

MIT. See [LICENSE](LICENSE).
