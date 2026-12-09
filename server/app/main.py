"""VeriCite 后端入口。

启动（在 server 目录下）：
    python -m uvicorn app.main:app --reload --port 8000

前端开发时用 vite 代理把 /api 打到 8000，两边同源，不需要处理跨域；
单独部署时这里已放开 CORS，但上线前应收紧到具体来源。
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .routers import audit, bootstrap, manuscripts, qa, rules, tasks, upload

app = FastAPI(
    title="VeriCite API",
    version="0.1.0",
    description="论文引用核验与报告生成系统 —— 后端接口",
)

# 开发期放开；上线前改成具体前端来源
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(bootstrap.router)
app.include_router(manuscripts.router)
app.include_router(upload.router)
app.include_router(tasks.router)
app.include_router(rules.router)
app.include_router(qa.router)
app.include_router(audit.router)


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    return {"ok": True, "service": "vericite", "version": app.version}


# 构建产物存在时，同一个端口就能同时提供前端页面与接口
DIST = Path(__file__).resolve().parents[2] / "web" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="static")
