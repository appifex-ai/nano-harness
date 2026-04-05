"""
Chapter 7 — Multi-Tool Orchestration (~130 lines)

A single tool is a script. Multiple coordinated tools is an agent.

Tools in this chapter:
- exec: run shell commands
- read_file: read file contents (safe)
- write_file: write to a file (risky — requires approval)
- search_files: find files matching a pattern (safe)

The LLM chains these naturally: read_file → understand → write_file → exec(test)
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


# === TOOL DEFINITIONS ===

TOOLS = [
    {
        "name": "exec",
        "description": "Run a shell command and return its output. Use for running scripts, testing, system operations.",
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
        "description": "Read the contents of a file. Safe, read-only operation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file to read"},
                "offset": {"type": "integer", "description": "Line number to start from (1-indexed)", "default": 0},
                "limit": {"type": "integer", "description": "Maximum number of lines to read", "default": 100},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Write content to a file. Creates the file if it doesn't exist, overwrites if it does. This is a WRITE operation — it modifies the filesystem.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file to write"},
                "content": {"type": "string", "description": "Content to write to the file"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "search_files",
        "description": "Search for files matching a glob pattern or find text in files using grep-like matching. Safe, read-only.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Glob pattern (e.g., '*.py') or text to search for in files"},
                "path": {"type": "string", "description": "Directory to search in (default: current directory)", "default": "."},
            },
            "required": ["pattern"],
        },
    },
]


# === TOOL HANDLERS ===

def run_exec(command: str) -> str:
    """Run a shell command."""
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
    """Read a file's contents. Safe, read-only."""
    print(f"  [harness] read_file: {path} (offset={offset}, limit={limit})")
    try:
        # Security: prevent reading outside current directory
        abs_path = os.path.abspath(path)
        if not abs_path.startswith(os.path.abspath(".")):
            return f"[error] Cannot read files outside the working directory"

        with open(abs_path, "r") as f:
            lines = f.readlines()

        selected = lines[offset:offset + limit]
        if offset > 0:
            selected = [f"... (showing lines {offset + 1}-{offset + len(selected)} of {len(lines)})\n"] + selected

        return "".join(selected).strip() or "(empty file)"
    except FileNotFoundError:
        return f"[error] File not found: {path}"
    except Exception as e:
        return f"[error] {e}"


def run_write_file(path: str, content: str) -> str:
    """Write content to a file. RISKY — requires confirmation."""
    print(f"  [harness] write_file: {path} ({len(content)} chars)")

    # Safety check: require approval for writes
    print(f"\n  ⚠️  WRITE OPERATION — {path}")
    print(f"  This will {'CREATE' if not os.path.exists(path) else 'OVERWRITE'} the file.")
    print(f"  Content preview: {content[:100]}{'...' if len(content) > 100 else ''}")
    response = input("  Allow? [y/N]: ").strip().lower()
    print()
    if response not in ("y", "yes"):
        return f"[DENIED] User declined write to {path}"

    try:
        abs_path = os.path.abspath(path)
        # Auto-create parent directories
        os.makedirs(os.path.dirname(abs_path) or ".", exist_ok=True)
        with open(abs_path, "w") as f:
            f.write(content)
        return f"Successfully wrote {len(content)} characters to {path}"
    except Exception as e:
        return f"[error] {e}"


def run_search_files(pattern: str, path: str = ".") -> str:
    """Search for files by glob pattern or find text in files."""
    print(f"  [harness] search_files: pattern='{pattern}' path='{path}'")
    try:
        abs_path = os.path.abspath(path)

        # If the pattern contains path separators or wildcards, treat as glob
        if any(c in pattern for c in ("*", "?", "[")):
            matches = glob.glob(os.path.join(abs_path, pattern), recursive=True)
            # Relative paths for cleaner output
            rel_matches = [os.path.relpath(m) for m in matches[:50]]
            if not rel_matches:
                return "No files found matching pattern."
            result = f"Found {len(rel_matches)} files:\n" + "\n".join(rel_matches)
            if len(rel_matches) >= 50:
                result += f"\n... and more (showing first 50)"
            return result

        # Otherwise, search for text in files (grep-like)
        matches = []
        for root, dirs, files in os.walk(abs_path):
            # Skip hidden dirs and common non-source dirs
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__", ".git", "venv")]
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

        if not matches:
            return f"No matches found for '{pattern}' in {path}"
        return f"Found {len(matches)} matches:\n" + "\n".join(matches)
    except Exception as e:
        return f"[error] {e}"


TOOL_HANDLERS = {
    "exec": run_exec,
    "read_file": run_read_file,
    "write_file": run_write_file,
    "search_files": run_search_files,
}


def process_tool_use(tool_name, tool_input):
    """Route tool calls to handlers."""
    handler = TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return f"[error] Unknown tool: {tool_name}"
    return handler(**tool_input)


def main():
    from anthropic import Anthropic

    client = Anthropic(api_key=load_api_key())

    SYSTEM_PROMPT = (
        "You are a helpful AI assistant with access to shell commands and file operations. "
        "You have 4 tools: exec (run commands), read_file (read files), write_file (write files), "
        "search_files (find files or search text). "
        "Chain tools naturally: read a file → understand it → write a fix → test with exec. "
        "Always read a file before modifying it."
    )

    messages = []
    print("nano_harness ch07 — Multi-Tool Orchestration")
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
                max_tokens=2048,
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
