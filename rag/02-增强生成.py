# -*- coding: utf-8 -*-
"""
RAG 预研 · 第 2 步：增强生成（关 RAG / 开 RAG 对照）
========================================
第 1 步解决了「找得到」，这一步解决「找出来的东西到底有没有用」。

做法是把同一个产品、同一个主色、同一个风格，生成两遍：

    A 组（关 RAG）：照旧，只告诉模型产品信息
    B 组（开 RAG）：同样的提示词，尾巴上多贴 3 条历史文案当参考样本

唯一变量只有「有没有参考样本」，两篇的差别才能归功于检索。

脚本会自动算三个数字，不用你肉眼比：
    字数        —— 差太多说明 B 组被样本撑长了，得看是不是罗嗦
    四字重合率  —— 你的新文案和参考样本有多少四字片段撞上，越高说明学得越像
    泄漏        —— B 组里有没有直接写出样本里的别的产品名（这是硬伤）

一句话：关 RAG 是「让新人凭空写」，开 RAG 是「让他先翻三篇旧稿再写」。
"""

import importlib.util
import re
import sys
from pathlib import Path

这里 = Path(__file__).resolve().parent
WEB = 这里.parent / "web"
sys.path.insert(0, str(WEB))
import core  # noqa: E402  （复用网页版那套提示词和调用逻辑，不重写一遍）

# 把第 1 步的检索当成工具箱拿过来：切词、建索引、打分、语料全在那边
spec = importlib.util.spec_from_file_location("检索", 这里 / "01-检索-关键词版.py")
检索 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(检索)

配色 = "焦糖棕与米白"      # 两组必须同一个主色，否则变量不止一个
取几条样本 = 3
每条样本最多 = 600         # 样本全文 900 字左右，截到 600 字，控制提示词长度
结果目录 = 这里 / "对照结果"


def 拼参考段(命中: list[dict]) -> str:
    """把检索到的样本拼成一段「照着写」的说明。"""
    段落 = [
        "",
        "【参考样本】",
        "以下是本品牌过去写过的同类文案。请沿用它们的语感、句式和用词习惯，",
        "但产品必须换成上面这个新产品，不要出现样本里的其他产品名，也不要照抄原句。",
        "",
    ]
    for i, 文档 in enumerate(命中, start=1):
        正文 = 文档["原文"].strip()
        截断 = 正文[:每条样本最多] + ("……" if len(正文) > 每条样本最多 else "")
        段落.append(f"--- 样本 {i}（{文档['产品']} · {文档['季节']} · {文档['风格']}）---")
        段落.append(截断)
        段落.append("")
    return "\n".join(段落)


def 四字片段(文本: str) -> set[str]:
    """把文本切成四字片段，用来量「像不像」。标点空白先去掉。"""
    干净 = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", 文本)
    return {干净[i : i + 4] for i in range(len(干净) - 3)}


def 重合率(文本: str, 样本拼一起: str) -> float:
    我的 = 四字片段(文本)
    if not 我的:
        return 0.0
    样本 = 四字片段(样本拼一起)
    return len(我的 & 样本) / len(我的)


def 存文件(产品: str, 标记: str, 内容: str) -> Path:
    结果目录.mkdir(parents=True, exist_ok=True)
    path = 结果目录 / f"{core.safe_filename(产品)}-{标记}.txt"
    path.write_text(内容, encoding="utf-8")
    return path


def 跑一个产品(测试: dict, 语料: list[dict], 索引: tuple) -> dict:
    产品 = 测试["产品"].strip()
    季节 = 测试["季节"].strip() or "冬日"
    风格 = 测试["风格"].strip() or "治愈系"

    查询词 = 检索.切词(f"{产品} {季节} {风格}")
    分数 = 检索.打分(查询词, 索引, len(语料))
    排序 = sorted(range(len(分数)), key=lambda i: 分数[i][0], reverse=True)[:取几条样本]
    命中 = [语料[i] for i in 排序]

    print("=" * 72)
    print(f"产品：{产品} · {季节} · {风格}")
    print("抽到的样本：")
    for 名次, 文档 in enumerate(命中, start=1):
        print(f"  {名次}. {文档['产品']}（{文档['风格']}）")

    基础提示词 = core.build_prompt(产品, 季节, 配色, 风格)
    样本段 = 拼参考段(命中)
    样本拼一起 = "".join(d["原文"] for d in 命中)

    print("  A 组：关 RAG，开始生成……", flush=True)
    A = core.call_ai(基础提示词)
    print(f"       完成，{len(A)} 字", flush=True)

    print("  B 组：开 RAG，开始生成……", flush=True)
    B = core.call_ai(基础提示词 + 样本段)
    print(f"       完成，{len(B)} 字", flush=True)

    存A = 存文件(产品, "A-关RAG", A)
    存B = 存文件(产品, "B-开RAG", B)

    泄漏 = [
        d["产品"]
        for d in 命中
        if d["产品"] != 产品 and d["产品"] in B
    ]

    结果 = {
        "产品": 产品,
        "A字数": len(A),
        "B字数": len(B),
        "A重合": 重合率(A, 样本拼一起),
        "B重合": 重合率(B, 样本拼一起),
        "泄漏": 泄漏,
        "A路径": 存A,
        "B路径": 存B,
    }

    print(f"  四字重合率：A {结果['A重合']:.1%} → B {结果['B重合']:.1%}")
    print(f"  泄漏检查：{'有，写到了 ' + '、'.join(泄漏) if 泄漏 else '没有，样本产品名没被照抄'}")
    return 结果


def 主程序():
    语料 = 检索.读语料()
    if not 语料:
        print("数据库里没有历史文案，先跑一次网页版生成。")
        return
    索引 = 检索.建索引(语料)

    待测 = [t for t in 检索.我的测试 if t["产品"].strip()]
    if not 待测:
        print("第 1 步里一个测试产品都没填，先去填。")
        return

    print(f"语料 {len(语料)} 条，待测 {len(待测)} 个产品，每个产品两次调用（A / B）。")
    print("慢是正常的：每次 60～120 秒，别以为卡死了。\n")

    汇总 = []
    for 测试 in 待测:
        汇总.append(跑一个产品(测试, 语料, 索引))

    print("\n" + "=" * 72)
    print("汇总")
    print(f"{'产品':<16}{'A 字数':>8}{'B 字数':>8}{'A 重合':>9}{'B 重合':>9}{'泄漏':>6}")
    for r in 汇总:
        print(
            f"{r['产品']:<16}{r['A字数']:>8}{r['B字数']:>8}"
            f"{r['A重合']:>8.1%}{r['B重合']:>8.1%}{'有' if r['泄漏'] else '无':>6}"
        )
    print(f"\n文件在：{结果目录}")


if __name__ == "__main__":
    主程序()
