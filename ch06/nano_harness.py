"""
Chapter 6 — The Safety Harness (~120 lines)

Power without safety is a liability. The agent can delete files, push code,
deploy services. This chapter adds the seatbelt.

Safety tiers:
- SAFE: auto-execute (ls, cat, pwd, echo, etc.)
- RISKY: require human approval (rm, git push, pip install)
- BLOCKED: never allow (format, dd, mkfs)

The user can toggle sandbox mode to restrict to SAFE only.
"""

import os
import sys
import subprocess
import re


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


# === SAFETY CLASSIFICATION ===

class SafetyTier:
    SAFE = "safe"       # Auto-approve: read-only operations
    RISKY = "risky"     # Requires human approval: writes, deletes, network
    BLOCKED = "blocked"  # Never allow: disk formatting, system destruction


# Patterns that determine safety tier
# We check the base command (first word) against these lists
SAFE_COMMANDS = {
    "ls", "cat", "head", "tail", "pwd", "echo", "date", "whoami", "hostname",
    "uname", "wc", "grep", "find", "which", "type", "file", "stat", "md5",
    "shasum", "env", "printenv", "uptime", "df", "du", "free", "top", "ps",
    "git status", "git log", "git diff", "git branch", "git show",
    "python -c", "python3 -c",
}

RISKY_PATTERNS = [
    r"\brm\b", r"\brmdir\b", r"\bmv\b", r"\bcp\b", r"\bmkdir\b", r"\btouch\b",
    r"\bgit (push|commit|checkout|reset|rebase|merge)\b",
    r"\bpip (install|uninstall)\b", r"\bnpm (install|uninstall)\b",
    r"\bcurl\b.*-X\s*(POST|PUT|DELETE|PATCH)",
    r"\bwget\b",
    r"\bchmod\b", r"\bchown\b",
    r"\bsudo\b",
    r"\bDROP\b", r"\bDELETE\b", r"\bUPDATE\b", r"\bINSERT\b",
    r"\bscp\b", r"\bssh\b",
    r"\bpython.*\.py\b",  # Running Python scripts
    r"\bsh\b", r"\bbash\b",  # Running shell scripts
]

BLOCKED_PATTERNS = [
    r"\bmkfs\b", r"\bformat\b", r"\bdd\b.*of=/dev/", r"\bshutdown\b",
    r"\breboot\b", r"\binit\b\s+0", r"\brm\s+(-[rfRF]+\s+)?/",
    r">\s*/dev/sd", r"\bchmod\s+777\s+/",
]


def classify_command(command: str) -> SafetyTier:
    """
    Classify a shell command into a safety tier.
    We look at the base command first, then check for risky/blocked patterns.
    """
    stripped = command.strip()

    # Check blocked first — these are always denied
    for pattern in BLOCKED_PATTERNS:
        if re.search(pattern, stripped, re.IGNORECASE):
            return SafetyTier.BLOCKED

    # Check if it's a known safe command
    base_cmd = stripped.split()[0] if stripped.split() else ""
    two_word = " ".join(stripped.split()[:2])
    if base_cmd in SAFE_COMMANDS or two_word in SAFE_COMMANDS:
        # But make sure safe commands aren't being abused
        # e.g., "cat /dev/null > /etc/passwd" is NOT safe
        if ">" in stripped or ">>" in stripped:
            return SafetyTier.RISKY
        return SafetyTier.SAFE

    # Check risky patterns
    for pattern in RISKY_PATTERNS:
        if re.search(pattern, stripped, re.IGNORECASE):
            return SafetyTier.RISKY

    # Default: unknown commands are risky
    return SafetyTier.RISKY


def request_approval(command: str) -> bool:
    """Ask the human for approval before running a risky command."""
    print(f"\n  ⚠️  SAFETY GATE — RISKY COMMAND")
    print(f"  Command: {command}")
    print(f"  This command may modify files, access the network, or have side effects.")
    response = input("  Allow? [y/N]: ").strip().lower()
    print()
    return response in ("y", "yes")


# === TOOLS ===

TOOLS = [
    {
        "name": "exec",
        "description": "Run a shell command and return its output. The safety harness will classify commands as safe, risky, or blocked.",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The shell command to run"}
            },
            "required": ["command"],
        },
    }
]


def run_exec(command: str) -> str:
    print(f"  [harness] exec: {command}")

    # Classify the command
    tier = classify_command(command)
    print(f"  [safety] Classified as: {tier}")

    if tier == SafetyTier.BLOCKED:
        return f"[BLOCKED] This command is not allowed for safety reasons: {command}"

    if tier == SafetyTier.RISKY:
        if not request_approval(command):
            return f"[DENIED] User declined to approve command: {command}"

    # SAFE — proceed
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=30)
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

    client = Anthropic(api_key=load_api_key())

    SYSTEM_PROMPT = (
        "You are a helpful AI assistant with shell access. "
        "The safety harness will block dangerous commands and ask for "
        "approval on risky ones. If a command is blocked, explain why "
        "and suggest a safer alternative."
    )

    messages = []
    print("nano_harness ch06 — The Safety Harness")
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

        while True:
            response = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=1024,
                system=SYSTEM_PROMPT,
                messages=messages,
                tools=TOOLS,
            )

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


if __name__ == "__main__":
    main()
