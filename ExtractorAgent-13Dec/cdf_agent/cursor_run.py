"""Cursor API key, dotenv, logging, and tool wrapping shared by the extractor agents."""
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent
log = logging.getLogger("cdf_agent")

RESULT_KEYS = (
    "status", "action", "component", "branch", "registered", "pushed", "environment", "open_pull_request_at",
)


def setup_logging():
    """Progress lines on stderr. CDF_AGENT_LOG=debug also shows the model's reads and thinking status."""
    level = logging.DEBUG if os.environ.get("CDF_AGENT_LOG", "").lower() == "debug" else logging.INFO
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S"))
    log.handlers[:] = [handler]
    log.setLevel(level)
    log.propagate = False


def _short(value, limit=90):
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _summarise(result):
    if not isinstance(result, dict):
        return _short(result)
    if "error" in result:
        return f"error: {_short(result['error'], 200)}"
    parts = [f"{key}={_short(result[key], 200)}" for key in RESULT_KEYS if result.get(key) not in (None, "")]
    for key in ("wrote", "skipped"):
        if isinstance(result.get(key), list):
            parts.append(f"{key} {len(result[key])} file(s)")
    return ", ".join(parts) or _short(result)


def load_dotenv():
    """Fill missing env vars from gitignored .env files. Never overrides the shell."""
    candidates = (ROOT / ".env", ROOT.parents[1] / ".env")
    for path in candidates:
        if not path.is_file():
            continue
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def api_key():
    """CURSOR_API_KEY from the shell or a gitignored .env file."""
    load_dotenv()
    key = os.environ.get("CURSOR_API_KEY", "").strip()
    if not key:
        raise SystemExit(
            "Set CURSOR_API_KEY in the environment or in cdf_agent/.env "
            "(Cursor dashboard → Integrations). Do not commit that file."
        )
    return key


def cursor_tool(lc_tool):
    """Expose one LangChain tool to a local Cursor agent."""
    from cursor_sdk import CustomTool

    schema = lc_tool.args_schema.model_json_schema()
    schema.pop("title", None)

    def execute(args, _context):
        shown = ", ".join(f"{k}={_short(v, 40)}" for k, v in dict(args).items())
        log.info("  tool  %s(%s)", lc_tool.name, shown)
        try:
            result = lc_tool.invoke(dict(args))
        except Exception as exc:
            log.info("  FAIL  %s: %s", lc_tool.name, exc)
            return {"error": str(exc)}
        if isinstance(result, dict) and "error" in result:
            log.info("  FAIL  %s: %s", lc_tool.name, _short(result["error"], 200))
        else:
            log.info("  done  %s: %s", lc_tool.name, _summarise(result))
        return result

    return CustomTool(description=lc_tool.description, input_schema=schema, execute=execute)


def _tool_target(args):
    if not isinstance(args, dict):
        return ""
    for key in ("path", "file_path", "target_file", "command", "pattern", "query", "url"):
        if args.get(key):
            return _short(args[key], 100)
    return ""


def run_with_progress(agent, message, custom_tools=()):
    """Send message and log what the model does while it runs. Our own tools log themselves."""
    run = agent.send(message)
    said = []

    def flush():
        if "".join(said).strip():
            log.info("  model says: %s", _short("".join(said), 160))
        said.clear()

    for event in run.stream():
        kind = getattr(event, "type", "")
        if kind != "assistant":
            flush()
        if kind == "tool_call":
            name = event.name or ""
            if any(own in name for own in custom_tools):
                continue
            if event.status == "running":
                target = _tool_target(event.args)
                quiet = any(word in name.lower() for word in ("read", "grep", "glob", "search", "list", "ls"))
                (log.debug if quiet else log.info)("  model %s %s", name, target)
            elif event.status == "error":
                log.info("  model %s failed: %s", name, _short(event.result, 160))
        elif kind == "assistant":
            said.extend(getattr(block, "text", "") for block in getattr(event.message, "content", ()))
        elif kind == "status":
            log.debug("  status %s %s", event.status, event.message)
    flush()
    return run.wait()


def finish(result, label="Agent"):
    """Print a finished Cursor run. Stop when the run did not finish."""
    if result.status != "finished":
        log.info("%s stopped: %s", label, result.status)
        raise SystemExit(f"Cursor agent run {result.status}: {result.result or result.id}")
    log.info("%s finished.", label)
    print(result.result or "")
    return result
