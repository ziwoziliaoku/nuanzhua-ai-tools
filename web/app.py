# -*- coding: utf-8 -*-
"""
app.py   暖爪咖啡 · 文案工具网页版

启动方式（二选一）：
    双击 start-web.bat
    或在这个目录下命令行：
        cd 代码练习\\web
        python -m uvicorn app:app --reload

然后浏览器打开：http://127.0.0.1:8000

---

这里做的事，说白了就是三步：

    1. 浏览器要一个页面      → 我们把 index.html 发过去
    2. 用户在页面上点"生成"  → 浏览器把表单内容发过来，我们调 core，把结果发回去
    3. 用户在页面上查历史    → 浏览器问，我们从账本取数据发回去

跟命令行版比，最大的区别是"谁在什么时候跟人打交道"：
    命令行是 程序停下来等人敲键盘
    网页是     浏览器随时来问，服务器答完就忘，不用等谁
"""

import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

# 保证从任何目录启动都能 import 到 core
sys.path.insert(0, str(Path(__file__).resolve().parent))

import core  # noqa: E402


app = FastAPI(title="暖爪咖啡 · 文案工具", version="1.0")

PAGE_FILE = Path(__file__).resolve().parent / "templates" / "index.html"

# 启动时先把表建好。
#
# 为什么不放在 core.py 的顶层 import 里？
# 因为那样"import 一下"就带副作用（建文件、改磁盘），
# 谁 import 谁中招，测试的时候很麻烦。
# 启动时显式调一次，意图清楚：这是服务启动要做的事。
core.init_db()


# ========== 数据格式（收什么样的数据，先声明清楚） ==========

class GenerateRequest(BaseModel):
    """用户提交的表单。字段名和前端约定好，对不上就报错。"""

    products: str = Field(..., description="产品名，多个用逗号分隔")
    season: str = Field("冬日", description="季节")
    color: str = Field("焦糖棕与米白", description="主色调")
    style: str = Field(core.DEFAULT_STYLE, description="风格")


# ========== 页面 ==========

@app.get("/", response_class=HTMLResponse)
def index():
    """把页面发过去。"""
    return PAGE_FILE.read_text(encoding="utf-8")


@app.get("/api/styles")
def styles():
    """前端要知道有哪些风格可选，不然只能写死。"""
    return {
        "ok": True,
        "styles": list(core.STYLE_TEMPLATES.keys()),
        "default": core.DEFAULT_STYLE,
        "total": core.count_history(),
    }


# ========== 生成 ==========

@app.post("/api/generate")
def generate(req: GenerateRequest):
    """生成文案。

    注意这里是 def 不是 async def。
    调用模型要等十几秒，这期间如果用 async def 加 time.sleep，
    整个服务会被卡住，别人连页面都打不开。
    写成普通 def，FastAPI 会自动把它丢到后台线程去跑，不挡路。
    """
    import re

    products = [p.strip() for p in re.split(r"[,，、\n]+", req.products) if p.strip()]
    if not products:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": "没有读到产品名，请填写后再试。"},
        )
    if len(products) > 8:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": f"一次最多 8 个产品，你填了 {len(products)} 个。"},
        )

    style = req.style if req.style in core.STYLE_TEMPLATES else core.DEFAULT_STYLE
    results = []

    for product in products:
        item = {"product": product, "style": style, "ok": True}
        try:
            prompt = core.build_prompt(product, req.season, req.color, style)
            content = core.call_ai(prompt)
            item["file"] = core.save_result(product, content)
            core.append_history(product, req.season, style, content)
            item["content"] = content
        except Exception as error:
            item["ok"] = False
            item["error"] = f"{type(error).__name__}: {error}"
        results.append(item)

    success = sum(1 for r in results if r["ok"])
    return {
        "ok": True,
        "season": req.season,
        "color": req.color,
        "style": style,
        "success": success,
        "failed": len(results) - success,
        "results": results,
        "total": core.count_history(),
    }


# ========== 查历史 ==========

@app.get("/api/history")
def history(keyword: str = "", style: str = ""):
    """按产品名关键词和风格查账本。两个参数都不填就查全部。"""
    rows = core.query_history(keyword.strip(), style.strip())
    return {
        "ok": True,
        "count": len(rows),
        "rows": [
            {
                "time": r.get("时间", ""),
                "product": r.get("产品", ""),
                "season": r.get("季节", ""),
                "style": r.get("风格", ""),
                "preview": (r.get("文案", "") or "")[:120],
            }
            for r in rows
        ],
    }


@app.get("/api/health")
def health():
    """自检：服务活着吗，密钥配了吗。"""
    import os

    return {
        "ok": True,
        "has_api_key": bool(os.getenv("ARK_API_KEY")),
        "has_model": bool(os.getenv("ARK_MODEL")),
    }
