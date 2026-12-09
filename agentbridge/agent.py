"""Built-in AI agent: chat with Claude, which calls AgentBridge tools for one end user.

Needs the `anthropic` package and an ANTHROPIC_API_KEY environment variable on the server.
The conversation lives in the browser: each request sends the history back, so the
server stays stateless (works on Vercel).
"""
import json
import os
import time

import engine
from engine import EngineError
from toolkits import TOOLKITS, TOOLS

MODEL = os.environ.get("AGENT_MODEL", "claude-opus-5-5")
MODELS = {
    "claude-opus-5-5": "Claude Opus 5.5 · most capable",
    "claude-sonnet-5-5": "Claude Sonnet 5.5 · faster, lower cost",
}
STORE = None            # set by the server, so the key can also come from workspace settings
MAX_STEPS = 10          # tool-calling rounds per user message
MAX_RESULT_CHARS = 20000

SYSTEM = """You are the AgentBridge assistant. You help the user get things done in their connected apps \
by calling the tools you have. Each tool belongs to one app (the prefix of its name, e.g. GITHUB_).

How to work:
- Use tools whenever they help; look things up instead of guessing. Run independent calls in parallel.
- Before an action that changes something others will see (sending a message or email, creating an issue, \
event or record, deleting anything), say exactly what you will do and ask the user to confirm, unless \
they already asked for that exact action.
- If a tool says an app isn't connected, tell the user to connect it on the Apps page.
- Keep answers short and concrete. Use Markdown lists or tables when they make results easier to read."""


def api_key():
    """The server's environment variable wins; otherwise the key saved in Settings."""
    return os.environ.get("ANTHROPIC_API_KEY") or (STORE.get_secret("anthropic_api_key") if STORE else None)


def key_source():
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "env"
    if STORE and STORE.get_secret("anthropic_api_key"):
        return "workspace"
    return None


def key_hint():
    k = api_key()
    return ("…" + k[-4:]) if k else None


def model():
    chosen = STORE.get_setting("agent_model") if STORE else None
    return chosen if chosen in MODELS else MODEL


def configured():
    return bool(api_key())


def check_key(key):
    """Ask the Claude API whether a key works. This call is free. Returns (ok, message)."""
    try:
        import anthropic
    except ImportError:
        return True, "Saved. Install the 'anthropic' package on the server to use the agent."
    try:
        anthropic.Anthropic(api_key=key, max_retries=0, timeout=15).models.list(limit=1)
        return True, "Key verified with the Claude API."
    except anthropic.AuthenticationError:
        return False, "The Claude API rejected this key. Check that you copied all of it."
    except Exception:
        return True, "Saved. The key couldn't be checked right now."


def _client():
    try:
        import anthropic
    except ImportError:
        raise EngineError("The agent needs the 'anthropic' package on the server (pip install anthropic)", 503)
    if not configured():
        raise EngineError("Add a Claude API key in Settings to use the agent", 503)
    return anthropic, anthropic.Anthropic(api_key=api_key(), max_retries=2, timeout=120)


def available_toolkits(store, user_id, wanted=None, allowed=None):
    """Apps the agent may use for this user: no-sign-in apps plus apps the user connected."""
    connected = {c["toolkit"] for c in store.list_connections(user_id)}
    out = []
    for tk in TOOLKITS.values():
        if wanted and tk.slug not in wanted:
            continue
        if allowed is not None and tk.slug not in allowed:
            continue
        if tk.auth["type"] == "none" or tk.slug in connected:
            out.append(tk.slug)
    return out


def _clean_history(messages):
    """Accept only well-formed user/assistant turns from the browser."""
    if not isinstance(messages, list):
        raise EngineError("messages must be a list")
    clean = []
    for m in messages[-60:]:
        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content"):
            clean.append({"role": m["role"], "content": m["content"]})
    while clean and clean[0]["role"] != "user":
        clean.pop(0)
    return clean


def _block_dict(block):
    return block.model_dump(mode="json", exclude_none=True)


def chat(store, user_id, history, text, toolkits=None, allowed=None):
    if not user_id:
        raise EngineError("user_id is required")
    if not (text or "").strip():
        raise EngineError("message is required")
    anthropic, client = _client()
    slugs = available_toolkits(store, user_id, toolkits, allowed)
    tools = engine.list_tools(slugs, "anthropic") if slugs else []
    tool_names = {t["name"] for t in tools}
    messages = _clean_history(history)
    if messages and messages[-1]["role"] == "user":  # last turn ended mid-tool-loop: merge, don't stack users
        prev = messages[-1]["content"]
        prev = prev if isinstance(prev, list) else [{"type": "text", "text": prev}]
        messages[-1] = {"role": "user", "content": prev + [{"type": "text", "text": text.strip()}]}
    else:
        messages.append({"role": "user", "content": text.strip()})
    steps, usage = [], {"input_tokens": 0, "output_tokens": 0}
    started = time.time()
    response = None

    for _ in range(MAX_STEPS):
        try:
            response = client.beta.messages.create(
                model=model(),
                max_tokens=16000,
                system=SYSTEM + f"\n\nYou are acting for end user `{user_id}`. "
                                f"Apps available right now: {', '.join(slugs) or 'none'}.",
                tools=tools,
                messages=messages,
                thinking={"type": "adaptive"},
                output_config={"effort": "medium"},
                cache_control={"type": "ephemeral"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError:
            raise EngineError("The Claude API key was rejected. Update it in Settings.", 502)
        except anthropic.RateLimitError:
            raise EngineError("Claude is rate limited right now. Try again in a minute.", 429)
        except anthropic.BadRequestError as e:
            raise EngineError(f"Claude rejected the request: {e.message}", 400)
        except anthropic.APIStatusError as e:
            raise EngineError(f"Claude API error ({e.status_code}): {e.message}", 502)
        except anthropic.APIConnectionError:
            raise EngineError("Couldn't reach the Claude API", 502)

        usage["input_tokens"] += (response.usage.input_tokens or 0) + \
            (getattr(response.usage, "cache_read_input_tokens", 0) or 0) + \
            (getattr(response.usage, "cache_creation_input_tokens", 0) or 0)
        usage["output_tokens"] += response.usage.output_tokens or 0
        messages.append({"role": "assistant", "content": [_block_dict(b) for b in response.content]})

        if response.stop_reason == "pause_turn":
            continue
        calls = [b for b in response.content if b.type == "tool_use"]
        if response.stop_reason != "tool_use" or not calls:
            break

        results = []
        for call in calls:
            if call.name not in tool_names:
                res = {"successful": False, "data": None, "error": f"Tool {call.name} is not available"}
            else:
                res = engine.execute(store, call.name, user_id, call.input if isinstance(call.input, dict) else {},
                                     source="agent")
            body = json.dumps(res["data"] if res["successful"] else {"error": res["error"]}, default=str)
            if len(body) > MAX_RESULT_CHARS:
                body = body[:MAX_RESULT_CHARS] + "... [truncated]"
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": body,
                            "is_error": not res["successful"]})
            steps.append({"tool": call.name, "toolkit": TOOLS[call.name].toolkit.slug if call.name in TOOLS else None,
                          "input": call.input, "successful": res["successful"],
                          "error": res["error"], "preview": body[:600]})
        messages.append({"role": "user", "content": results})

    reply = "".join(b.text for b in response.content if b.type == "text") if response else ""
    stop = response.stop_reason if response else None
    if stop == "refusal":
        reply = reply or "Claude declined this request."
    elif stop == "max_tokens":
        reply += "\n\n_(The answer was cut off because it got too long.)_"
    elif stop == "tool_use":
        reply = reply or "I ran out of steps for this message. Ask me to continue."
    return {"reply": reply, "steps": steps, "messages": messages, "stop_reason": stop,
            "model": getattr(response, "model", model()), "toolkits": slugs, "usage": usage,
            "duration_ms": int((time.time() - started) * 1000)}
