"""Smoke test for the deployed MCP backend.

Wakes the server, then calls brief_eval with a fixed draft whose four
citations all appear in the evidence (one only as a registry git URL).
Exits non-zero if the server is unreachable, a tool is missing, or any
citation comes back unverified.

    uv run --frozen python scripts/smoke_live.py https://brief-desk.onrender.com
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
import urllib.request

from mcp import ClientSession

try:  # renamed in newer mcp releases
    from mcp.client.streamable_http import streamable_http_client as _client
except ImportError:  # pragma: no cover
    from mcp.client.streamable_http import streamablehttp_client as _client

EVIDENCE = json.dumps(
    {
        "repository": {
            "type": "git",
            "url": "git+https://github.com/colinhacks/zod.git",
        },
        "homepage": "https://zod.dev",
    }
)
DRAFT = (
    "Repository: [colinhacks/zod](https://github.com/colinhacks/zod). "
    "Source: `git+https://github.com/colinhacks/zod.git`. Docs: https://zod.dev."
)
EXPECTED_TOOLS = {"brief_repo_ask", "brief_auto", "brief_eval", "brief_fetch_url"}


def wait_for_health(base: str, budget_s: int = 180) -> dict:
    """Render's free tier sleeps; the first request can take about a minute."""
    deadline = time.monotonic() + budget_s
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base}/health", timeout=90) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(10)
    raise SystemExit(f"FAIL: {base}/health did not answer in {budget_s}s: {last_err}")


async def check_tools(base: str) -> str | None:
    """Return a failure message, or None. Failures are raised by the caller,
    outside the client's task group, so they don't come back wrapped."""
    async with (
        _client(f"{base}/mcp") as streams,
        ClientSession(streams[0], streams[1]) as s,
    ):
        await s.initialize()
        names = {t.name for t in (await s.list_tools()).tools}
        missing = EXPECTED_TOOLS - names
        if missing:
            return f"tools missing: {sorted(missing)}"

        res = await s.call_tool(
            "brief_eval", {"question": "zod repo", "draft": DRAFT, "evidence": EVIDENCE}
        )
        if getattr(res, "is_error", None) or getattr(res, "isError", None):
            return f"brief_eval returned an error: {res.content}"
        d = json.loads(res.content[0].text)
    cites = d.get("citations") or []
    bad = [c.get("text") for c in cites if not c.get("verified")]
    print(f"citations: {len(cites)} found, {len(cites) - len(bad)} verified")
    if len(cites) < 3:
        return f"expected at least 3 citations, got {cites}"
    if bad:
        return f"unverified citations: {bad}"
    return None


def main() -> None:
    base = (
        sys.argv[1] if len(sys.argv) > 1 else "https://brief-desk.onrender.com"
    ).rstrip("/")
    health = wait_for_health(base)
    print(f"health: runtime={health.get('runtime')} version={health.get('version')}")
    failure = asyncio.run(check_tools(base))
    if failure:
        raise SystemExit(f"FAIL: {failure}")
    print("OK")


if __name__ == "__main__":
    main()
