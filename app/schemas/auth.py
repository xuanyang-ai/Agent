"""登录 / 注册接口的请求与响应模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.admin import UserItem


class RegisterPayload(BaseModel):
    username: str = Field(min_length=3, max_length=20)
    password: str = Field(min_length=6, max_length=8)
    real_name: str = Field(default="", max_length=40)
    phone: str = Field(default="", max_length=20)
    email: str = Field(default="", max_length=80)


class LoginPayload(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=128)


class AuthResult(BaseModel):
    success: bool = True
    message: str = ""
    token: str = ""
    user: UserItem
