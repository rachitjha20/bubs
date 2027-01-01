"""Start one command inside Bubs' fence (Linux), then become it. Standard library only, run as
``python -I fence_run.py SPEC -- command args...`` so nothing from the project folder is imported.

SPEC is JSON: {"ro": [folders or files it may read], "rw": [folders it may change], "probe": bool}.
The fence is Landlock (in Linux since 5.13, no admin rights): the command and everything it starts can open
only those paths, so Bubs' own folder, keys, ~/.ssh and other programs' /proc entries stay closed. A seccomp
filter also refuses new local (Unix) sockets, which would reach the desktop keyring over D-Bus. Signals to
programs outside the fence are refused where the kernel can (Landlock ABI 6).

If the fence can't be set up, it exits with code 97 and runs nothing: Bubs then asks the person first.
"""
import ctypes
import json
import os
import platform
import struct
import sys

FAIL = 97

# Landlock filesystem rights (linux/landlock.h)
EXECUTE, WRITE_FILE, READ_FILE, READ_DIR = 1, 2, 4, 8
REMOVE_DIR, REMOVE_FILE, MAKE_CHAR, MAKE_DIR, MAKE_REG, MAKE_SOCK, MAKE_FIFO, MAKE_BLOCK, MAKE_SYM = (
    16, 32, 64, 128, 256, 512, 1024, 2048, 4096)
REFER, TRUNCATE, IOCTL_DEV = 8192, 16384, 32768
FILE_ONLY = EXECUTE | WRITE_FILE | READ_FILE | TRUNCATE | IOCTL_DEV
SYS_CREATE, SYS_ADD, SYS_RESTRICT = 444, 445, 446      # the same number on every Linux architecture
PR_SET_NO_NEW_PRIVS, PR_SET_SECCOMP, SECCOMP_MODE_FILTER = 38, 22, 2
ARCH = {"x86_64": (0xC000003E, 41), "aarch64": (0xC00000B7, 198), "arm64": (0xC00000B7, 198)}


def _fail(why):
    sys.stderr.write(f"bubs fence: {why}\n")
    sys.exit(FAIL)


def _all_rights(abi):
    r = (EXECUTE | WRITE_FILE | READ_FILE | READ_DIR | REMOVE_DIR | REMOVE_FILE | MAKE_CHAR | MAKE_DIR | MAKE_REG
         | MAKE_SOCK | MAKE_FIFO | MAKE_BLOCK | MAKE_SYM)
    if abi >= 2:
        r |= REFER
    if abi >= 3:
        r |= TRUNCATE
    if abi >= 5:
        r |= IOCTL_DEV
    return r


def landlock(ro, rw):
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    abi = libc.syscall(SYS_CREATE, None, ctypes.c_size_t(0), ctypes.c_uint32(1))
    if abi < 1:
        _fail("Landlock is not available in this Linux kernel")
    handled = _all_rights(abi)
    read = EXECUTE | READ_FILE | READ_DIR
    if abi >= 6:
        attr = struct.pack("QQQ", handled, 0, 1 | 2)      # scope: abstract Unix sockets, signals
    elif abi >= 4:
        attr = struct.pack("QQ", handled, 0)
    else:
        attr = struct.pack("Q", handled)
    buf = ctypes.create_string_buffer(attr, len(attr))
    fd = libc.syscall(SYS_CREATE, buf, ctypes.c_size_t(len(attr)), ctypes.c_uint32(0))
    if fd < 0:
        _fail(f"couldn't make a Landlock rule set (errno {ctypes.get_errno()})")
    for paths, rights in ((ro, read), (rw, handled)):
        for p in paths:
            try:
                pfd = os.open(p, os.O_PATH | os.O_CLOEXEC)
            except OSError:
                continue                                       # a path this computer doesn't have
            try:
                allowed = rights if os.path.isdir(p) else rights & FILE_ONLY
                if p.startswith("/dev") or p == "/dev":
                    allowed = (handled if os.path.isdir(p) else handled & FILE_ONLY)
                rule = ctypes.create_string_buffer(struct.pack("=Qi", allowed & handled, pfd), 12)
                if libc.syscall(SYS_ADD, ctypes.c_int(fd), ctypes.c_int(1), rule, ctypes.c_uint32(0)) != 0:
                    _fail(f"couldn't add a Landlock rule for {p} (errno {ctypes.get_errno()})")
            finally:
                os.close(pfd)
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        _fail("couldn't set no_new_privs")
    if libc.syscall(SYS_RESTRICT, ctypes.c_int(fd), ctypes.c_uint32(0)) != 0:
        _fail(f"couldn't turn the Landlock fence on (errno {ctypes.get_errno()})")
    os.close(fd)
    return abi


class _SockFilter(ctypes.Structure):
    _fields_ = [("code", ctypes.c_ushort), ("jt", ctypes.c_ubyte), ("jf", ctypes.c_ubyte), ("k", ctypes.c_uint32)]


class _SockFprog(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.POINTER(_SockFilter))]


def no_unix_sockets():
    """seccomp: socket(AF_UNIX, ...) fails with EACCES. socketpair() (used for a child's pipes) still works."""
    arch = ARCH.get(platform.machine())
    if not arch:
        _fail(f"no socket filter for {platform.machine()}")
    audit, nr = arch
    LD, JEQ, RET = 0x20, 0x15, 0x06
    ALLOW, EACCES = 0x7FFF0000, 0x00050000 | 13
    prog = [
        (LD, 0, 0, 4), (JEQ, 1, 0, audit), (RET, 0, 0, ALLOW),      # another architecture's calls: leave them
        (LD, 0, 0, 0), (JEQ, 0, 3, nr),                               # not socket(): allow
        (LD, 0, 0, 16), (JEQ, 0, 1, 1),                               # domain AF_UNIX?
        (RET, 0, 0, EACCES), (RET, 0, 0, ALLOW),
    ]
    arr = (_SockFilter * len(prog))(*[_SockFilter(*i) for i in prog])
    fprog = _SockFprog(len(prog), arr)
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        _fail("couldn't set no_new_privs")
    if libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.byref(fprog), 0, 0) != 0:
        _fail(f"couldn't set the socket filter (errno {ctypes.get_errno()})")


def main(argv):
    if len(argv) < 2:
        _fail("usage: fence_run.py SPEC -- command ...")
    try:
        spec = json.loads(argv[1])
    except ValueError:
        _fail("bad spec")
    cmd = argv[3:] if len(argv) > 2 and argv[2] == "--" else []
    if not sys.platform.startswith("linux"):
        _fail("this fence is for Linux")
    no_unix_sockets()
    abi = landlock([str(p) for p in spec.get("ro") or []], [str(p) for p in spec.get("rw") or []])
    if spec.get("probe"):
        print(json.dumps({"ok": True, "abi": abi}))
        sys.stdout.flush()
        os._exit(0)
    if not cmd:
        _fail("no command")
    try:
        os.execvpe(cmd[0], cmd, os.environ)
    except OSError as e:
        sys.stderr.write(f"bubs fence: couldn't start {cmd[0]} ({e})\n")
        sys.exit(127)


if __name__ == "__main__":
    main(sys.argv)
