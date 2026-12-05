"""Git: branch, commit, uncommitted file count and recent commits of the repo root. Read-only commands with
GIT_OPTIONAL_LOCKS=0 (git status then never rewrites the index). Refreshed every 30 s.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
from typing import Any

from fastapi import APIRouter

from .base import Context, Source

SEP = "\x1f"


class GitSource(Source):
    name = "git"
    poll_s = 30.0

    def __init__(self, ctx: Context):
        super().__init__(ctx)
        self.data: dict[str, Any] = {}

    def _git(self, *args: str) -> str | None:
        env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
        try:
            out = subprocess.run(["git", "-C", str(self.ctx.settings.repo_root), *args], capture_output=True,
                                 text=True, timeout=5, env=env, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return out.stdout.strip() if out.returncode == 0 else None

    def _read(self) -> dict[str, Any]:
        log = self._git("log", "-n", "20", f"--format=%h{SEP}%an{SEP}%aI{SEP}%s") or ""
        commits = []
        for line in log.splitlines():
            parts = line.split(SEP)
            if len(parts) == 4:
                commits.append({"hash": parts[0], "author": parts[1], "date": parts[2], "subject": parts[3]})
        status = self._git("status", "--porcelain", "--untracked-files=no")
        return {"branch": self._git("rev-parse", "--abbrev-ref", "HEAD"), "commit": self._git("rev-parse", "--short",
                                                                                              "HEAD"),
                "dirty": len(status.splitlines()) if status is not None else None, "commits": commits,
                "available": bool(commits)}

    async def refresh(self) -> None:
        self.data = await asyncio.to_thread(self._read)

    def info(self) -> dict[str, Any]:
        return {"branch": self.data.get("branch"), "commit": self.data.get("commit")}

    def routes(self, router: APIRouter) -> None:
        router.get("")(self.get)

    async def get(self) -> dict[str, Any]:
        return self.data
