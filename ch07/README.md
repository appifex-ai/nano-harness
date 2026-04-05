# Chapter 7 — Multi-Tool Orchestration

## What You'll Learn

A single tool is a script. Multiple coordinated tools is an agent. This chapter adds three tools — `exec`, `read_file`, `write_file` — and shows how the agent chains them together (read → modify → write → test).

## What Changed from ch06

- **Multiple tools**: exec, read_file, write_file, search_files
- **Tool chaining**: the agent naturally chains tools (read file → understand → write fix)
- **Parallel-safe detection**: tools that can run simultaneously vs. those that depend on each other

## How to Run

```bash
python nano_harness.py
```

Try: "Create a file called hello.py that prints 'Hello World' and then run it" — watch the agent chain write_file → exec.

## Key Concepts

- **Tool diversity**: different tools for different jobs, like a Swiss Army knife
- **Natural composition**: the LLM figures out tool ordering on its own
- **Safety per-tool**: read-only tools are safe, write tools are risky
