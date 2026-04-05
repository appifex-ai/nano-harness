# Chapter 5 — Context Window Management

## What You'll Learn

Context is finite. The LLM has a limited "working memory." Long conversations hit the token limit and the agent starts hallucinating or losing track. This chapter teaches the harness to manage context like RAM management in an OS.

## What Changed from ch04

- **Token counting**: rough character-based estimation of message sizes
- **Sliding window**: keep recent messages, summarize old ones
- **System prompt as persistent context**: the "operating system" that's always loaded

## How to Run

```bash
python nano_harness.py
```

Try having a very long conversation — watch the harness summarize old messages to stay within budget.

## Key Concepts

- **Token budget**: the maximum tokens we'll send to the LLM
- **Sliding window**: keep the most recent messages, drop older ones
- **Summarization trigger**: when we approach the budget, summarize old messages
- **Context is like RAM**: finite, precious, needs management
