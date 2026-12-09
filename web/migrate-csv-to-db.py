# -*- coding: utf-8 -*-
"""
migrate-csv-to-db.py   把旧账本（CSV）里的记录搬进数据库

用法：
    cd 代码练习\\web
    python migrate-csv-to-db.py

做三件事：
    1. 建表（如果还没建）
    2. 检查表里是不是已经有数据，有就不再搬（防止搬两遍变成 16 条）
    3. 读 CSV 逐条写进数据库，最后报告搬了几条

注意：这个脚本只读 CSV，不改它、不删它。
      搬完之后 CSV 还在原地，你可以对照着看两边是不是一样。
"""

import csv
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import db


CSV_FILE = db.BASE_DIR / "历史记录.csv"


def count_in_db():
    """直接问数据库现在有几条。绕开 db.count_records，因为它还没写。"""
    with closing(db.get_conn()) as conn:
        row = conn.execute("SELECT COUNT(*) FROM history").fetchone()
    return row[0]


def main():
    print("=" * 52)
    print("  账本迁移：CSV → SQLite")
    print("=" * 52)

    if not CSV_FILE.exists():
        print(f"找不到旧账本：{CSV_FILE}")
        print("没有可搬的数据，先确认路径。")
        return

    with CSV_FILE.open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    print(f"旧账本：{len(rows)} 条记录")
    print(f"数据库：{db.DB_FILE}")
    print()

    db.init_db()
    existing = count_in_db()

    if existing > 0:
        print(f"表里已经有 {existing} 条了，不再重复搬。")
        print("如果你确实想重搬，把暖爪咖啡.db 删掉再运行这个脚本。")
        return

    ok = 0
    failed = 0

    for index, row in enumerate(rows, start=1):
        try:
            db.insert_record(
                created_at=row["时间"],
                product=row["产品"],
                season=row["季节"],
                style=row["风格"],
                content=row["文案"],
            )
            ok += 1
            print(f"  [{index}/{len(rows)}] {row['时间']}  {row['产品']}")
        except Exception as error:
            failed += 1
            print(f"  [{index}/{len(rows)}] 失败：{type(error).__name__}: {error}")

    print()
    print("=" * 52)
    print(f"成功 {ok} 条，失败 {failed} 条")
    print(f"现在数据库里有 {count_in_db()} 条")
    print("=" * 52)


if __name__ == "__main__":
    main()