"""用户登录 / 注册 / 会话恢复接口，统一挂在 /api/v1/auth 下。"""
from __future__ import annotations

from fastapi import APIRouter, Header

from app.exceptions import BadRequestError, NotFoundError
from app.schemas.admin import ActionResponse, UserItem
from app.schemas.auth import AuthResult, LoginPayload, RegisterPayload
from app.services.auth_service import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthResult, status_code=201, summary="注册普通用户")
async def register(payload: RegisterPayload) -> AuthResult:
    try:
        user = auth_service.register(payload.model_dump())
        _, token = auth_service.login(payload.username, payload.password)
    except ValueError as exc:
        raise BadRequestError(str(exc)) from exc
    return AuthResult(message="注册成功，已自动登录", token=token, user=UserItem.model_validate(user))


@router.post("/login", response_model=AuthResult, summary="账号密码登录")
async def login(payload: LoginPayload) -> AuthResult:
    try:
        user, token = auth_service.login(payload.username, payload.password)
    except ValueError as exc:
        raise BadRequestError(str(exc)) from exc
    return AuthResult(message="登录成功", token=token, user=UserItem.model_validate(user))


@router.get("/me", response_model=UserItem, summary="用登录凭证恢复当前用户")
async def current_user(x_auth_token: str = Header(default="")) -> UserItem:
    user = auth_service.resolve(x_auth_token)
    if user is None:
        raise NotFoundError("登录状态已失效，请重新登录")
    return UserItem.model_validate(user)


@router.post("/logout", response_model=ActionResponse, summary="退出登录")
async def logout(x_auth_token: str = Header(default="")) -> ActionResponse:
    auth_service.logout(x_auth_token)
    return ActionResponse(message="已退出登录")
