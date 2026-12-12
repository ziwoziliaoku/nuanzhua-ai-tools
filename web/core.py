# -*- coding: utf-8 -*-
"""
core.py   暖爪咖啡 · 文案工具的核心逻辑（供网页版调用）

为什么要把逻辑单独抽出来：
    原来的 11-copywriter-v4.py 里，逻辑和"怎么跟人打交道"混在一起：
        input() 问用户要产品名
        print() 把结果显示在屏幕上
    这两件事在网页里都不成立 —— 网页没有键盘输入，屏幕也不是那个终端。

    所以这里只留"算"的部分：拼提示词、调模型、存文件、读账本。
    至于结果怎么送到用户眼前，交给 app.py 决定。

这个文件不认识"网页"，也不认识"命令行"，谁都能用。
"""

import os
import re
import time
from datetime import datetime
from pathlib import Path

from openai import OpenAI

# db.py 就躺在同一个目录里，直接 import 就能用
import db


# ========== 路径 ==========

# 这个文件在 代码练习/web/ 下面，往上一层就是原来的工作目录
BASE_DIR = Path(__file__).resolve().parent.parent

OUTPUT_DIR = BASE_DIR / "批量生成结果"

# 旧的 CSV 账本（历史记录.csv）从现在起冻结：
# 不再写、不再读，只留作迁移前的备份。
# 所有账本数据都存进 暖爪咖啡.db，由 db.py 负责。
# 路径定义在 db.py 里的 DB_FILE，这里不再重复写一遍——
# 同一个东西只在两个地方各写一份路径，迟早会改漏一个。

API_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"


# ========== 风格模板 ==========

STYLE_TEMPLATES = {
    "极简风": "极简高级感，纯色干净背景，留白充足，构图克制优雅",
    "治愈系": "暖萌治愈风格，柔和光线，温暖氛围，可爱细节丰富",
    "复古风": "复古质感，低饱和度胶片色调，怀旧咖啡店氛围，颗粒细腻",
    "高级感": "精品商业摄影质感，光影层次丰富，材质细节细腻，杂志级排版",
    "国风": "新中式国潮风格，水墨晕染背景，朱砂红与黛蓝配色，古典雅致",
}

DEFAULT_STYLE = "极简风"


# ========== 模型客户端 ==========

_client = None


def get_client():
    """第一次调用时才创建客户端。

    这里跟命令行版最大的不同，值得单独说：

        命令行版是这么写的 ——
            API_KEY = os.getenv("ARK_API_KEY")
            if not API_KEY:
                raise ValueError("没有配置密钥")
            client = OpenAI(...)

        这段在文件最外层，一 import 就执行。命令行里这么写没问题：
        双击运行，报错直接打在窗口上，你一眼就看到。

        但网页版这么写会怎样？
        服务器启动的那一刻就崩了。浏览器打开只看到"无法连接"，
        没有任何提示，因为你连报错都还没来得及看到 —— 服务根本没起来。

        所以配置检查要推迟到"真的要用的时候"。没配好时，
        服务照常启动，页面照常打开，点生成的那一刻才告诉你缺什么。
    """
    global _client
    if _client is not None:
        return _client

    api_key = os.getenv("ARK_API_KEY")
    model = os.getenv("ARK_MODEL")

    if not api_key:
        raise RuntimeError("没有读到 ARK_API_KEY。请先配置环境变量再启动。")
    if not model:
        raise RuntimeError("没有读到 ARK_MODEL。请先配置环境变量再启动。")

    # timeout 必须显式给。不给的话 SDK 默认十分钟，
    # 网络卡住时的表现就是「页面一直转圈」，看不出是在等还是死了。
    # 给 120 秒：模型正常 20–60 秒出结果，超过两分钟基本就是出问题了。
    _client = OpenAI(api_key=api_key, base_url=API_BASE_URL, timeout=120.0)
    return _client


def get_model_name():
    return os.getenv("ARK_MODEL", "")


# ========== 拼提示词 ==========

def build_prompt(product, season, color, style):
    """把产品信息和风格拼成给 AI 的完整提示词。"""
    style_desc = STYLE_TEMPLATES.get(style, style)

    return f"""你是一个 AI 绘图提示词专家。请为咖啡品牌「暖爪咖啡 WARM PAW」撰写一份可直接用于即梦等 AI 绘图工具的商业海报提示词，并生成三组小红书宣传文案。

产品信息：
- 产品：{product}
- 季节：{season}限定
- 主色调：{color}
- 视觉风格：{style_desc}
- 画面比例：3:4 竖版商业海报
- 品牌角色：Q版小熊猫吉祥物，橘红色毛发、白色面部斑纹、深棕色环纹大尾巴、圆润粗描边
- 品牌视觉：精品咖啡品牌，商业产品摄影与可爱插画融合
- 提示词必须包含：产品主体描述、场景与道具、视觉风格、色彩搭配、品牌角色位置、构图与排版要求
- 提示词要具体、完整，可以直接复制到 AI 绘图工具中使用

请严格按以下结构输出：
【海报生成提示词】
输出一段完整详细的绘图提示词，不要解释创作过程。

【小红书文案】
生成 3 组文案。每组包含：主标题、副标题、品牌 slogan、3 个卖点关键词。
各组之间清楚分隔，内容简洁，突出产品和季节特色。
"""


# ========== 调模型 ==========

def call_ai(prompt, max_retries=2):
    """调模型，失败自动重试。

    为什么用流式（stream=True），而不是等它一次性返回：
    请求要穿过网关，链路上有个约 60 秒的空闲超时——连接还连着、
    但一分钟内一个字节都没动，就会被判定为卡死并掐断（报 503）。
    非流式要等模型把整篇写完才一次性交出来，而模型"先想再写"动辄
    一分钟以上（实测首字等了 48 秒），这段时间连接完全静默，正好撞上超时。
    流式则是模型每写几个字就吐一小块，连接一直在动，不会触发空闲超时。
    """
    client = get_client()
    system_content = (
        "你是专业的 AI 绘图提示词工程师和咖啡品牌文案专家，"
        "擅长精品咖啡品牌视觉与商业宣传文案。"
    )

    last_error = None
    for attempt in range(1, max_retries + 2):
        try:
            stream = client.chat.completions.create(
                model=get_model_name(),
                messages=[
                    {"role": "system", "content": system_content},
                    {"role": "user", "content": prompt},
                ],
                stream=True,
            )
            # 流式返回的是一堆小碎片，要自己拼回完整文本。
            # delta.content 在首块和末块可能是 None（只有角色或结束标记），得跳过。
            pieces = []
            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    pieces.append(chunk.choices[0].delta.content)
            result = "".join(pieces)
            if result.strip():
                return result
            last_error = RuntimeError("模型返回了空内容。")
        except Exception as error:
            last_error = error

        # 失败必须记下原因。只打「失败了」等于没记——
        # 事后翻日志只知道挂了，不知道挂在哪。
        print(f"  [服务端] 调用失败（第 {attempt} 次）：{type(last_error).__name__}: {last_error}")
        print("  [服务端] 2 秒后重试")
        time.sleep(2)

    raise last_error


# ========== 存结果 ==========

def safe_filename(name):
    """清掉 Windows 文件名不允许的字符。"""
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def save_result(product, content):
    """保存成 txt，返回文件名。"""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"提示词-{safe_filename(product)}.txt"
    path.write_text(content, encoding="utf-8")
    return path.name


def append_history(product, season, style, content):
    """往账本追加一条。现在写进数据库，不再写 CSV。"""
    db.insert_record(
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        product=product,
        season=season,
        style=style,
        content=content,
    )


# ========== 查账本 ==========

def query_history(keyword="", style_filter=""):
    """返回符合条件的记录列表（不是打印）。

    这里藏着一件重要的事：**接口保持不变**。

    外面（app.py、前端页面）拿到的还是
        [{"时间": ..., "产品": ..., "文案": ...}, ...]
    跟以前从 CSV 读出来的一模一样，所以那些代码一行都不用改。

    底下换成数据库了，但外面看不出来。这就是"换发动机不换方向盘"：
    内部实现可以整体替换，只要对外的形状不变，上层就不受影响。

    如果直接返回 sqlite3.Row，app.py 里的 row.get("时间") 就会崩——
    Row 只支持 row["时间"]，没有 .get()。所以在这里翻译成普通字典。
    """
    rows = db.query_records(keyword, style_filter)

    return [
        {
            "时间": row["created_at"],
            "产品": row["product"],
            "季节": row["season"],
            "风格": row["style"],
            "文案": row["content"],
        }
        for row in rows
    ]


def count_history():
    """账本里一共多少条。页面上要显示这个数。

    以前是数 CSV 的行，现在直接问数据库。

    以前那个坑值得留着记：CSV 里一条文案带换行会占十几行，
    文件 181 行其实只有 9 条记录，按行数会数错。
    数据库里一行就是一条，这个问题从根上没了。
    """
    return db.count_records()


def init_db():
    """建表。

    app.py 启动时调一次，保证表一定存在。
    如果数据库文件被误删，服务重启会自动建出一张空表，
    而不是一访问就报「no such table」。
    """
    db.init_db()
