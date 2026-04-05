# Chapter 10 — Capstone: Real External System

## What You'll Learn

The full harness in action, plugged into a real external system: GitHub. The agent can search a codebase, fix a bug, and create a GitHub issue — all through the harness you built line by line.

## What Changed from ch09

- **GitHub API tool**: create issues, list PRs, search code
- **All previous lessons applied**: safety gates, error recovery, context management, persistence, observation loop, caching
- **Complete harness**: every chapter's lesson, assembled into one working agent

## How to Run

```bash
pip install anthropic
export ANTHROPIC_API_KEY="sk-ant-xxxxx"
# Optional: export GITHUB_TOKEN="ghp_xxxxx" for GitHub API access
python nano_harness.py
```

Try: "List my GitHub repos" or "Search for open issues in a repo"

## Key Concepts

- **Real-world integration**: the harness talks to a real external API
- **Full stack**: everything from ch01–ch09, working together
- **You built this**: every line of the harness is explainable

## What You've Learned

1. **ch01**: The bare conversation loop
2. **ch02**: Adding tool execution
3. **ch03**: Input validation
4. **ch04**: Error recovery and retries
5. **ch05**: Context window management
6. **ch06**: Safety gates
7. **ch07**: Multi-tool orchestration
8. **ch08**: The observation loop
9. **ch09**: Persistent state
10. **ch10**: Putting it all together with a real external system

You now understand every layer of an AI agent harness. Go build something amazing.
