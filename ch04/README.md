# Chapter 4 — Error Recovery & Retries

## What You'll Learn

The real world is messy. Commands fail. Networks hiccup. APIs rate-limit. A good harness absorbs these failures so the agent doesn't spiral into confusion.

## What Changed from ch03

- **Exponential backoff**: retry failed operations with increasing delays
- **Error classification**: transient (retry), permanent (report), fatal (stop)
- **Idempotency tracking**: don't re-run destructive commands on retry
- **Pluggable brain**: abstract the LLM call so you can swap Claude for GPT with 3 lines

## How to Run

```bash
python nano_harness.py
```

## Key Concepts

- **Transient errors** — network timeouts, rate limits. Worth retrying.
- **Permanent errors** — "file not found", "permission denied". Retrying won't help.
- **Fatal errors** — invalid API key, out of credits. Stop immediately.
- **Exponential backoff** — wait 1s, then 2s, then 4s. Prevents hammering a failing service.
