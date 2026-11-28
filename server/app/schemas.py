"""请求体模型。校验放在这里，接口里就少写一堆 if。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, field_validator

StateCode = Literal["verified", "unsupported", "misattributed", "not_found", "unverifiable"]


class LoginIn(BaseModel):
    role: str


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
