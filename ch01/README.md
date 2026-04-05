# Chapter 1 — The Bare Loop

## What You'll Learn

This is the raw conversation loop. No tools. No harness. Just a brain talking to a human.

Think of it like this: you've built a brain in a jar. It can think, it can respond, but it has no hands, no eyes, no way to interact with the world. It just... talks.

## What Changed

This is the starting point. Nothing came before it.

## How to Run

```bash
pip install anthropic
export ANTHROPIC_API_KEY="sk-ant-xxxxx"
python nano_harness.py
```

## Key Concepts

- **The conversation loop**: input → process → output → repeat
- **Message history**: every turn is remembered so the LLM has context
- **System prompt**: the "personality" and instructions that are always present
- **Why this isn't enough**: the agent can talk but can't *do* anything. Try asking it to list files — it'll just tell you what it *thinks* might be there, not what's actually there.

## What Goes Wrong

Ask it: "What files are in my current directory?" — it'll guess. It has no tools. It's just a very smart person in a room with no windows.
