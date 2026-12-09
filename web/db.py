# -*- coding: utf-8 -*-
"""
db.py   账本的数据库版本（SQLite）

为什么要把 CSV 换掉：

    CSV 像一本 Excel 表。想找「极简风」的记录，只能从头翻到尾，
    一条条看"风格"那一列。8 条还行，800 条就慢，8 万条就卡死。

    SQLite 像档案柜。每个抽屉贴了标签，你说「风格是极简风的都给我」，
    它直接按标签抽，不用翻全本。

    CSV 还有两个实际麻烦：

        1. 两个人同时写，后写的会把前面的冲掉
        2. 想查「12 月之后 + 极简风 + 产品名含雪绒」这种组合条件，
           得把整个文件读进内存，在 Python 里一条条筛

    SQLite 就一个文件（暖爪咖啡.db），不用装服务器，Python 自带。

    这里用的 SQL 就四句，够用了：
        CREATE TABLE   建一张表（相当于新建一个抽屉，规定好放哪几栏）
        INSERT INTO    往里塞一行
        SELECT         往外拿
        COUNT(*)       数有几行
"""

import sqlite3
from contextlib import closing
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DB_FILE = BASE_DIR / "暖爪咖啡.db"


# 建表语句。
#
# 读法：建一张叫 history 的表，如果它已经存在就跳过（IF NOT EXISTS）。
# 括号里是栏目，每行是「栏名 类型 约束」。
#
#   id         编号，整数，主键（每行的唯一身份证），自动递增
#   created_at 创建时间，文本，不许为空
#   product    产品名，文本，不许为空
#   season     季节，文本
#   style      风格，文本
#   content    文案正文，文本
#
# 为什么时间存成文本而不是日期类型？
# 因为我们要的格式是 "2026-12-08 21:58"，这种写法按字符串排序，
# 结果和按时间排序是一样的（年月日时分，位数固定）。省事。
SCHEMA = """
CREATE TABLE IF NOT EXISTS history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    product    TEXT NOT NULL,
    season     TEXT,
    style      TEXT,
    content    TEXT
);
"""


def get_conn():
    """打开数据库连接。

    row_factory 这一行很重要，但没有它也能跑：
        默认情况下，查出来的一行是个元组 (1, "2026-12-08", "雪绒拿铁", ...)，
        你只能按位置取：row[2]。
        设置了 sqlite3.Row 之后，可以按名字取：row["product"]。
        后者可读性好太多，改字段顺序也不会取错。
    """
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """建表。重复调用没关系，IF NOT EXISTS 会兜住。"""
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    with closing(get_conn()) as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def insert_record(created_at, product, season, style, content):
    """塞一条记录进去。

    注意 SQL 里那几个问号 ?：
        不能直接把变量拼进字符串，那样会被 SQL 注入攻击
        （别人在输入框里填一段 SQL，就能把你的库删了）。
        ? 是占位符，真正的值作为第二个参数单独传进去，
        数据库会自己处理转义。这是标准写法，记住就行。
    """
    with closing(get_conn()) as conn:
        conn.execute(
            "INSERT INTO history (created_at, product, season, style, content) "
            "VALUES (?, ?, ?, ?, ?)",
            (created_at, product, season, style, content),
        )
        conn.commit()


def count_records():
    """数一数表里一共有几条记录。

    TODO 你来写（就一句 SQL）：

        目标：让这个函数返回表里有多少行。

        要写的是一句 SQL，然后用 fetchone() 取出结果。

        SQL 的结构是这样的：
            SELECT  要拿什么   FROM  从哪张表拿

        数行数用 COUNT(*)，表名是 history。

        所以整句是：
            SELECT COUNT(*) FROM history

        写完大概是这个形状（自己敲一遍）：
            with closing(get_conn()) as conn:
                row = conn.execute("这里是你的SQL").fetchone()
            return row[0]

        最后那个 row[0] 是什么？
            查出来的结果是一行，里面只有一列（那个数字）。
            row[0] 就是取这一行的第 0 列。因为只有一列，就是它。
    """
    with closing(get_conn()) as conn:
        row = conn.execute("SELECT COUNT(*) FROM history").fetchone()
    return row[0]


def query_records(keyword="", style_filter=""):
    """按条件查记录，最新的排前面。返回 list，每项是 sqlite3.Row。

    这里演示 SQL 的 WHERE 怎么拼：
        如果有关键词，就加 LIKE（模糊匹配，% 代表任意字符）
        如果有风格，就加等号

    为什么用参数化（?）而不是拼字符串：
        用户可能输入带引号的内容，直接拼会报错或者被注入。
    """
    sql = "SELECT * FROM history WHERE 1=1"
    params = []

    if keyword:
        sql += " AND product LIKE ?"
        params.append(f"%{keyword}%")

    if style_filter:
        sql += " AND style = ?"
        params.append(style_filter)

    sql += " ORDER BY created_at DESC"

    with closing(get_conn()) as conn:
        rows = conn.execute(sql, params).fetchall()

    return rows