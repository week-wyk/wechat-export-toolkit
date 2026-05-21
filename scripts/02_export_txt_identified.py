#!/usr/bin/env python
# -*- coding: utf-8 -*-

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wechat_export_toolkit.cli.export_txt_identified import main


if __name__ == "__main__":
    raise SystemExit(main())
