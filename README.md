# 🛠️ nano_harness — Build Your Own AI Harness

> "The LLM is the brain. Everything else — the harness — is what makes it actually work."

A hands-on, chapter-by-chapter Python tutorial that teaches you to build the **harness around an AI agent** from scratch. No LangChain. No frameworks. No magic. Just Python stdlib and an LLM API key.

Inspired by [Build Your Own Coding Agent](https://github.com/optimalone/build-your-own-coding-agent).

## What You'll Build

A complete agent harness — the glue between an LLM and the real world — that can:

- **Dispatch tools** (shell commands, file I/O, API calls)
- **Recover from errors** automatically (retries, backoff, error classification)
- **Manage context** (token counting, sliding windows, summarization)
- **Enforce safety** (approval gates, sandbox mode, destructive action detection)
- **Orchestrate multiple tools** in coordination
- **Observe and self-repair** (run → check → fix loops)
- **Persist state** across sessions

## Why This Exists

Every AI agent tutorial shows you how to call an LLM. Almost none show you how to make it *reliable*. The harness — error handling, retries, context management, safety gates — is the unglamorous 90% that separates a toy demo from something you'd actually trust.

This project teaches that 90%.

## Chapter Arc

| Chapter | Title | Lines | What You Learn |
|---------|-------|-------|----------------|
| [ch01](ch01/) | The Bare Loop | ~50 | Raw LLM conversation — no tools, no harness. Just the brain. |
| [ch02](ch02/) | First Tool: Exec | ~80 | Add `exec(command)` — the agent gains hands. |
| [ch03](ch03/) | Tool Schema & Validation | ~90 | Input validation, structured errors, self-correction. |
| [ch04](ch04/) | Error Recovery & Retries | ~100 | Exponential backoff, idempotency, error classification. |
| [ch05](ch05/) | Context Window Management | ~110 | Token counting, sliding windows, summarization. |
| [ch06](ch06/) | The Safety Harness | ~120 | Approval gates, sandbox mode, destructive action detection. |
| [ch07](ch07/) | Multi-Tool Orchestration | ~130 | Multiple coordinated tools, chaining, parallel execution. |
| [ch08](ch08/) | The Observation Loop | ~150 | Run → observe → fix → retry. Agent self-repair. |
| [ch09](ch09/) | Persistent State | ~160 | Save/load history, tool result caching, state files. |
| [ch10](ch10/) | Capstone: Real External System | ~200 | GitHub API integration. A complete harness in action. |

Each chapter is **self-contained** and **accumulative** — ch05 contains everything from ch01–ch04 plus new code.

## Quick Start

```bash
# Clone or copy the project
cd nano-harness

# Install the only dependency (the LLM SDK)
pip install anthropic

# Set your API key
cp .env.example .env
# Edit .env with your Anthropic API key

# Run any chapter
cd ch01 && python nano_harness.py
cd ch02 && python nano_harness.py
# ...etc
```

## Requirements

- **Python 3.10+**
- **anthropic** SDK (`pip install anthropic`)
- An Anthropic API key ([get one here](https://console.anthropic.com/))
- That's it. Everything else is stdlib.

## Philosophy

1. **Zero magic** — no frameworks, no abstraction layers, no "import everything"
2. **Every line explainable** — comments teach *why*, not just *what*
3. **Show the pain** — early chapters demonstrate what goes wrong without proper harnessing
4. **Real tool calls** — actual Anthropic `tool_use` format, not simulated
5. **The brain is pluggable** — swap Claude for GPT with 3 lines by ch04

## License

MIT
