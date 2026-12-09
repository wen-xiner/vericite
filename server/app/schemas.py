"""请求体模型。校验放在这里，接口里就少写一堆 if。"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, field_validator

StateCode = Literal["verified", "unsupported", "misattributed", "not_found", "unverifiable"]

USERNAME_RE = r"^[A-Za-z0-9_]{3,32}$"


class LoginIn(BaseModel):
    username: str
    password: str

    @field_validator("username")
    @classmethod
    def username_clean(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("请输入用户名")
        return v


class RegisterIn(BaseModel):
    username: str
    password: str
    displayName: str = ""
    # 自助注册只开放这两个角色；核查员 / 终审 / 管理员由管理员开通
    role: Literal["author", "reader"] = "author"

    @field_validator("username")
    @classmethod
    def username_rule(cls, v: str) -> str:
        v = (v or "").strip()
        if not re.match(USERNAME_RE, v):
            raise ValueError("用户名只能包含字母、数字、下划线，长度 3–32 位")
        return v

    @field_validator("password")
    @classmethod
    def password_rule(cls, v: str) -> str:
        if len(v or "") < 6:
            raise ValueError("密码至少 6 位")
        if len(v) > 128:
            raise ValueError("密码过长")
        return v

    @field_validator("displayName")
    @classmethod
    def display_clean(cls, v: str) -> str:
        return (v or "").strip()[:32]


class DecideIn(BaseModel):
    state: StateCode
    reason: str
    reviewer: str = ""

    @field_validator("reason")
    @classmethod
    def reason_required(cls, v: str) -> str:
        # 判定理由必填：报告里每条结论都要有人负责，理由为空等于没有依据
        if not v or not v.strip():
            raise ValueError("判定理由必填")
        return v.strip()


class RefillPatch(BaseModel):
    title: str = ""
    authors: str = ""
    year: str = ""
    venue: str = ""
    arxivId: str = ""
    doi: str = ""

    @field_validator("title", "authors")
    @classmethod
    def required_fields(cls, v: str) -> str:
        return (v or "").strip()


class RefillIn(BaseModel):
    patch: RefillPatch


class IssueIn(BaseModel):
    action: Literal["pass", "return"]
    opinion: str = ""
    by: str = ""


class RulePatch(BaseModel):
    version: str | None = None
    autoPassSupportConfidence: float | None = None
    autoPassTraceConfidence: float | None = None
    minSourcesForNotFound: int | None = None
