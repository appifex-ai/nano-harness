"""
Chapter 1 — The Bare Loop (~50 lines)

The simplest possible agent: just a conversation with an LLM.
No tools. No harness. Just the brain talking.

This is what every agent looks like BEFORE you add the harness.
"""

import os
import sys


def load_api_key():
    """Read the API key from environment or .env file."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        # Try reading from a .env file in the project root (parent dir)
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


def main():
    from anthropic import Anthropic

    client = Anthropic(api_key=load_api_key())

    # The system prompt is the agent's "operating system" — always present,
    # never in message history. It defines personality and behavior.
    SYSTEM_PROMPT = (
        "You are a helpful AI assistant. You have no tools and no access to "
        "the outside world — you can only converse with the user. Be honest "
        "about your limitations."
    )

    # Message history is the agent's memory of the conversation.
    # Every turn gets appended here so the LLM has context.
    messages = []

    print("nano_harness ch01 — The Bare Loop")
    print("Type 'quit' to exit.\n")

    # === THE CORE LOOP ===
    # Every agent has this at its heart: read input, process, respond, repeat.
    # The harness is everything we'll ADD around this loop in later chapters.
    while True:
        user_input = input("You: ").strip()
        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            print("Goodbye!")
            break

        # Add user message to history
        messages.append({"role": "user", "content": user_input})

        print("[harness] Sending to LLM...")

        # Call the LLM — this is the "brain" part
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=messages,
        )

        # Extract the assistant's reply
        assistant_text = response.content[0].text

        # Show it and add to history
        print(f"Agent: {assistant_text}\n")
        messages.append({"role": "assistant", "content": assistant_text})

        # Notice: we're not handling errors. We're not validating input.
        # We're not managing context size. We're not tracking state.
        # This is the "before" picture. Everything after this chapter
        # is the "after".


if __name__ == "__main__":
    main()
