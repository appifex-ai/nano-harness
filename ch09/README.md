# Chapter 9 — Persistent State

## What You'll Learn

An agent that forgets everything on restart is a toy. This chapter adds persistence: save conversation history across sessions, cache tool results, and maintain a state file that tracks what the agent has done.

## What Changed from ch08

- **Session persistence**: save/load conversation history to/from JSON
- **Tool result caching**: don't re-run the same command twice in a session
- **Harness state file**: track available tools, task history, and session metadata
- **Session management**: list, resume, and delete saved sessions

## How to Run

```bash
python nano_harness.py
```

Try: "Do some work, then type 'quit'. Run the script again and type 'resume' to pick up where you left off."

## Key Concepts

- **State persistence**: the agent survives restarts
- **Result caching**: avoid redundant work
- **Session identity**: each conversation has an ID and metadata
