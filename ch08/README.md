# Chapter 8 — The Observation Loop

## What You'll Learn

This is where harnesses become magical. The agent runs a command, observes the output, and if something went wrong, it *self-corrects* — adjusts the approach and tries again. This is the difference between a script that fails and an agent that persists.

## What Changed from ch07

- **Observation loop**: run → check → fix → retry cycle
- **Max iteration limit**: prevent infinite loops (the agent can't fix forever)
- **Self-repair**: the LLM sees its own errors and decides what to do

## How to Run

```bash
python nano_harness.py
```

Try: "Create a Python script that has a syntax error, then run it and fix it" — watch the agent observe the error and iterate.

## Key Concepts

- **Observe**: the agent examines tool output for errors
- **Orient**: the agent decides whether the output indicates success or failure
- **Decide**: the agent picks a fix strategy
- **Act**: the agent executes the fix
- **OODA loop**: Observe → Orient → Decide → Act — the core of adaptive systems
