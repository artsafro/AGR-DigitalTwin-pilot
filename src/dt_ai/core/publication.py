"""new-case: Atomic no-replace rename for staged outputs on the same filesystem."""
import ctypes
import errno
import os
import sys


def rename_new(source, target):
    """Refuse any competing entry, including an empty directory or dangling symlink."""
    if sys.platform == "win32":
        return os.rename(source, target)
    if sys.platform != "linux":
        raise OSError(errno.ENOTSUP, "no atomic no-replace rename", target)
    libc = ctypes.CDLL(None, use_errno=True)
    try:
        rename = libc.renameat2
    except AttributeError as exc:
        raise OSError(errno.ENOTSUP, "renameat2 unavailable", target) from exc
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    src, dst = os.fsencode(source), os.fsencode(target)
    if b"\0" in src or b"\0" in dst:
        raise ValueError("embedded null byte")
    at_fdcwd, no_replace = -100, 1
    if rename(at_fdcwd, src, at_fdcwd, dst, no_replace):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), target)
