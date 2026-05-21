#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""Decrypt WeChat 4.x databases into a db_storage directory."""

from __future__ import annotations

import argparse
import json
import os
import re
from multiprocessing import freeze_support
from pathlib import Path
from types import SimpleNamespace

from wechat_export_toolkit.vendor_path import add_vendor_to_path


def valid_key(value: str) -> str:
    value = value.strip()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", value):
        raise argparse.ArgumentTypeError("database key must be 64 hex characters")
    return value


def default_output_root() -> Path:
    return Path.cwd() / "data" / "decrypted"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Decrypt WeChat 4.x databases. Pass the DB key via WECHAT_DB_KEY or --key."
    )
    parser.add_argument("--list", action="store_true", help="Only list detected WeChat accounts")
    parser.add_argument("--wxid", help="Target account wxid. Required when multiple accounts are detected")
    parser.add_argument("--wechat-dir", type=Path, help="Manual WeChat data directory, e.g. E:\\xwechat_files\\wxid_xxx_0000")
    parser.add_argument("--output-root", type=Path, default=default_output_root())
    parser.add_argument("--key", type=valid_key, help="Database key. Prefer WECHAT_DB_KEY to avoid shell history")
    parser.add_argument("--key-env", default="WECHAT_DB_KEY", help="Environment variable that stores the database key")
    return parser.parse_args()


def detect_accounts():
    from wxManager.decrypt import get_info_v4

    return list(get_info_v4())


def print_accounts(accounts) -> None:
    if not accounts:
        print("No WeChat 4.x account was detected.")
        return
    for index, account in enumerate(accounts, start=1):
        wxid = getattr(account, "wxid", "")
        nick = getattr(account, "nick_name", "")
        wx_dir = getattr(account, "wx_dir", "")
        version = getattr(account, "version", "")
        has_key = bool(getattr(account, "key", ""))
        print(f"[{index}] wxid={wxid} nick={nick} version={version} key_detected={has_key} wx_dir={wx_dir}")


def select_account(args: argparse.Namespace, accounts):
    if args.wechat_dir:
        if not args.wxid:
            raise SystemExit("--wxid is required when --wechat-dir is used")
        return SimpleNamespace(wxid=args.wxid, nick_name=args.wxid, wx_dir=str(args.wechat_dir), key="")

    if args.wxid:
        for account in accounts:
            if getattr(account, "wxid", "") == args.wxid:
                return account
        raise SystemExit(f"Cannot find wxid in detected accounts: {args.wxid}")

    if len(accounts) == 1:
        return accounts[0]

    print_accounts(accounts)
    raise SystemExit("Multiple or no accounts detected. Re-run with --wxid, or use --wechat-dir plus --wxid.")


def read_key(args: argparse.Namespace, account) -> str:
    key = args.key or os.environ.get(args.key_env) or getattr(account, "key", "")
    if not key:
        raise SystemExit(f"No database key found. Set ${args.key_env} or pass --key.")
    try:
        return valid_key(key)
    except argparse.ArgumentTypeError as exc:
        raise SystemExit(str(exc)) from exc


def decrypt_account(args: argparse.Namespace, account) -> Path:
    from wxManager import Me
    from wxManager.decrypt import decrypt_v4
    from wxManager.decrypt.decrypt_dat import get_decode_code_v4

    key = read_key(args, account)
    wx_dir = str(Path(getattr(account, "wx_dir")).resolve())
    wxid = getattr(account, "wxid")
    output_dir = (args.output_root / wxid).resolve()

    me = Me()
    me.wx_dir = wx_dir
    me.wxid = wxid
    me.name = getattr(account, "nick_name", "") or wxid
    me.xor_key = get_decode_code_v4(wx_dir)

    print(f"Decrypting wxid={wxid}")
    print(f"Source: {wx_dir}")
    print(f"Output: {output_dir}")
    decrypt_v4.decrypt_db_files(key, src_dir=wx_dir, dest_dir=str(output_dir))

    db_storage = output_dir / "db_storage"
    db_storage.mkdir(parents=True, exist_ok=True)
    with (db_storage / "info.json").open("w", encoding="utf-8") as f:
        json.dump(me.to_json(), f, ensure_ascii=False, indent=4)

    print(f"Done: {db_storage}")
    return db_storage


def main() -> int:
    freeze_support()
    add_vendor_to_path()
    args = parse_args()
    accounts = detect_accounts()
    if args.list:
        print_accounts(accounts)
        return 0
    account = select_account(args, accounts)
    decrypt_account(args, account)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
