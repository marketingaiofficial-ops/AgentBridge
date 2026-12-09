"""A Claude agent that uses AgentBridge tools.

The agent asks AgentBridge for tool definitions (already in Anthropic format),
lets Claude choose which to call, and runs each call through AgentBridge for
the given user. Swap the toolkit list to give the agent other apps.

Setup:
    pip install anthropic
    ant auth login            # or set ANTHROPIC_API_KEY
    set AGENTBRIDGE_API_KEY=ab_...   (copy from the dashboard → API keys)

Run:
    python examples/claude_agent.py "What's the weather in Mumbai and what's top on Hacker News?"
"""
import json
import os
import sys
import urllib.request

import anthropic

BASE = os.environ.get("AGENTBRIDGE_URL", "http://localhost:8787")
KEY = os.environ.get("AGENTBRIDGE_API_KEY", "")
USER_ID = os.environ.get("AGENTBRIDGE_USER_ID", "default")
TOOLKITS = os.environ.get("AGENTBRIDGE_TOOLKITS", "weather,hackernews,github")


def bridge(method, path, body=None):
    req = urllib.request.Request(
        BASE + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"x-api-key": KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def main():
    if not KEY:
        sys.exit("Set AGENTBRIDGE_API_KEY (dashboard → API keys).")
    question = " ".join(sys.argv[1:]) or "What's the weather in Ahmedabad right now?"
    tools = bridge("GET", f"/api/v1/tools?toolkits={TOOLKITS}&format=anthropic")["items"]
    print(f"Loaded {len(tools)} tools from AgentBridge for user '{USER_ID}'.\n")

    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": question}]

    for _ in range(15):  # safety cap on agent steps
        response = client.beta.messages.create(
            model="claude-opus-5-5",
            max_tokens=16000,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # if a request is declined, the API retries on a suitable model
            system="You are a helpful assistant. Use the tools to get real data; don't guess.",
            tools=tools,
            messages=messages,
        )
        if response.stop_reason == "refusal":
            sys.exit("The request was declined.")

        messages.append({"role": "assistant", "content": response.content})
        calls = [b for b in response.content if b.type == "tool_use"]
        if response.stop_reason != "tool_use" or not calls:
            break

        results = []
        for call in calls:
            print(f"→ {call.name}({json.dumps(call.input)})")
            out = bridge("POST", "/api/v1/tools/execute",
                         {"tool": call.name, "user_id": USER_ID, "arguments": call.input, "source": "claude-agent"})
            payload = out["data"] if out["successful"] else {"error": out["error"]}
            results.append({"type": "tool_result", "tool_use_id": call.id,
                            "content": json.dumps(payload, default=str)[:20000],
                            "is_error": not out["successful"]})
        messages.append({"role": "user", "content": results})  # all results in one message

    print("\n" + "".join(b.text for b in response.content if b.type == "text"))


if __name__ == "__main__":
    main()
