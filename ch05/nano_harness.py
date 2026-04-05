"""
Chapter 5 — Context Window Management (~110 lines)

Context is finite. Long conversations overflow the token limit,
causing the agent to hallucinate or lose track.

This chapter adds:
- Token counting (character-based estimate)
- Sliding window: keep recent messages, summarize old ones
- Context budget: the harness decides what fits

Think of it like RAM management: the OS swaps old pages to disk
so the active process has enough memory to work with.
"""

import os
import sys
import subprocess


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


# === TOKEN ESTIMATION ===
# We don't have a tokenizer loaded, so we estimate.
# Rule of thumb: ~4 characters per token for English text.
# This is intentionally rough — good enough for budgeting.

def estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 chars per token."""
    return len(text) // 4


def estimate_message_tokens(message: dict) -> int:
    """Estimate tokens for a single message (including tool results)."""
    content = message.get("content", "")
    if isinstance(content, list):
        # Handle tool_result blocks
        total = 0
        for block in content:
            if isinstance(block, dict):
                total += estimate_tokens(block.get("content", "") or block.get("text", ""))
            else:
                total += estimate_tokens(str(block))
        return total
    return estimate_tokens(str(content))


def estimate_total_tokens(messages: list) -> int:
    """Estimate total tokens across all messages."""
    return sum(estimate_message_tokens(m) for m in messages)


# === CONTEXT MANAGER ===

class ContextManager:
    """
    Manages the conversation context to stay within a token budget.
    
    Strategy:
    1. Always keep the system prompt (set separately, not in messages)
    2. Keep recent messages within budget
    3. When budget is exceeded, summarize old messages into one summary message
    4. The summary becomes the "compressed" older context
    """

    def __init__(self, max_tokens=50000):
        self.max_tokens = max_tokens
        self.summary = None  # Compressed older context

    def manage(self, messages: list) -> list:
        """
        Take the full message list and return a trimmed version
        that fits within the token budget.
        """
        total = estimate_total_tokens(messages)
        print(f"  [context] Current estimate: ~{total} tokens (budget: {self.max_tokens})")

        if total <= self.max_tokens:
            # We're fine — return everything
            # But prepend the summary if we have one
            if self.summary:
                return [{"role": "user", "content": f"[Earlier conversation summary]: {self.summary}"}] + messages
            return messages

        # We're over budget. Summarize older messages, keep recent ones.
        print(f"  [context] Over budget! Compressing older messages...")

        # Keep the last few messages (at least 4) — these are "active" context
        keep_recent = 4
        if len(messages) <= keep_recent:
            return messages

        old_messages = messages[:-keep_recent]
        recent_messages = messages[-keep_recent:]

        # Build a summary of old messages
        old_text = "\n".join(
            f"{'User' if m['role'] == 'user' else 'Agent'}: {str(m.get('content', ''))[:200]}"
            for m in old_messages
        )

        # We'll ask the LLM to summarize later; for now, truncate
        # (ch08 will add a proper LLM-driven summary)
        if len(old_text) > 2000:
            old_text = old_text[:1000] + "\n... [truncated] ..." + old_text[-500:]

        self.summary = old_text
        print(f"  [context] Compressed {len(old_messages)} messages into summary (~{estimate_tokens(old_text)} tokens)")

        return [{"role": "user", "content": f"[Earlier conversation summary]: {old_text}"}] + recent_messages


# === TOOLS (carried forward from ch03) ===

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


def run_exec(command: str) -> str:
    print(f"  [harness] exec: {command}")
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=30)
        output = result.stdout
        if result.stderr:
            output += f"\n[stderr]: {result.stderr}"
        if result.returncode != 0:
            output += f"\n[exit code: {result.returncode}]"
        return output.strip() or "(no output)"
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
    context_manager = ContextManager(max_tokens=50000)

    SYSTEM_PROMPT = (
        "You are a helpful AI assistant with shell access. "
        "Note: earlier conversation may be summarized to manage context. "
        "If you seem to be missing context, ask the user to repeat their request."
    )

    messages = []  # Full history (we trim a copy for API calls)
    print("nano_harness ch05 — Context Window Management")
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

        # Manage context — get a trimmed copy that fits the budget
        managed_messages = context_manager.manage(messages)

        while True:
            response = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=1024,
                system=SYSTEM_PROMPT,
                messages=managed_messages,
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

            # Re-manage context before next LLM call
            managed_messages = context_manager.manage(messages)


if __name__ == "__main__":
    main()
