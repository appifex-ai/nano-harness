"""
Chapter 10 — Capstone: Real External System (~200 lines)

THE FULL HARNESS. Everything from ch01–ch09, plus GitHub API integration.

The agent can now:
- Run shell commands (exec)
- Read/write files (read_file, write_file)
- Search files (search_files)
- Interact with GitHub (github_api) — create issues, list PRs, search code
- All with: safety gates, error recovery, context management, persistence, caching

This is the complete agent harness you built, chapter by chapter, line by line.
"""

import os
import sys
import json
import subprocess
import glob
import hashlib
import http.client
import urllib.parse
import ssl
from datetime import datetime


# === STATE MANAGEMENT ===

STATE_DIR = os.path.join(os.getcwd(), ".nano_harness_state")


def ensure_state_dir():
    os.makedirs(STATE_DIR, exist_ok=True)


def load_env_var(name, fallback=None):
    """Load from environment or .env file."""
    val = os.environ.get(name)
    if not val:
        env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
        if os.path.exists(env_path):
            with open(env_path) as f:
                for line in f:
                    line = line.strip()
                    if line.startswith(f"{name}="):
                        val = line.split("=", 1)[1]
                        break
    return val or fallback


# === TOOL CACHE & SESSION ===

class ToolCache:
    def __init__(self, max_size=100):
        self.cache = {}

    def get(self, tool_name, tool_input):
        h = hashlib.md5(f"{tool_name}:{json.dumps(tool_input, sort_keys=True)}".encode()).hexdigest()
        if h in self.cache:
            print(f"  [cache] HIT for {tool_name}")
            return self.cache[h]
        return None

    def set(self, tool_name, tool_input, result):
        h = hashlib.md5(f"{tool_name}:{json.dumps(tool_input, sort_keys=True)}".encode()).hexdigest()
        if len(self.cache) >= 100:
            del self.cache[next(iter(self.cache))]
        self.cache[h] = result


tool_cache = ToolCache()


def save_session(session_id, messages):
    ensure_state_dir()
    serialized = []
    for msg in messages:
        if isinstance(msg, dict):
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
        else:
            serialized.append({"role": "unknown", "content": str(msg)})
    path = os.path.join(STATE_DIR, f"session_{session_id}.json")
    with open(path, "w") as f:
        json.dump({"session_id": session_id, "messages": serialized, "saved_at": datetime.now().isoformat()}, f, indent=2)


def load_session(session_id):
    path = os.path.join(STATE_DIR, f"session_{session_id}.json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None


def list_sessions():
    ensure_state_dir()
    sessions = []
    for fname in os.listdir(STATE_DIR):
        if fname.startswith("session_") and fname.endswith(".json"):
            try:
                with open(os.path.join(STATE_DIR, fname)) as f:
                    data = json.load(f)
                sessions.append({"id": data["session_id"], "messages": len(data["messages"]), "saved_at": data["saved_at"]})
            except Exception:
                pass
    return sorted(sessions, key=lambda s: s["saved_at"], reverse=True)


# === SAFETY GATES ===

RISKY_PATTERNS = [r"\brm\b", r"\bmv\b", r"\bgit (push|commit)\b", r"\bpip install\b", r"\bsudo\b", r"\bDROP\b", r"\bDELETE\b"]
BLOCKED_PATTERNS = [r"\bmkfs\b", r"\bdd\b.*of=/dev/", r"\bshutdown\b", r"\brm\s+.*-rf\s+(/|\~)"]

import re


def classify_command(command: str) -> str:
    for p in BLOCKED_PATTERNS:
        if re.search(p, command, re.IGNORECASE):
            return "blocked"
    safe = {"ls", "cat", "head", "tail", "pwd", "echo", "date", "whoami", "grep", "find", "wc", "which"}
    if command.strip().split()[0] in safe and ">" not in command:
        return "safe"
    for p in RISKY_PATTERNS:
        if re.search(p, command, re.IGNORECASE):
            return "risky"
    return "risky"


# === GITHUB API (stdlib only — no pip install) ===

def github_api_request(method: str, path: str, body: dict = None) -> str:
    """
    Make a GitHub API request using stdlib http.client.
    No requests library needed — this is pure Python.
    """
    token = load_env_var("GITHUB_TOKEN")
    if not token:
        return "[error] GITHUB_TOKEN not set. Set it in .env or environment to use GitHub features."

    print(f"  [github] {method} {path}")
    try:
        conn = http.client.HTTPSConnection("api.github.com", timeout=15)
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "nano-harness/1.0",
            "Content-Type": "application/json",
        }
        conn.request(method, path, body=json.dumps(body) if body else None, headers=headers)
        response = conn.getresponse()
        data = response.read().decode()

        if response.status >= 400:
            return f"[github error {response.status}] {data[:500]}"

        try:
            parsed = json.loads(data)
            # Pretty-print the result, truncated
            result_str = json.dumps(parsed, indent=2)
            if len(result_str) > 2000:
                return result_str[:2000] + "\n... [truncated]"
            return result_str
        except json.JSONDecodeError:
            return data[:2000]
    except Exception as e:
        return f"[github error] {e}"
    finally:
        conn.close()


# === TOOL DEFINITIONS ===

TOOLS = [
    {
        "name": "exec",
        "description": "Run a shell command. Safety-gated: safe commands auto-approve, risky ones ask for confirmation, blocked ones are denied.",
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
        "description": "Read a file's contents. Safe, read-only.",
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
        "description": "Write content to a file. Creates or overwrites. Requires confirmation.",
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
                "path": {"type": "string", "description": "Directory to search", "default": "."},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "github",
        "description": (
            "Interact with the GitHub API. Examples: "
            "list repos (path='/user/repos'), list issues (path='/repos/owner/repo/issues'), "
            "create issue (method='POST', path='/repos/owner/repo/issues', body with title and body). "
            "Uses GITHUB_TOKEN from environment."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "method": {"type": "string", "description": "HTTP method: GET, POST, PATCH, DELETE", "default": "GET"},
                "path": {"type": "string", "description": "GitHub API path, e.g. '/user/repos' or '/repos/owner/repo/issues'"},
                "body": {"type": "object", "description": "Request body for POST/PATCH (optional)"},
            },
            "required": ["path"],
        },
    },
]


# === TOOL HANDLERS ===

def run_exec(command: str) -> str:
    cached = tool_cache.get("exec", {"command": command})
    if cached is not None:
        return f"[cached] {cached}"

    tier = classify_command(command)
    print(f"  [safety] {tier}")
    if tier == "blocked":
        return f"[BLOCKED] Command not allowed: {command}"
    if tier == "risky":
        if input(f"  ⚠️  Run '{command}'? [y/N]: ").strip().lower() not in ("y", "yes"):
            return f"[DENIED] {command}"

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
        return "\n".join(matches) if matches else f"No matches for '{pattern}'"
    except Exception as e:
        return f"[error] {e}"


def run_github(method: str = "GET", path: str = "", body: dict = None) -> str:
    """GitHub API — the real external system integration."""
    # Cache GET requests
    if method == "GET":
        cached = tool_cache.get("github", {"method": method, "path": path})
        if cached is not None:
            return cached

    # Safety: POST/PATCH/DELETE need confirmation
    if method.upper() in ("POST", "PATCH", "DELETE"):
        action = {"POST": "Create", "PATCH": "Update", "DELETE": "Delete"}
        if input(f"  ⚠️  {action.get(method, method)} via GitHub API: {path}? [y/N]: ").strip().lower() not in ("y", "yes"):
            return f"[DENIED] GitHub {method} to {path}"

    result = github_api_request(method.upper(), path, body)

    if method == "GET":
        tool_cache.set("github", {"method": method, "path": path}, result)
    return result


TOOL_HANDLERS = {
    "exec": run_exec,
    "read_file": run_read_file,
    "write_file": run_write_file,
    "search_files": run_search_files,
    "github": run_github,
}


def process_tool_use(tool_name, tool_input):
    handler = TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return f"[error] Unknown tool: {tool_name}"
    return handler(**tool_input)


# === THE MAIN LOOP ===

def main():
    from anthropic import Anthropic

    api_key = load_env_var("ANTHROPIC_API_KEY")
    if not api_key:
        print("Error: Set ANTHROPIC_API_KEY in environment or .env file")
        sys.exit(1)

    client = Anthropic(api_key=api_key)
    ensure_state_dir()

    github_token = load_env_var("GITHUB_TOKEN")
    github_status = "✓ GitHub API available" if github_token else "✗ Set GITHUB_TOKEN for GitHub features"

    SYSTEM_PROMPT = (
        "You are a powerful AI assistant with full system access.\n\n"
        "Available tools:\n"
        "- exec: Run shell commands (safety-gated)\n"
        "- read_file: Read file contents\n"
        "- write_file: Write to files (requires confirmation)\n"
        "- search_files: Find files or search text\n"
        "- github: GitHub API (list repos, issues, PRs, create issues)\n\n"
        "You can chain tools: search code → read files → write fixes → create issues.\n"
        "Observe your own output and self-correct on errors.\n"
        "Session is auto-saved and can be resumed."
    )

    messages = []
    session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    sessions = list_sessions()

    print("=" * 50)
    print("  nano_harness ch10 — FULL HARNESS")
    print(f"  {github_status}")
    print(f"  Saved sessions: {len(sessions)}")
    print("=" * 50)
    print("Commands: quit | sessions | resume | clear\n")

    if sessions:
        print(f"  Type 'resume' to continue the latest session.\n")

    while True:
        user_input = input("You: ").strip()
        if not user_input:
            continue

        cmd = user_input.lower()
        if cmd in ("quit", "exit", "q"):
            save_session(session_id, messages)
            print("Goodbye! Session saved.")
            break

        if cmd == "sessions":
            sessions = list_sessions()
            for s in sessions:
                print(f"  {s['id']} — {s['messages']} msgs — {s['saved_at']}")
            if not sessions:
                print("  No saved sessions.")
            continue

        if cmd == "resume":
            if not sessions:
                print("  No sessions to resume.")
                continue
            data = load_session(sessions[0]["id"])
            if data:
                messages = data["messages"]
                session_id = data["session_id"]
                print(f"  Resumed {session_id} ({len(messages)} messages)")
            continue

        if cmd == "clear":
            for f in os.listdir(STATE_DIR):
                if f.startswith("session_"):
                    os.remove(os.path.join(STATE_DIR, f))
            print("  Sessions cleared.")
            continue

        messages.append({"role": "user", "content": user_input})
        print()

        # === OBSERVATION LOOP (from ch08) ===
        iteration = 0
        while iteration < 20:
            iteration += 1
            try:
                response = client.messages.create(
                    model="claude-sonnet-4-20250514",
                    max_tokens=2048,
                    system=SYSTEM_PROMPT,
                    messages=messages,
                    tools=TOOLS,
                )
            except Exception as e:
                print(f"  [harness] LLM error: {e}")
                break

            assistant_content = response.content
            messages.append({"role": "assistant", "content": assistant_content})

            tool_uses = [b for b in assistant_content if b.type == "tool_use"]
            if not tool_uses:
                for block in assistant_content:
                    if block.type == "text":
                        print(f"Agent: {block.text}\n")
                break

            for tool_use in tool_uses:
                result = process_tool_use(tool_use.name, tool_use.input)
                print(f"  [{tool_use.name}] {result[:200]}...\n")
                messages.append({
                    "role": "user",
                    "content": [{"type": "tool_result", "tool_use_id": tool_use.id, "content": result}],
                })

        # Auto-save after each exchange
        save_session(session_id, messages)


if __name__ == "__main__":
    main()
