"""
Chapter 2 — First Tool: Exec (~80 lines)

We give the agent a single tool: exec(command) — run a shell command.

This is the "hello world" of tool use. The agent can now DO things,
not just talk about them. But with power comes chaos.
"""

import os
import sys
import subprocess


def load_api_key():
    """Read API key from environment or .env file."""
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


# === TOOL DEFINITIONS ===
# Each tool has a name, a description (for the LLM), and a function.
# The schema tells the LLM what inputs the tool expects.
TOOLS = [
    {
        "name": "exec",
        "description": "Run a shell command and return its output. Use this to interact with the system — list files, read contents, check status, etc.",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The shell command to run",
                }
            },
            "required": ["command"],
        },
    }
]


def run_exec(command: str) -> str:
    """Execute a shell command and return stdout + stderr."""
    print(f"  [harness] exec: {command}")
    try:
        result = subprocess.run(
            command, shell=True, capture_output=True, text=True, timeout=30
        )
        # Combine stdout and stderr so the LLM sees everything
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


# Map tool names to their handler functions
TOOL_HANDLERS = {"exec": run_exec}


def process_tool_use(tool_name, tool_input):
    """Route a tool call to the right handler."""
    handler = TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return f"[error] Unknown tool: {tool_name}"
    return handler(**tool_input)


def main():
    from anthropic import Anthropic

    client = Anthropic(api_key=load_api_key())

    SYSTEM_PROMPT = (
        "You are a helpful AI assistant with access to a shell. "
        "You can run commands using the 'exec' tool. "
        "Use it to explore the system, read files, and answer questions. "
        "If a command fails, explain what went wrong and try again."
    )

    messages = []

    print("nano_harness ch02 — First Tool: Exec")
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

        # === THE TOOL USE LOOP ===
        # The LLM might call a tool instead of responding directly.
        # We need to loop: if tool_use → execute → feed result → repeat.
        # The LLM processes the result and either calls another tool or responds.
        while True:
            response = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=1024,
                system=SYSTEM_PROMPT,
                messages=messages,
                tools=TOOLS,  # Tell the LLM what tools are available
            )

            # The response content can be mixed: text + tool_use blocks
            assistant_content = response.content
            messages.append({"role": "assistant", "content": assistant_content})

            # Check if the LLM wants to call any tools
            tool_uses = [block for block in assistant_content if block.type == "tool_use"]

            if not tool_uses:
                # No tools requested — the LLM gave a text response
                # Extract and display it
                for block in assistant_content:
                    if block.type == "text":
                        print(f"Agent: {block.text}\n")
                break  # Back to waiting for user input

            # Execute each tool call and collect results
            for tool_use in tool_uses:
                print(f"  [harness] Tool call: {tool_use.name}({tool_use.input})")
                result = process_tool_use(tool_use.name, tool_use.input)
                print(f"  [harness] Result: {result[:200]}...")
                # Feed the result back so the LLM can process it
                messages.append({
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": tool_use.id,
                            "content": result,
                        }
                    ],
                })

            # Loop back — the LLM will process tool results and decide what's next


if __name__ == "__main__":
    main()
