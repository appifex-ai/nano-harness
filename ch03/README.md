# Chapter 3 — Tool Schema & Validation

## What You'll Learn

The LLM doesn't always call tools correctly. Bad inputs cause crashes. This chapter adds input validation so the harness catches bad calls before they reach the system.

## What Changed from ch02

- **Input validation**: check tool inputs against their schemas before execution
- **Structured error responses**: tell the LLM exactly what went wrong so it can self-correct
- **Tool metadata**: description of expected inputs and types

## How to Run

```bash
python nano_harness.py
```

Try: "Run the command" (without specifying which) — watch the LLM get a clear error and correct itself.

## Key Concepts

- **Schema validation**: we define what each tool expects, and check inputs match
- **Self-correcting errors**: when we return a clear error, the LLM often fixes its mistake automatically
- **Why this matters**: without validation, bad inputs cause cryptic Python errors that the LLM can't understand or fix

## What Goes Wrong

The LLM might hallucinate inputs. It might pass `{"cmd": "ls"}` instead of `{"command": "ls"}`. Validation catches this and tells it the right shape.
