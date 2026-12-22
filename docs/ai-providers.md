# AI provider reference

This page holds the provider notes that used to sit in the README. They describe the bridges in `bridges/` and the standalone CLIs in `scripts/`. Model names, context sizes and prices were written earlier and have not been re-checked, so confirm them with each provider before relying on them. The wider platform has retired KIMI as a runner; the bridge code for it remains in this repository and is documented here for reference.

Your Claude Engineer orchestrates across six AI providers. Each provider has distinct models, authentication methods, strengths, and trade-offs.

### Claude (Anthropic), Primary Provider

Claude is the backbone of the system. The orchestrator, all workflow agents, and the host process for AI provider agents all run on Claude models via the Claude Agent SDK.

#### Available Models

| Model | Model ID | Best For | Context Window | Relative Cost |
|-------|----------|----------|----------------|---------------|
| **Haiku** | `claude-haiku-4-5-20251001` | Fast coordination, simple delegation, status checks | 200K tokens | Low |
| **Sonnet** | `claude-sonnet-4-5-20250929` | Code implementation, PR review, balanced reasoning | 200K tokens | Medium |
| **Opus** | `claude-opus-4-6` | Complex architecture decisions, large refactors | 200K tokens | High |

#### Authentication

Claude authenticates via the Claude Agent SDK using `CLAUDE_CODE_OAUTH_TOKEN` or the Claude Code CLI login.

#### Strengths

Extended thinking and step-by-step reasoning
Strong code generation across all languages
Native tool use (file operations, bash, MCP) with no bridging overhead
Best-in-class instruction following for agentic workflows
Built-in sandbox and security hook support

#### Considerations

Primary cost driver for the system (all agents run on Claude)
Haiku recommended for coordination agents to minimize cost
Sonnet recommended for code-heavy agents (Coding, PR Reviewer)

#### Configuration

```bash
# Per-agent model selection in .env
ORCHESTRATOR_MODEL=haiku      # haiku | sonnet | opus
LINEAR_AGENT_MODEL=haiku
CODING_AGENT_MODEL=sonnet
GITHUB_AGENT_MODEL=haiku
SLACK_AGENT_MODEL=haiku
```

---

### ChatGPT (OpenAI), Cross-Validation Provider

The ChatGPT agent provides access to OpenAI's model family for cross-validation, second opinions, and tasks where ChatGPT's specific capabilities complement Claude.

#### Available Models

| Model | Best For | Speed | Reasoning | Relative Cost |
|-------|----------|-------|-----------|---------------|
| **GPT-4o** (default) | General tasks, vision, fast responses | Fast | Good | Medium |
| **o1** | Complex reasoning, math, formal logic | Slow | Excellent | High |
| **o3-mini** | Balanced reasoning at lower cost | Medium | Good | Low |
| **o4-mini** | Fast reasoning tasks | Fast | Good | Low |

#### Authentication Modes

| Mode | Env Var | How It Works | Cost |
|------|---------|--------------|------|
| **Codex OAuth** (default) | `CHATGPT_AUTH_TYPE=codex-oauth` | OpenAI SDK + API key from Codex CLI sign-in | Per-token (monitor at platform.openai.com/usage) |
| **Session Token** | `CHATGPT_AUTH_TYPE=session-token` | Browser session cookie from chatgpt.com | Zero API cost (uses web subscription) |

#### Strengths

Strong at code review and catching edge cases
o1/o3-mini models excel at mathematical and logical reasoning
Wide ecosystem of fine-tuned models
Session token mode enables zero-cost access via web subscription
Good at generating alternative approaches to a problem

#### Considerations

Requires separate OpenAI account/subscription
Session token auth may break if OpenAI changes their web API
No native tool use in bridge mode, responses are text-only
Adds latency (Claude host agent → OpenAI API → response parsing)

#### Setup

```bash
# Path 1: Codex OAuth (recommended)
npm install -g @openai/codex
codex  # Opens browser for OAuth sign-in
# .env:
CHATGPT_AUTH_TYPE=codex-oauth
CHATGPT_MODEL=gpt-4o

# Path 2: Session Token (zero cost)
# Extract __Secure-next-auth.session-token from browser cookies at chatgpt.com
CHATGPT_AUTH_TYPE=session-token
CHATGPT_SESSION_TOKEN=eyJxxxxxxxxxx
```

#### Standalone CLI

```bash
python scripts/chatgpt_cli.py                    # Interactive REPL
python scripts/chatgpt_cli.py --query "Hello"    # Single query
python scripts/chatgpt_cli.py --model o3-mini    # Specific model
python scripts/chatgpt_cli.py --stream           # Streaming mode
python scripts/chatgpt_cli.py --status           # Check auth status
```

---

### Gemini (Google), Cross-Validation Provider

The Gemini agent provides access to Google's Gemini model family, particularly strong for research-grounded tasks, large-context analysis, and Google ecosystem knowledge.

#### Available Models

| Model | Best For | Speed | Context Window | Relative Cost |
|-------|----------|-------|----------------|---------------|
| **Gemini 2.5 Flash** (default) | General tasks, fast responses | Fast | 1M tokens | Low/Free |
| **Gemini 2.5 Pro** | Complex reasoning, large codebases | Medium | 1M tokens | Medium |
| **Gemini 2.0 Flash** | Quick tasks, legacy compatibility | Fast | 1M tokens | Low/Free |

#### Authentication Modes

| Mode | Env Var | How It Works | Cost |
|------|---------|--------------|------|
| **CLI OAuth** (default) | `GEMINI_AUTH_TYPE=cli-oauth` | Google's official gemini-cli with browser OAuth | Free (60 req/min, 1000 req/day); AI Pro/Ultra removes limits |
| **API Key** | `GEMINI_AUTH_TYPE=api-key` | google-genai SDK + key from AI Studio | Free tier: 60 req/min, 1000 req/day |
| **Vertex AI** | `GEMINI_AUTH_TYPE=vertex-ai` | google-genai SDK + Google Cloud project | Pay-as-you-go |

#### Strengths

Massive 1M token context window, can analyze entire codebases in one pass
Search grounding for research-heavy tasks
Strong multimodal reasoning (images, code, text)
CLI OAuth mode is completely free with generous rate limits
Excellent Google ecosystem knowledge (Android, GCP, Firebase, Flutter)
Three auth paths cover hobbyist (free) to enterprise (Vertex AI) use cases

#### Considerations

CLI OAuth mode uses subprocess calls (slower than SDK)
No native tool use in bridge mode, responses are text-only
Free tier has rate limits (60 req/min, 1000 req/day)
Vertex AI requires Google Cloud project setup

#### Setup

```bash
# Path 1: CLI OAuth (recommended, zero cost)
npm install -g @google/gemini-cli
gemini  # Opens browser for OAuth
# .env:
GEMINI_AUTH_TYPE=cli-oauth
GEMINI_MODEL=gemini-2.5-flash

# Path 2: API Key (simple, free tier)
# Get key from https://aistudio.google.com/app/apikey
GEMINI_AUTH_TYPE=api-key
GOOGLE_API_KEY=AIza...your-key

# Path 3: Vertex AI (enterprise)
GEMINI_AUTH_TYPE=vertex-ai
GOOGLE_CLOUD_PROJECT=my-project-id
GOOGLE_CLOUD_LOCATION=us-central1
```

#### Standalone CLI

```bash
python scripts/gemini_cli.py                          # Interactive REPL
python scripts/gemini_cli.py --query "Hello"          # Single query
python scripts/gemini_cli.py --model gemini-2.5-pro   # Specific model
python scripts/gemini_cli.py --stream                  # Streaming mode
python scripts/gemini_cli.py --status                  # Check auth status
```

---

### Provider Comparison

| Capability | Claude | ChatGPT | Gemini | Groq | KIMI | Windsurf |
|------------|--------|---------|--------|------|------|----------|
| **Role** | Primary | Cross-validation | Cross-validation | Cross-validation | Cross-validation | Parallel coding |
| **Tool use** | Native (SDK) | Text bridge | Text bridge | Text bridge | Text bridge | File-based I/O |
| **Max context** | 200K | 128K (GPT-4o) | 1M | 128K (Llama) | 2M | IDE-managed |
| **Speed** | Fast | Fast | Fast | Ultra-fast (LPU) | Medium | Varies |
| **Free tier** | No | Session token | CLI OAuth + API key | Yes (generous) | No | Free tier |
| **Auth methods** | 1 | 2 | 3 | 1 (API key) | 1 (API key) | 1 (CLI/Docker) |
| **Streaming** | Yes | Yes (Codex OAuth) | Yes (API/Vertex) | Yes | Yes | N/A |
| **Code generation** | Excellent | Excellent | Good | Good (Llama 70B) | Good | IDE-level |
| **Unique strength** | Agentic workflow | Reasoning (o1) | Search grounding | 10-20x speed | 2M context | IDE autonomy |

### When to Use Each Provider

| Scenario | Recommended Provider | Why |
|----------|---------------------|-----|
| Feature implementation | **Claude Sonnet** | Native tool use, strong code gen, agentic workflow |
| Quick coordination | **Claude Haiku** | Fastest, cheapest, good enough for delegation |
| Complex architecture | **Claude Opus** | Deepest reasoning for high-stakes decisions |
| Code review second opinion | **ChatGPT GPT-4o** | Different perspective catches different bugs |
| Mathematical reasoning | **ChatGPT o1** | Best-in-class formal reasoning |
| Large codebase analysis | **Gemini 2.5 Pro** or **KIMI** | 1M-2M token context fits entire projects |
| Research-grounded tasks | **Gemini 2.5 Flash** | Search grounding for up-to-date information |
| Google/Android/GCP tasks | **Gemini** | Native ecosystem knowledge |
| Ultra-fast cross-validation | **Groq Llama 3.3 70B** | 10-20x faster inference on LPU hardware |
| Rapid batch code review | **Groq Llama 3.1 8B** | Instant responses, generous free tier |
| Massive codebase in one pass | **KIMI moonshot-v1-128k** | Up to 2M token context window |
| Chinese/English bilingual | **KIMI** | Native bilingual capabilities |
| Parallel implementation | **Windsurf** | Independent IDE-level coding for comparison |
| Cross-IDE validation | **Windsurf** | Different agent (Cascade) may catch different issues |
| Budget-conscious validation | **Gemini CLI OAuth** or **Groq** | Both have generous free tiers |

---

### Groq, Ultra-Fast Inference Provider

[Groq](https://groq.com) runs open-source models on custom LPU hardware for 10-20x faster inference than GPU-based providers.

#### Available Models

| Model | Best For | Speed | Context |
|-------|----------|-------|---------|
| **Llama 3.3 70B** (default) | General tasks, code gen, reasoning | Fast | 128K tokens |
| **Llama 3.1 8B** | Quick tasks, classification | Ultra-fast | 128K tokens |
| **Mixtral 8x7B** | Code generation, multilingual | Fast | 32K tokens |
| **Gemma 2 9B** | Instruction following, structured output | Fast | 8K tokens |

#### Strengths

10-20x faster inference than GPU-based providers
Open-source models (no vendor lock-in)
Generous free tier for development
Full streaming support
OpenAI-compatible API (uses `openai` Python SDK)

#### Considerations

Open-source models may be less capable than proprietary models on complex tasks
No proprietary models available (only open-source)
Rate limits on free tier

#### Setup

```bash
# Get API key from https://console.groq.com/keys
# .env:
GROQ_API_KEY=gsk_xxxxxxxxxx
GROQ_MODEL=llama-3.3-70b-versatile  # optional, this is the default
```

---

### KIMI (Moonshot AI), Ultra-Long Context Provider

[KIMI](https://kimi.moonshot.cn) by Moonshot AI offers up to 2M token context windows and strong Chinese/English bilingual capabilities.

#### Available Models

| Model | Best For | Context |
|-------|----------|---------|
| **moonshot-v1-auto** (default) | Auto-selects optimal context size | Auto |
| **moonshot-v1-8k** | Short tasks, quick responses | 8K tokens |
| **moonshot-v1-32k** | Medium documents, typical code tasks | 32K tokens |
| **moonshot-v1-128k** | Large files, extensive analysis | 128K tokens |
| **kimi-k2** | Latest model, complex reasoning | Large |

#### Strengths

Massive context windows (up to 2M tokens), analyze entire codebases at once
Strong Chinese/English bilingual capabilities
Good code understanding and generation
OpenAI-compatible API (uses `openai` Python SDK)
Auto context mode optimizes cost

#### Considerations

API key required (no free tier)
Higher latency than Groq on simple tasks
Primarily optimized for Chinese/English

#### Setup

```bash
# Get API key from https://platform.moonshot.cn/console/api-keys
# .env:
KIMI_API_KEY=sk-xxxxxxxxxx  # or MOONSHOT_API_KEY
KIMI_MODEL=moonshot-v1-auto  # optional, this is the default
```

---

### Windsurf (Codeium), Parallel Coding Agent

[Windsurf](https://codeium.com/windsurf) is an AI-powered IDE with its own agentic model (Cascade) that can code autonomously.

#### Execution Modes

| Mode | How It Works | Requirements |
|------|--------------|--------------|
| **CLI** (default) | Runs Windsurf locally in headless mode | Windsurf CLI installed |
| **Docker** | Runs Windsurf in an isolated container | Docker running |

#### Strengths

Full IDE-level coding: file creation, editing, terminal execution
Cascade model provides independent coding perspective
Docker mode for complete isolation
File-based I/O for reliable task communication
Git integration detects changed files automatically

#### Considerations

Slower than API-based bridges (IDE startup overhead)
Requires Windsurf installation or Docker
Output quality depends on task clarity (instructions via file)
Not suited for quick cross-validation (use Groq/ChatGPT for that)

#### Setup 

```bash
# Path 1: CLI mode (default)
# Install Windsurf from https://codeium.com/windsurf
# .env:
WINDSURF_MODE=cli
WINDSURF_TIMEOUT=300  # max seconds per task

# Path 2: Docker mode
# .env:
WINDSURF_MODE=docker
WINDSURF_DOCKER_IMAGE=windsurfinabox:latest
WINDSURF_TIMEOUT=300
```
---
