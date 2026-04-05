"""
Chapter 4 — Error Recovery & Retries (~100 lines)

The real world is messy. Commands fail. Networks hiccup. APIs rate-limit.
A good harness absorbs failures so the agent doesn't spiral.

This chapter adds:
- Error classification: transient (retry), permanent (report), fatal (stop)
- Exponential backoff: wait 1s, 2s, 4s, 8s between retries
- Idempotency tracking: remember what commands were already run
- Pluggable brain: swap LLM provider by changing LLM_BACKEND
"""

import os
import sys
import subprocess
import time


def load_api_key():
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
        if os.path.exists(env_path):
            with open(env_path) as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("ANTHROPIC_API_KEY="):
                        key = line.split("=", 1)[1]
                        break
    if not key:
        print("Error: Set ANTHROPIC_API_KEY in environment or .env file")
        sys.exit(1)
    return key


# === ERROR CLASSIFICATION ===
# Not all errors are equal. We classify them so the harness knows what to do.

class ErrorClass:
    TRANSIENT = "transient"   # Network hiccup, rate limit — worth retrying
    PERMANENT = "permanent"   # File not found, bad input — retrying won't help
    FATAL = "fatal"           # Invalid API key, no credits — stop everything


def classify_error(error_str: str) -> ErrorClass:
    """Look at an error message and classify it."""
    error_lower = error_str.lower()
    # Transient: things that might fix themselves
    transient_signals = ["timeout", "rate limit", "429", "503", "connection", "temporary"]
    if any(s in error_lower for s in transient_signals):
        return ErrorClass.TRANSIENT
    # Fatal: things that need human intervention
    fatal_signals = ["invalid api key", "authentication", "401", "403", "insufficient_quota", "credits"]
    if any(s in error_lower for s in fatal_signals):
        return ErrorClass.FATAL
    # Everything else is permanent — the command failed, deal with it
    return ErrorClass.PERMANENT


# === EXPONENTIAL BACKOFF ===
def retry_with_backoff(func, max_retries=3, base_delay=1.0):
    """
    Call func() with exponential backoff on transient errors.
    Returns (success, result_or_error).
    """
    for attempt in range(max_retries + 1):  # +1 because first attempt isn't a retry
        try:
            result = func()
            return True, result
        except Exception as e:
            error_str = str(e)
            error_class = classify_error(error_str)
            print(f"  [harness] Error ({error_class}): {error_str}")

            if error_class == ErrorClass.FATAL:
                return False, f"[fatal] {error_str}. Stopping — human intervention needed."

            if attempt == max_retries:
                return False, f"[error] Failed after {max_retries} retries: {error_str}"

            if error_class == ErrorClass.TRANSIENT:
                delay = base_delay * (2 ** attempt)  # 1s, 2s, 4s...
                print(f"  [harness] Retrying in {delay}s (attempt {attempt + 1}/{max_retries})...")
                time.sleep(delay)
            else:
                # Permanent errors — don't retry, just report
                return False, f"[error] {error_str}"

    return False, "[error] Max retries exceeded"


# === IDEMPOTENCY TRACKING ===
# Some commands should never be re-run (e.g., rm, git push).
# We track command hashes to prevent accidental re-execution.

class IdempotencyTracker:
    """Track which commands have been executed to prevent dangerous re-runs."""

    DESTRUCTIVE_PATTERNS = ["rm ", "rm\t", "git push", "DROP ", "DELETE FROM"]

    def __init__(self):
        self.run_commands = set()  # Hashes of executed commands

    def is_destructive(self, command: str) -> bool:
        """Check if a command is destructive."""
        return any(p in command for p in self.DESTRUCTIVE_PATTERNS)

    def was_run(self, command: str) -> bool:
        """Check if a command was already executed (exact match + hash)."""
        cmd_hash = hash(command.strip())
        return cmd_hash in self.run_commands

    def mark_run(self, command: str):
        """Mark a command as executed."""
        self.run_commands.add(hash(command.strip()))


# === TOOLS ===

TOOLS = [
    {
        "name": "exec",
        "description": "Run a shell command and return its output.",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The shell command to run"}
            },
            "required": ["command"],
        },
    }
]

idempotency = IdempotencyTracker()


def run_exec(command: str) -> str:
    print(f"  [harness] exec: {command}")

    # Check idempotency — was this exact command already run?
    if idempotency.was_run(command):
        return f"[idempotency] This command was already executed. Skipping to prevent duplicate side effects."

    # Flag destructive commands
    if idempotency.is_destructive(command):
        return f"[warning] This looks destructive: '{command}'. Be very sure this is what you want."

    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=30)
        idempotency.mark_run(command)
        output = result.stdout
        if result.stderr:
            output += f"\n[stderr]: {result.stderr}"
        if result.returncode != 0:
            output += f"\n[exit code: {result.returncode}]"
        return output.strip() or "(no output)"
    except subprocess.TimeoutExpired:
        return "[error] Command timed out after 30 seconds"
    except Exception as e:
        return f"[error] {e}"


TOOL_HANDLERS = {"exec": run_exec}


def process_tool_use(tool_name, tool_input):
    handler = TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return f"[error] Unknown tool: {tool_name}"
    return handler(**tool_input)


def main():
    from anthropic import Anthropic

    # === PLUGGABLE BRAIN ===
    # To switch to GPT, change this to OpenAI(api_key=...) and adjust the
    # response parsing below. The harness stays the same.
    client = Anthropic(api_key=load_api_key())

    SYSTEM_PROMPT = (
        "You are a helpful AI assistant with shell access via the 'exec' tool. "
        "If a command fails with a transient error, consider retrying. "
        "If it fails permanently, explain the error and suggest alternatives."
    )

    messages = []
    print("nano_harness ch04 — Error Recovery & Retries")
    print("Type 'quit' to exit.\n")

    while True:
        user_input = input("You: ").strip()
        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            print("Goodbye!")
            break

        messages.append({"role": "user", "content": user_input})
        print("[harness] Sending to LLM...")

        # Use retry_with_backoff for the LLM call itself
        success, response = retry_with_backoff(
            lambda: client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=1024,
                system=SYSTEM_PROMPT,
                messages=messages,
                tools=TOOLS,
            )
        )
        if not success:
            print(f"Agent: {response}\n")
            continue

        while True:
            assistant_content = response.content
            messages.append({"role": "assistant", "content": assistant_content})

            tool_uses = [b for b in assistant_content if b.type == "tool_use"]
            if not tool_uses:
                for block in assistant_content:
                    if block.type == "text":
                        print(f"Agent: {block.text}\n")
                break

            for tool_use in tool_uses:
                print(f"  [harness] Tool call: {tool_use.name}({tool_use.input})")
                result = process_tool_use(tool_use.name, tool_use.input)
                print(f"  [harness] Result: {result[:200]}...")
                messages.append({
                    "role": "user",
                    "content": [{"type": "tool_result", "tool_use_id": tool_use.id, "content": result}],
                })

            # Continue the tool loop
            success, response = retry_with_backoff(
                lambda: client.messages.create(
                    model="claude-sonnet-4-20250514",
                    max_tokens=1024,
                    system=SYSTEM_PROMPT,
                    messages=messages,
                    tools=TOOLS,
                )
            )
            if not success:
                print(f"Agent: {response}\n")
                break


if __name__ == "__main__":
    main()
