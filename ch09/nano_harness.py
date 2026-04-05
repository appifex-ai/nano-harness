"""
Chapter 9 — Persistent State (~160 lines)

An agent that forgets everything on restart is a toy.
Persistence makes it useful.

This chapter adds:
- Save/load conversation history to JSON files
- Tool result caching (don't re-run the same command)
- Session management (resume, list, delete)
- Harness state file tracking metadata

Data directory: .nano_harness_state/ (created in working directory)
"""

import os
import sys
import json
import subprocess
import glob
import hashlib
from datetime import datetime


# === STATE DIRECTORY ===

STATE_DIR = os.path.join(os.getcwd(), ".nano_harness_state")


def ensure_state_dir():
    """Create the state directory if it doesn't exist."""
    os.makedirs(STATE_DIR, exist_ok=True)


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


# === SESSION PERSISTENCE ===

def save_session(session_id: str, messages: list, metadata: dict):
    """Save conversation state to a JSON file."""
    ensure_state_dir()
    session_data = {
        "session_id": session_id,
        "metadata": metadata,
        "messages": serialize_messages(messages),
        "saved_at": datetime.now().isoformat(),
    }
    path = os.path.join(STATE_DIR, f"session_{session_id}.json")
    with open(path, "w") as f:
        json.dump(session_data, f, indent=2)
    print(f"  [state] Session saved: {session_id}")


def load_session(session_id: str):
    """Load conversation state from a JSON file."""
    path = os.path.join(STATE_DIR, f"session_{session_id}.json")
    if not os.path.exists(path):
        return None
    with open(path, "r") as f:
        return json.load(f)


def list_sessions():
    """List all saved sessions."""
    ensure_state_dir()
    sessions = []
    for fname in os.listdir(STATE_DIR):
        if fname.startswith("session_") and fname.endswith(".json"):
            try:
                with open(os.path.join(STATE_DIR, fname)) as f:
                    data = json.load(f)
                sessions.append({
                    "id": data["session_id"],
                    "saved_at": data["saved_at"],
                    "messages": len(data["messages"]),
                })
            except Exception:
                pass
    return sorted(sessions, key=lambda s: s["saved_at"], reverse=True)


def serialize_messages(messages: list) -> list:
    """
    Convert message list to JSON-serializable format.
    Anthropic message objects have .type, .text, .id etc — we extract plain dicts.
    """
    serialized = []
    for msg in messages:
        if isinstance(msg, dict):
            # Already a dict — serialize content blocks
            content = msg.get("content", "")
            if isinstance(content, list):
                new_content = []
                for block in content:
                    if hasattr(block, "model_dump"):
                        new_content.append(block.model_dump())
                    elif isinstance(block, dict):
                        new_content.append(block)
                    else:
                        new_content.append({"type": "text", "text": str(block)})
                serialized.append({"role": msg["role"], "content": new_content})
            else:
                serialized.append({"role": msg["role"], "content": str(content)})
        elif hasattr(msg, "model_dump"):
            serialized.append(msg.model_dump())
        else:
            serialized.append({"role": str(msg.get("role", "unknown")), "content": str(msg)})
    return serialized


# === TOOL RESULT CACHE ===

class ToolCache:
    """Cache tool results to avoid re-running identical commands."""

    def __init__(self, max_size=100):
        self.cache = {}  # hash → result
        self.max_size = max_size

    def _hash(self, tool_name, tool_input):
        """Create a stable hash for a tool call."""
        key = f"{tool_name}:{json.dumps(tool_input, sort_keys=True)}"
        return hashlib.md5(key.encode()).hexdigest()

    def get(self, tool_name, tool_input):
        h = self._hash(tool_name, tool_input)
        if h in self.cache:
            print(f"  [cache] HIT for {tool_name}")
            return self.cache[h]
        return None

    def set(self, tool_name, tool_input, result):
        h = self._hash(tool_name, tool_input)
        # Evict oldest entries if cache is full
        if len(self.cache) >= self.max_size:
            oldest = next(iter(self.cache))
            del self.cache[oldest]
        self.cache[h] = result


tool_cache = ToolCache()


# === TOOLS (same as ch07, with caching) ===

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
                "path": {"type": "string", "description": "Path to the file"},
                "offset": {"type": "integer", "description": "Start line", "default": 0},
                "limit": {"type": "integer", "description": "Max lines", "default": 100},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Write content to a file.",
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
        "description": "Search for files by glob pattern or find text.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Glob pattern or text to search for"},
                "path": {"type": "string", "description": "Directory to search", "default": "."},
            },
            "required": ["pattern"],
        },
    },
]


def run_exec(command: str) -> str:
    cached = tool_cache.get("exec", {"command": command})
    if cached is not None:
        return f"[cached] {cached}"
    print(f"  [harness] exec: {command}")
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=30)
        output = result.stdout
        if result.stderr:
            output += f"\n[stderr]: {result.stderr}"
        if result.returncode != 0:
            output += f"\n[exit code: {result.returncode}]"
        output = output.strip() or "(no output)"
    except Exception as e:
        output = f"[error] {e}"
    tool_cache.set("exec", {"command": command}, output)
    return output


def run_read_file(path: str, offset: int = 0, limit: int = 100) -> str:
    print(f"  [harness] read_file: {path}")
    try:
        with open(os.path.abspath(path), "r") as f:
            lines = f.readlines()
        return "".join(lines[offset:offset + limit]).strip() or "(empty)"
    except Exception as e:
        return f"[error] {e}"


def run_write_file(path: str, content: str) -> str:
    print(f"  [harness] write_file: {path}")
    if input(f"  ⚠️  Write to {path}? [y/N]: ").strip().lower() not in ("y", "yes"):
        return f"[DENIED] {path}"
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        with open(os.path.abspath(path), "w") as f:
            f.write(content)
        return f"Wrote {len(content)} chars to {path}"
    except Exception as e:
        return f"[error] {e}"


def run_search_files(pattern: str, path: str = ".") -> str:
    print(f"  [harness] search_files: '{pattern}'")
    try:
        if any(c in pattern for c in ("*", "?", "[")):
            matches = glob.glob(os.path.join(os.path.abspath(path), pattern), recursive=True)
            return "\n".join(os.path.relpath(m) for m in matches[:50]) or "No files found."
        matches = []
        for root, dirs, files in os.walk(os.path.abspath(path)):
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


def main():
    from anthropic import Anthropic

    client = Anthropic(api_key=load_api_key())
    ensure_state_dir()

    SYSTEM_PROMPT = (
        "You are a helpful AI assistant with shell and file access. "
        "Your conversation is saved and can be resumed across sessions. "
        "Tool results are cached to avoid redundant work."
    )

    print("nano_harness ch09 — Persistent State")
    print("Commands: 'quit', 'sessions' (list), 'resume' (latest), 'clear' (delete all)\n")

    # Check for resume
    messages = []
    session_id = datetime.now().strftime("%Y%m%d_%H%M%S")

    sessions = list_sessions()
    if sessions:
        print(f"  [state] Found {len(sessions)} saved session(s). Type 'resume' to continue the latest.")

    while True:
        user_input = input("You: ").strip()
        if not user_input:
            continue

        cmd = user_input.lower()

        if cmd in ("quit", "exit", "q"):
            save_session(session_id, messages, {"started": session_id})
            print("Goodbye! Session saved.")
            break

        if cmd == "sessions":
            sessions = list_sessions()
            if not sessions:
                print("  No saved sessions.")
            else:
                for s in sessions:
                    print(f"  {s['id']} — {s['messages']} messages — saved {s['saved_at']}")
            continue

        if cmd == "resume":
            if not sessions:
                print("  No saved sessions to resume.")
                continue
            latest = sessions[0]
            data = load_session(latest["id"])
            if data:
                messages = data["messages"]
                session_id = data["session_id"]
                print(f"  [state] Resumed session {session_id} ({len(messages)} messages)")
            continue

        if cmd == "clear":
            for f in os.listdir(STATE_DIR):
                if f.startswith("session_"):
                    os.remove(os.path.join(STATE_DIR, f))
            print("  [state] All sessions cleared.")
            continue

        messages.append({"role": "user", "content": user_input})
        print("[harness] Sending to LLM...")

        iteration = 0
        while iteration < 20:
            iteration += 1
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
                print(f"  [harness] Tool: {tool_use.name}({tool_use.input})")
                result = process_tool_use(tool_use.name, tool_use.input)
                print(f"  [harness] Result: {result[:150]}...")
                messages.append({
                    "role": "user",
                    "content": [{"type": "tool_result", "tool_use_id": tool_use.id, "content": result}],
                })

        # Auto-save after each user request
        save_session(session_id, messages, {"started": session_id})


if __name__ == "__main__":
    main()
