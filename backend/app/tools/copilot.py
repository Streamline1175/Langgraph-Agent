"""GitHub Copilot CLI as a delegate agent.

The Copilot CLI's programmatic mode (`copilot -p "<task>"`) runs a full
agentic session — its own model, tools and repo awareness — and prints the
result to stdout. That makes it a perfect *remote specialist* for the A2A
handoff contract used by the supervisor pattern: task string in, result
string out.

Requirements on the host (all outside this codebase):
    npm install -g @github/copilot
    copilot            # then /login with an account holding a Copilot license

Configuration (see `config.py` / `.env`): binary path, model override,
timeout, working directory. When the binary is missing the tools return an
actionable message instead of failing, so the zero-dependency local build is
unaffected.
"""

from __future__ import annotations

import shutil
import subprocess

from langchain_core.tools import tool

from ..config import get_settings


def copilot_available() -> bool:
    return shutil.which(get_settings().copilot_cli_path) is not None


def run_copilot(task: str) -> str:
    """Run one non-interactive Copilot CLI session and return its output."""
    settings = get_settings()
    exe = shutil.which(settings.copilot_cli_path)
    if exe is None:
        return (
            f"Copilot CLI is not installed (looked for '{settings.copilot_cli_path}' "
            "on PATH). Install it with `npm install -g @github/copilot`, "
            "authenticate via `copilot` → /login, then retry. "
            "Set COPILOT_CLI_PATH if the binary lives elsewhere."
        )

    cmd = [exe, "-p", task]
    if settings.copilot_allow_all_tools:
        # Programmatic mode cannot prompt for per-tool approval.
        cmd.append("--allow-all-tools")
    if settings.copilot_model:
        cmd += ["--model", settings.copilot_model]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=settings.copilot_timeout_seconds,
            cwd=settings.copilot_working_dir or None,
        )
    except subprocess.TimeoutExpired:
        return (
            f"Copilot CLI timed out after {settings.copilot_timeout_seconds}s "
            f"on task: {task!r}. Raise COPILOT_TIMEOUT_SECONDS or narrow the task."
        )

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        return f"Copilot CLI failed (exit {proc.returncode}): {detail[:2000]}"
    return proc.stdout.strip() or "(Copilot CLI returned no output)"


@tool
def copilot_coding_agent(task: str) -> str:
    """Delegate a code-centric task to the GitHub Copilot CLI agent.

    Copilot runs with full awareness of the repository it is pointed at —
    use it for: explaining or navigating code, writing/refactoring code,
    reviewing diffs, and repository chores. Phrase the task as a complete,
    self-contained instruction; Copilot has no access to this conversation.
    """
    return run_copilot(task)
