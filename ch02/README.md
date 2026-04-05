# Chapter 2 — First Tool: Exec

## What You'll Learn

The agent gets its first tool: `exec(command)` — it can now run shell commands.

This is like giving the brain-in-a-jar a pair of hands. Suddenly it can interact with the world. But hands without coordination are dangerous...

## What Changed from ch01

- **Tool registration**: a dictionary mapping tool names to functions
- **Tool schemas**: tells the LLM what tools exist and what inputs they expect
- **Tool use loop**: the LLM can now request tool calls, we execute them, and feed results back

## How to Run

```bash
pip install anthropic
export ANTHROPIC_API_KEY="sk-ant-xxxxx"
python nano_harness.py
```

Try: "List the files in the current directory" or "What's my username?"

## Key Concepts

- **Tool dispatch**: the LLM outputs structured `tool_use` blocks; we run them
- **The tool loop**: LLM may call a tool → we run it → feed result back → LLM continues
- **Why tools need schemas**: the LLM needs to know the *shape* of inputs to call them correctly

## What Goes Wrong

Ask it to: "Delete all files in /tmp" — it'll do it. No warnings. No confirmation. No safety. That's what ch06 fixes. For now, enjoy the power (and the danger).
