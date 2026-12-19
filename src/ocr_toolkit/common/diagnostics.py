"""Independent output descriptors for best-effort CLI diagnostics."""

import os
import stat
import sys


def nonblocking_writer(descriptor: int) -> int | None:
    """Return a caller-owned writer without altering the inherited descriptor flags."""
    flags = os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK
    terminal = os.isatty(descriptor)
    if terminal:
        path = os.ttyname(descriptor)
    elif sys.platform == "linux" and stat.S_ISFIFO(os.fstat(descriptor).st_mode):
        path = f"/proc/self/fd/{descriptor}"
    else:
        return None
    writer = os.open(path, flags)
    keep = False
    try:
        keep = not os.get_blocking(writer) and (
            terminal or os.path.samestat(os.fstat(descriptor), os.fstat(writer))
        )
        return writer if keep else None
    finally:
        if not keep:
            os.close(writer)
