"""
Chapter 3 — Tool Schema & Validation (~90 lines)

The LLM doesn't always call tools correctly. We add input validation
to catch bad calls BEFORE they reach the system, and return structured
errors the LLM can understand and self-correct from.

This is the "input sanitization" layer of the harness.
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


TOOLS = [
    {
        "name": "exec",
        "description": "Run a shell command and return its output.",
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


def validate_tool_input(tool_name, tool_input):
    """
    Validate tool inputs against their schema.
    Returns (is_valid, error_message) tuple.
    
    This is a minimal validator — real ones use full JSON Schema.
    The point is to show WHY validation matters, not to implement RFC 6901.
    """
    # Find the tool schema
    tool_def = next((t for t in TOOLS if t["name"] == tool_name), None)
    if not tool_def:
        return False, f"Unknown tool: {tool_name}"

    schema = tool_def["input_schema"]
    required = schema.get("required", [])
    properties = schema.get("properties", {})

    # Check required fields are present
    for field in required:
        if field not in tool_input:
            return False, f"Missing required field: '{field}'. This tool requires: {required}"

    # Check types of provided fields
    for field, value in tool_input.items():
        if field in properties:
            expected_type = properties[field].get("type")
            if expected_type == "string" and not isinstance(value, str):
                return False, f"Field '{field}' must be a string, got {type(value).__name__}"
            if expected_type == "integer" and not isinstance(value, int):
                return False, f"Field '{field}' must be an integer, got {type(value).__name__}"
            if expected_type == "array" and not isinstance(value, list):
                return False, f"Field '{field}' must be an array, got {type(value).__name__}"

    # For exec specifically: reject empty commands
    if tool_name == "exec":
        cmd = tool_input.get("command", "")
        if not cmd.strip():
            return False, "Command cannot be empty"

    return True, None


def run_exec(command: str) -> str:
    """Execute a shell command and return stdout + stderr."""
    print(f"  [harness] exec: {command}")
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
    """Validate inputs first, then route to handler."""
    # === THE VALIDATION GATE ===
    # Before executing ANY tool, we validate its inputs.
    # This catches LLM hallucinations before they become system errors.
    is_valid, error_msg = validate_tool_input(tool_name, tool_input)
    if not is_valid:
        print(f"  [harness] Validation FAILED: {error_msg}")
        return f"[validation error] {error_msg}. Please fix the tool input and try again."

    handler = TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return f"[error] Unknown tool: {tool_name}"
    return handler(**tool_input)


def main():
    from anthropic import Anthropic

    client = Anthropic(api_key=load_api_key())

    SYSTEM_PROMPT = (
        "You are a helpful AI assistant with shell access. "
        "You have ONE tool: exec(command). Use it to interact with the system. "
        "IMPORTANT: Always provide the 'command' parameter as a string. "
        "If you get a validation error, read it carefully and fix your input."
    )

    messages = []
    print("nano_harness ch03 — Tool Schema & Validation")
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
                    "content": [{
                        "type": "tool_result",
                        "tool_use_id": tool_use.id,
                        "content": result,
                    }],
                })


if __name__ == "__main__":
    main()
