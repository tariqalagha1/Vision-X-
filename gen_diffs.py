#!/usr/bin/env python3
import hashlib, pathlib, subprocess, sys, difflib, os, tempfile

def md5_bytes(b: bytes) -> str:
    h = hashlib.md5()
    h.update(b)
    return h.hexdigest().upper()

def md5_path(p: pathlib.Path) -> str:
    return md5_bytes(p.read_bytes())

def print_chat_box_server_diff():
    bak = pathlib.Path("chat_box_server.py.bak")
    cur = pathlib.Path("chat_box_server.py")
    if not bak.exists() or not cur.exists():
        print("chat_box_server.py.bak not found; skipping chat_box_server.py diff")
        return
    before = bak.read_text(encoding="utf-8", errors="ignore").splitlines()
    after = cur.read_text(encoding="utf-8", errors="ignore").splitlines()
    print("MD5 BEFORE (chat_box_server.py.bak):")
    print(md5_path(bak))
    print("MD5 AFTER  (chat_box_server.py):")
    print(md5_path(cur))
    print("")
    for line in difflib.unified_diff(before, after,
                                     fromfile="a/chat_box_server.py",
                                     tofile="b/chat_box_server.py",
                                     lineterm=""):
        print(line)

def get_git_file_at_head(path: str) -> bytes | None:
    try:
        out = subprocess.check_output(["git", "--no-pager", "show", f"HEAD:{path}"], stderr=subprocess.DEVNULL)
        return out
    except Exception:
        return None

def print_pytest_ini_diff():
    curp = pathlib.Path("pytest.ini")
    if not curp.exists():
        print("pytest.ini not found; skipping")
        return
    head_bytes = get_git_file_at_head("pytest.ini")
    cur_bytes = curp.read_bytes()
    if head_bytes is None:
        print("MD5 (pytest.ini AFTER):")
        print(md5_bytes(cur_bytes))
        print("git HEAD version unavailable; skipping unified diff for pytest.ini")
        return
    print("MD5 BEFORE (pytest.ini from HEAD):")
    print(md5_bytes(head_bytes))
    print("MD5 AFTER  (pytest.ini):")
    print(md5_bytes(cur_bytes))
    print("")
    before = head_bytes.decode("utf-8", errors="ignore").splitlines()
    after = cur_bytes.decode("utf-8", errors="ignore").splitlines()
    for line in difflib.unified_diff(before, after,
                                     fromfile="a/pytest.ini",
                                     tofile="b/pytest.ini",
                                     lineterm=""):
        print(line)

def main():
    print("=== Unified Diffs + MD5 ===")
    print("")
    print_chat_box_server_diff()
    print("")
    print_pytest_ini_diff()

if __name__ == "__main__":
    main()
