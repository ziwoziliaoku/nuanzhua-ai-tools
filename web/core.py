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

import csv
import os
import re
import time
from datetime import datetime
from pathlib import Path

from openai import OpenAI


# ========== 路径 ==========

# 这个文件在 代码练习/web/ 下面，往上一层就是原来的工作目录
BASE_DIR = Path(__file__).resolve().parent.parent

OUTPUT_DIR = BASE_DIR / "批量生成结果"
HISTORY_FILE = BASE_DIR / "历史记录.csv"
HISTORY_FIELDS = ["时间", "产品", "季节", "风格", "文案"]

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

    _client = OpenAI(api_key=api_key, base_url=API_BASE_URL)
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
    """调模型，失败自动重试。"""
    client = get_client()
    system_content = (
        "你是专业的 AI 绘图提示词工程师和咖啡品牌文案专家，"
        "擅长精品咖啡品牌视觉与商业宣传文案。"
    )

    last_error = None
    for attempt in range(1, max_retries + 2):
        try:
            response = client.chat.completions.create(
                model=get_model_name(),
                messages=[
                    {"role": "system", "content": system_content},
                    {"role": "user", "content": prompt},
                ],
            )
            result = response.choices[0].message.content or ""
            if result.strip():
                return result
            last_error = RuntimeError("模型返回了空内容。")
        except Exception as error:
            last_error = error

        print(f"  [服务端] 调用失败（第 {attempt} 次），2 秒后重试")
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
    """往账本追加一条。"""
    is_new = not HISTORY_FILE.exists()

    with HISTORY_FILE.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=HISTORY_FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(
            {
                "时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "产品": product,
                "季节": season,
                "风格": style,
                "文案": content,
            }
        )


# ========== 查账本 ==========

def query_history(keyword="", style_filter=""):
    """返回符合条件的记录列表（不是打印）。

    这里也跟命令行版不一样：
        命令行版直接 print 出来就完事了。
        网页版要把数据交回去，由前端决定怎么显示。
        所以函数返回值，而不是打印。
    """
    if not HISTORY_FILE.exists():
        return []

    with HISTORY_FILE.open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    matched = []
    for row in rows:
        if keyword and keyword not in row.get("产品", ""):
            continue
        if style_filter and row.get("风格", "") != style_filter:
            continue
        matched.append(row)

    matched.sort(key=lambda r: r.get("时间", ""), reverse=True)
    return matched


def count_history():
    """账本里一共多少条。页面上要显示这个数。

    TODO 你来写：

        现在这里返回 0，所以页面上永远显示「账本共 0 条」，
        哪怕你之前生成过十几条。

        要做的就一件事：把历史记录.csv 里的行数数出来。

        思路（照抄 query_history 开头那几行就行）：
            1. 文件不存在 → 返回 0
            2. 打开文件读出来
            3. 返回读到的条数

        提示：用 len() 拿列表的长度。

        写完之后应该是这样（只是示意，自己动手写一遍）：
            if not HISTORY_FILE.exists():
                return 0
            with HISTORY_FILE.open("r", encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            return len(rows)
    """
    return 0
