"""The cost of one scoring run per step, saved as the baseline. (P10-11)

    cd ai
    JOBPILOT_PAT=jp_pat_… uv run python -m eval.baseline --run <runId> --postings 50 \\
        --out eval/reports/baseline.md

Reads the run's usage summary from the server with a read-only personal access token,
and writes it as a Markdown table, with the models and the machine, next to the JSON
it came from. The run is one Analyze batch started from the dashboard; the AI tier
logs its id and job count when it ends ("analysis run <id>: 50 jobs, …").
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from config import llm
from mcp_servers import jobpilot_api as client
from mcp_servers.jobpilot_api.server import TOKEN_PREFIX


def _chip() -> str:
    if sys.platform == "darwin":
        return subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True, check=True
        ).stdout.strip()
    # On Linux `platform.processor()` is usually empty; the kernel names the CPU.
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or platform.machine()


def machine() -> dict[str, Any]:
    chip = _chip()
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    return {
        "os": platform.platform(),
        "chip": chip,
        "cores": os.cpu_count(),
        "memoryGb": round(memory / 2**30),
        "llmBaseUrl": llm.LLM_BASE_URL,
        "llmModel": llm.LLM_MODEL,
        "numCtx": llm.LLM_NUM_CTX,
        "thinkingDisabled": llm.LLM_DISABLE_THINKING,
    }


def _per(value: float, postings: int) -> str:
    return f"{value / postings:,.1f}"


def render(summary: dict[str, Any], postings: int, host: dict[str, Any], taken: str) -> str:
    steps = summary["steps"]
    models = sorted({step["model"] for step in steps})
    seconds = sum(step["averageElapsedMs"] * step["calls"] for step in steps) / 1000
    retries = sum(step["retries"] for step in steps)

    lines = [
        f"# Baseline — run `{summary['runId']}`",
        "",
        f"- **Taken:** {taken}",
        f"- **Postings:** {postings}",
        f"- **Models:** {', '.join(f'`{model}`' for model in models)}",
        f"- **Machine:** {host['chip']}, {host['cores']} cores, {host['memoryGb']} GB, {host['os']}",
        (
            f"- **Model server:** {host['llmBaseUrl']}, context {host['numCtx']:,}, "
            f"thinking {'off' if host['thinkingDisabled'] else 'on'}"
        ),
        "",
        (
            "| Step | Model | Prompt v | Calls | Retries | Prompt tokens | Cached | Completion "
            "| Avg time (s) | Total time (s) |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for step in steps:
        average = step["averageElapsedMs"] / 1000
        lines.append(
            f"| {step['step']} | `{step['model']}` | {step['promptVersion'] or '—'} "
            f"| {step['calls']} | {step['retries']} | {step['promptTokens']:,} "
            f"| {step['cachedTokens']:,} | {step['completionTokens']:,} "
            f"| {average:,.1f} | {average * step['calls']:,.0f} |"
        )
    lines += [
        (
            f"| **All** | | | **{summary['calls']}** | **{retries}** "
            f"| **{summary['promptTokens']:,}** | **{summary['cachedTokens']:,}** "
            f"| **{summary['completionTokens']:,}** | | **{seconds:,.0f}** |"
        ),
        "",
        (
            "**Per posting:** "
            f"{_per(summary['calls'], postings)} calls, "
            f"{_per(summary['promptTokens'], postings)} prompt tokens, "
            f"{_per(summary['completionTokens'], postings)} completion tokens, "
            f"{_per(retries, postings)} retries, "
            f"{_per(seconds, postings)} s of model time."
        ),
        "",
    ]
    return "\n".join(lines)


async def fetch(run_id: str, token: str) -> dict[str, Any]:
    client.set_token(token)
    return await client.usage_summary(run_id)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--run", required=True, help="the Analyze run's id")
    parser.add_argument("--postings", type=int, required=True, help="how many jobs the run scored")
    parser.add_argument("--out", type=Path, required=True, help="where to write the Markdown table")
    args = parser.parse_args(argv)

    token = os.environ.get("JOBPILOT_PAT", "").strip()
    if not token.startswith(TOKEN_PREFIX):
        sys.exit("JOBPILOT_PAT is missing or not a personal access token (Settings → API tokens).")
    if args.postings < 1:
        sys.exit("--postings must be at least 1")

    summary = asyncio.run(fetch(args.run, token))
    if not summary["steps"]:
        sys.exit(f"no model calls are recorded for run {args.run}")

    host = machine()
    taken = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    table = render(summary, args.postings, host, taken)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(table, encoding="utf-8")
    raw = {"taken": taken, "postings": args.postings, "machine": host, "summary": summary}
    args.out.with_suffix(".json").write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")

    print(table)
    print(f"baseline written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
