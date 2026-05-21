from __future__ import annotations

import sys
from pathlib import Path


def vendor_root() -> Path:
    return Path(__file__).resolve().parent / "vendor"


def add_vendor_to_path() -> Path:
    root = vendor_root()
    if not (root / "wxManager").exists():
        raise SystemExit(f"Missing vendored wxManager package: {root}")
    root_text = str(root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
    return root
