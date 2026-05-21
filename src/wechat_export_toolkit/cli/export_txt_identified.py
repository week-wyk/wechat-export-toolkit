#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""Export WeChat chats to TXT with stable sender identity labels."""

from __future__ import annotations

import argparse
import sqlite3
import sys
import time
import traceback
from contextlib import redirect_stdout
from pathlib import Path
from typing import Iterable

import zstandard as zstd

from wechat_export_toolkit.vendor_path import add_vendor_to_path


def default_output_dir() -> Path:
    return Path.cwd() / "data" / "export_txt_identified"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Batch export WeChat chats to identified TXT files.")
    parser.add_argument("--db-dir", type=Path, required=True, help="Decrypted db_storage directory")
    parser.add_argument("--output-dir", type=Path, default=default_output_dir(), help="Output directory")
    parser.add_argument("--contact", action="append", help="Export only this wxid. Can be used more than once")
    parser.add_argument("--start", default="1900-01-01 00:00:00", help="Start time")
    parser.add_argument("--end", default="2035-01-01 00:00:00", help="End time")
    parser.add_argument("--include-empty", action="store_true", help="Also export contacts with no messages")
    parser.add_argument("--no-raw-fallback", action="store_true", help="Do not write raw TXT when normal parsing fails")
    parser.add_argument("--log-file", type=Path, help="Optional log file. Defaults to <output-dir>.log")
    return parser.parse_args()


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, data):
        for stream in self.streams:
            stream.write(data)
            stream.flush()

    def flush(self):
        for stream in self.streams:
            stream.flush()


def patch_hardlink_tables() -> None:
    """Support WeChat 4.x hardlink tables named *_v4 as well as *_v3."""
    from wxManager.db_v4.hardlink import HardLinkDB

    def table_exists(db: sqlite3.Connection, table_name: str) -> bool:
        cursor = db.cursor()
        cursor.execute("select name from sqlite_master where type='table' and name=?", [table_name])
        return cursor.fetchone() is not None

    def table_for(self: HardLinkDB, kind: str) -> str:
        if kind not in {"image", "video", "file"}:
            raise ValueError(f"unexpected hardlink kind: {kind}")
        for table_name in (f"{kind}_hardlink_info_v4", f"{kind}_hardlink_info_v3"):
            if table_exists(self.DB, table_name):
                return table_name
        return f"{kind}_hardlink_info_v3"

    def get_by_md5(self: HardLinkDB, kind: str, md5: str):
        table_name = table_for(self, kind)
        sql = f"""
        select file_size,type,file_name,dir2id.username,dir2id2.username,_rowid_,modify_time,extra_buffer
        from {table_name}
        join dir2id on dir2id.rowid = dir1
        left join dir2id as dir2id2 on dir2id2.rowid = dir2 and dir2 != 0
        where md5=?
        """
        cursor = self.DB.cursor()
        cursor.execute(sql, [md5])
        result = cursor.fetchall()
        return result[0] if result else None

    def create_index(self: HardLinkDB):
        cursor = self.DB.cursor()
        for kind in ("image", "video", "file"):
            table_name = table_for(self, kind)
            try:
                cursor.execute(f"create index if not exists {table_name}_md5 on {table_name}(md5)")
            except sqlite3.Error:
                pass
        self.commit()
        cursor.close()

    HardLinkDB.create_index = create_index
    HardLinkDB.get_image_by_md5 = lambda self, md5: get_by_md5(self, "image", md5)
    HardLinkDB.get_video_by_md5 = lambda self, md5: get_by_md5(self, "video", md5)
    HardLinkDB.get_file_by_md5 = lambda self, md5: get_by_md5(self, "file", md5)


def decode_content(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        try:
            data = zstd.ZstdDecompressor().decompress(value).strip(b"\x00").strip()
            return data.decode("utf-8", errors="replace").strip()
        except Exception:
            return value.hex()
    return str(value)


def safe_filename(value: str) -> str:
    cleaned = "".join("_" if ch in '\\/:*?"<>|\r\n\t' else ch for ch in value).strip(" .")
    return cleaned or "未命名"


def raw_messages(database, username: str, time_range) -> list:
    if username.startswith("gh_"):
        return database.biz_message_db.get_messages_by_username(username, time_range)
    return database.message_db.get_messages_by_username(username, time_range)


def write_raw_fallback(database, contact, output_dir: Path, time_range) -> Path:
    from wxManager.model import Me, MessageType

    origin_path = output_dir / "聊天记录" / f"{safe_filename(contact.remark)}({contact.wxid})"
    origin_path.mkdir(parents=True, exist_ok=True)
    file_path = origin_path / f"{safe_filename(contact.remark)}_raw_fallback.txt"

    lines = []
    for message in raw_messages(database, contact.wxid, time_range):
        sender_id = message[4]
        role = "我" if sender_id == Me().wxid else "对方"
        str_time = message[6]
        type_name = MessageType.name(message[2])
        content = decode_content(message[12])
        if contact.wxid.endswith("@chatroom") and role != "我" and isinstance(content, str):
            content = ":".join(content.split(":")[1:]).strip()
        lines.append(f"{str_time} [{role}] {sender_id} type={message[2]} {type_name}\n{content}")

    with file_path.open("w", encoding="utf-8", newline="") as f:
        f.write("\n\n".join(lines))
    return file_path


class IdentifiedTxtExporter:
    @staticmethod
    def build():
        from exporter.config import FileType
        from exporter.exporter_txt import TxtExporter
        from wxManager import MessageType

        class _Exporter(TxtExporter):
            def title(self, message):
                if message.type == MessageType.System:
                    return f"{message.str_time} [系统] {message.sender_id} {message.display_name}"
                role = "我" if message.is_sender else "对方"
                return f"{message.str_time} [{role}] {message.sender_id} {message.display_name}"

        return _Exporter, FileType


def contacts_to_export(database, selected: Iterable[str] | None):
    if selected:
        return [database.get_contact_by_username(wxid) for wxid in selected]
    return database.get_contacts()


def export_all(args: argparse.Namespace) -> tuple[int, int]:
    from wxManager import DatabaseConnection

    patch_hardlink_tables()
    exporter_cls, file_type = IdentifiedTxtExporter.build()

    db_dir = args.db_dir.resolve()
    output_dir = args.output_dir.resolve()
    time_range = [args.start, args.end]

    conn = DatabaseConnection(str(db_dir), 4)
    database = conn.get_interface()
    if database is None:
        raise SystemExit(f"Failed to initialize database: {db_dir}")

    contacts = contacts_to_export(database, args.contact)
    ok = 0
    failed = 0

    print(f"db_dir={db_dir}")
    print(f"output_dir={output_dir}")
    print(f"contacts={len(contacts)}")

    for index, contact in enumerate(contacts, start=1):
        try:
            raw_count = len(raw_messages(database, contact.wxid, time_range))
            if raw_count == 0 and not args.include_empty:
                continue

            print(f"[{index}/{len(contacts)}] TXT {contact.remark} ({contact.wxid}) messages={raw_count}")
            exporter = exporter_cls(
                database,
                contact,
                output_dir=str(output_dir),
                type_=file_type.TXT,
                message_types=None,
                time_range=time_range,
                group_members=None,
            )
            exporter.start()
            ok += 1
        except Exception:
            print(f"[error] normal export failed: {contact.wxid}")
            print(traceback.format_exc())
            if args.no_raw_fallback:
                failed += 1
                continue
            try:
                path = write_raw_fallback(database, contact, output_dir, time_range)
                print(f"[fallback] wrote raw TXT: {path}")
                ok += 1
            except Exception:
                failed += 1
                print(f"[error] raw fallback failed: {contact.wxid}")
                print(traceback.format_exc())

    return ok, failed


def main() -> int:
    add_vendor_to_path()
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    log_file = args.log_file or args.output_dir.with_suffix(".log")
    log_file.parent.mkdir(parents=True, exist_ok=True)

    started = time.time()
    with log_file.open("w", encoding="utf-8") as log:
        with redirect_stdout(Tee(sys.stdout, log)):
            ok, failed = export_all(args)
            seconds = time.time() - started
            print(f"done ok={ok} failed={failed} seconds={seconds:.2f}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
