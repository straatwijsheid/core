"""Read a build input once per process. The rules and the reconciliation read the same large files many times over in one run; a file that is
rewritten (a new size or modification time) is read again. Callers must not change what they get back."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=8)
def _load(path: str, mtime_ns: int, size: int, loader):
    return loader(Path(path))


def read(path: Path, loader):
    """`loader(path)`, remembered until the file changes. `loader` must be a module-level function (it is part of the key)."""
    st = Path(path).stat()
    return _load(str(path), st.st_mtime_ns, st.st_size, loader)
