"""
Chapter 8 — The Observation Loop (~150 lines)

This is where harnesses become magical. The agent:
1. Runs a command
2. Observes the output
3. If error → decides what to fix → tries again
4. Repeats until success or max iterations

This is the OODA loop: Observe → Orient → Decide → Act

Carries forward: multi-tools, safety gates, context management.
"""

import os
import sys
import subprocess
import glob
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
    },
    {
        "name": "read_file",
        "description": "Read the contents of a file.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file to read"},
                "offset": {"type": "integer", "description": "Start line (1-indexed)", "default": 0},
                "limit": {"type": "integer", "description": "Max lines to read", "default": 100},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Write content to a file. Creates or overwrites.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file"},
                "content": {"type": "string", "description": "Content to write"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "search_files",
        "description": "Search for files by glob pattern or find text in files.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Glob pattern or text to search for"},
                "path": {"type": "string", "description": "Directory to search in", "default": "."},
            },
            "required": ["pattern"],
        },
    },
]


# === TOOL HANDLERS ===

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
    except subprocess.TimeoutExpired:
        return "[error] Command timed out after 30 seconds"
    except Exception as e:
        return f"[error] {e}"


def run_read_file(path: str, offset: int = 0, limit: int = 100) -> str:
    print(f"  [harness] read_file: {path}")
    try:
        abs_path = os.path.abspath(path)
        if not abs_path.startswith(os.path.abspath(".")):
            return "[error] Cannot read outside working directory"
        with open(abs_path, "r") as f:
            lines = f.readlines()
        selected = lines[offset:offset + limit]
        return "".join(selected).strip() or "(empty file)"
    except FileNotFoundError:
        return f"[error] File not found: {path}"
    except Exception as e:
        return f"[error] {e}"


def run_write_file(path: str, content: str) -> str:
    print(f"  [harness] write_file: {path} ({len(content)} chars)")
    # Safety: require approval
    print(f"\n  ⚠️  WRITE: {path}")
    if input("  Allow? [y/N]: ").strip().lower() not in ("y", "yes"):
        return f"[DENIED] Write to {path}"
    try:
        abs_path = os.path.abspath(path)
        os.makedirs(os.path.dirname(abs_path) or ".", exist_ok=True)
        with open(abs_path, "w") as f:
            f.write(content)
        return f"Wrote {len(content)} chars to {path}"
    except Exception as e:
        return f"[error] {e}"


def run_search_files(pattern: str, path: str = ".") -> str:
    print(f"  [harness] search_files: '{pattern}' in '{path}'")
    try:
        abs_path = os.path.abspath(path)
        if any(c in pattern for c in ("*", "?", "[")):
            matches = glob.glob(os.path.join(abs_path, pattern), recursive=True)
            rel = [os.path.relpath(m) for m in matches[:50]]
            return "\n".join(rel) if rel else "No files found."
        matches = []
        for root, dirs, files in os.walk(abs_path):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__", ".git")]
            for fname in files:
                fpath = os.path.join(root, fname)
                try:
                    with open(fpath, "r", errors="ignore") as f:
                        for i, line in enumerate(f, 1):
                            if pattern in line:
                                matches.append(f"{os.path.relpath(fpath)}:{i}: {line.strip()}")
                                if len(matches) >= 30:
                                    break
                except Exception:
                    pass
            if len(matches) >= 30:
                break
        return "\n".join(matches) if matches else f"No matches for '{pattern}'"
    except Exception as e:
        return f"[error] {e}"


TOOL_HANDLERS = {
    "exec": run_exec,
    "read_file": run_read_file,
    "write_file": run_write_file,
    "search_files": run_search_files,
}


def process_tool_use(tool_name, tool_input):
    handler = TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return f"[error] Unknown tool: {tool_name}"
    return handler(**tool_input)


# === THE OBSERVATION LOOP ===

MAX_TOOL_ITERATIONS = 20  # Safety limit to prevent infinite loops


def run_observation_loop(client, system_prompt, messages):
    """
    The observation loop: keep processing tool calls until the agent
    either responds with text (done) or hits the iteration limit.
    
    This is the heart of an adaptive agent — it observes its own output,
    detects errors, and self-corrects.
    """
    iteration = 0

    while iteration < MAX_TOOL_ITERATIONS:
        iteration += 1
        print(f"  [loop] Iteration {iteration}/{MAX_TOOL_ITERATIONS}")

        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2048,
            system=system_prompt,
            messages=messages,
            tools=TOOLS,
        )

        assistant_content = response.content
        messages.append({"role": "assistant", "content": assistant_content})

        tool_uses = [b for b in assistant_content if b.type == "tool_use"]
        if not tool_uses:
            # Agent gave a text response — we're done
            for block in assistant_content:
                if block.type == "text":
                    print(f"Agent: {block.text}\n")
            return True  # Success

        # Execute all tool calls in this round
        has_errors = False
        for tool_use in tool_uses:
            print(f"  [harness] Tool: {tool_use.name}({tool_use.input})")
            result = process_tool_use(tool_use.name, tool_use.input)
            print(f"  [harness] Result: {result[:150]}...")

            # Detect if the result indicates an error
            is_error = any(s in result for s in ("[error]", "[exit code: 1]", "Traceback", "SyntaxError"))
            if is_error:
                has_errors = True
                print(f"  [observe] ⚠️  Error detected — agent will self-correct")

            messages.append({
                "role": "user",
                "content": [{"type": "tool_result", "tool_use_id": tool_use.id, "content": result}],
            })

        # The loop continues naturally: if there were errors,
        # the LLM will see them in the next iteration and try to fix.
        # If no errors, the LLM may call more tools or respond with text.

    print(f"\n  [loop] ⚠️  Max iterations ({MAX_TOOL_ITERATIONS}) reached — stopping")
    return False  # Hit the limit


def main():
    from anthropic import Anthropic

    client = Anthropic(api_key=load_api_key())

    SYSTEM_PROMPT = (
        "You are a helpful AI assistant with shell and file access. "
        "You can observe your own tool outputs and self-correct when things go wrong. "
        "If a command fails, read the error, fix the problem, and try again. "
        "You can iterate up to 20 times per user request. "
        "When you've completed the task successfully, respond with text (no more tools)."
    )

    messages = []
    print("nano_harness ch08 — The Observation Loop")
    print("Type 'quit' to exit.\n")

    while True:
        user_input = input("You: ").strip()
        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            print("Goodbye!")
            break

        messages.append({"role": "user", "content": user_input})
        print("[harness] Processing request...\n")

        # Run the full observation loop for this user request
        success = run_observation_loop(client, SYSTEM_PROMPT, messages)

        if not success:
            messages.append({
                "role": "assistant",
                "content": "[System] Agent hit the iteration limit without completing the task. The user may need to provide more guidance.",
            })


if __name__ == "__main__":
    main()
