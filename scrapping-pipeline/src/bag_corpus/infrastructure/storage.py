"""The raw layer on disk: every payload and file as received, content-addressed and never overwritten.

``raw/<kind>/<sha[:2]>/<sha>.<ext>[.gz]``: the same bytes are stored once however often they are fetched, and a
version row in Postgres points at its exact bytes, so any Markdown can be re-derived from what was received.
"""

from __future__ import annotations

import gzip
import hashlib
import os
import tempfile
from pathlib import Path


class FileBlobStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def put(self, data: bytes, *, kind: str, extension: str, compress: bool = True) -> tuple[str, str]:
        """Store ``data``; returns (relative path, sha256 of the original bytes)."""
        sha = hashlib.sha256(data).hexdigest()
        rel = Path(kind) / sha[:2] / f"{sha}.{extension.lstrip('.')}{'.gz' if compress else ''}"
        path = self.root / rel
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            body = gzip.compress(data, mtime=0) if compress else data
            fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(body)
                os.replace(tmp, path)          # atomic: a reader never sees half a file
            except BaseException:
                Path(tmp).unlink(missing_ok=True)
                raise
        return rel.as_posix(), sha

    def get(self, path: str) -> bytes:
        data = (self.root / path).read_bytes()
        return gzip.decompress(data) if path.endswith(".gz") else data
