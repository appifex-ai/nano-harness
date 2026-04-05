# Chapter 6 — The Safety Harness

## What You'll Learn

Power without safety is a liability. The agent can now run shell commands — which means it can delete files, push code, deploy services. This chapter adds approval gates, sandbox mode, and destructive action detection.

## What Changed from ch05

- **Approval gates**: certain commands require human confirmation before execution
- **Read-only vs read-write classification**: tools know their risk level
- **Destructive action detection**: patterns like `rm`, `git push`, `DROP TABLE`
- **Sandbox mode**: restrict which commands can run

## How to Run

```bash
python nano_harness.py
```

Try: "Delete all .txt files in /tmp" — watch the harness catch it and ask for approval.

## Key Concepts

- **Safety tiers**: safe (auto-approve), risky (ask first), blocked (never allow)
- **Human-in-the-loop**: the harness pauses for approval on dangerous operations
- **Pattern-based detection**: simple string matching catches most destructive patterns
