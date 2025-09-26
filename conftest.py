#!/usr/bin/env python3
# Pytest configuration and helpers

# Explicitly ignore non-test scripts and backups that match pytest's discovery pattern
collect_ignore = [
    "test_server.py",                    # Flask app runner, not a pytest test
    "test_local_features.py",            # CLI script, not a pytest test
    "backup_20250908_091014/test_server.py",
]

# Also allow glob pattern ignoring for any future backups
collect_ignore_glob = ["backup_*/test_server.py"]

# Force-ignore problematic modules from pytest collection
def pytest_ignore_collect(path, config):
    import os
    try:
        full = str(path)
        basename = os.path.basename(full)
        # Do not collect Flask app runner or CLI scripts as tests
        if basename in ("test_server.py", "test_local_features.py"):
            return True
        # Ignore any backup snapshot test_server.py
        if "backup_" in full and basename == "test_server.py":
            return True
    except Exception:
        return False
