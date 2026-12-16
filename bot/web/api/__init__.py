#! /usr/bin/python3
# -*- coding: utf-8 -*-
"""
__init__.py - 
Author:susu
Date:2024/8/27
"""
from fastapi import APIRouter, Request, HTTPException, Depends
from .ban_playlist import route as ban_playlist_route
from .webhook.favorites import router as favorites_router
from .webhook.media import router as media_router
from .webhook.client_filter import router as client_filter_router
from .webhook.line_report import router as line_report_router
from .user_info import route as user_info_route
from .login import router as login_router
import hmac

from bot import bot_token, LOGGER, api as config_api

emby_api_route = APIRouter(prefix="/emby", tags=["对接Emby的接口"])
user_api_route = APIRouter(prefix="/user", tags=["对接用户信息的接口"])
auth_api_route = APIRouter(prefix="/auth", tags=["用户认证接口"])

async def verify_token(request: Request):
    """验证API请求token: 优先独立 api.secret, 兼容旧 bot_token(存量调用方迁移期)。
    token 可经 Authorization: Bearer / X-Api-Key 头或 ?token= 传入; 日志不打印 token。"""
    token = None
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    if not token:
        token = request.headers.get("x-api-key")
    if not token:
        token = request.query_params.get("token")
    if not token:
        raise HTTPException(status_code=401, detail="No token provided")
    candidates = []
    secret = getattr(config_api, "secret", None)
    if secret:
        candidates.append(secret)
    if bot_token:
        candidates.append(bot_token)
    if not any(hmac.compare_digest(str(token), str(c)) for c in candidates):
        LOGGER.warning("Invalid token attempt from %s", request.client.host if request.client else "?")
        raise HTTPException(status_code=403, detail="Invalid token")
    return True

emby_api_route.include_router(
    ban_playlist_route,
    dependencies=[Depends(verify_token)]
)
emby_api_route.include_router(
    favorites_router,
    dependencies=[Depends(verify_token)]
)
emby_api_route.include_router(
    media_router,
    dependencies=[Depends(verify_token)]
)
emby_api_route.include_router(
    client_filter_router,
    dependencies=[Depends(verify_token)]
)
emby_api_route.include_router(
    line_report_router,
    dependencies=[Depends(verify_token)]
)
user_api_route.include_router(
    user_info_route,
    dependencies=[Depends(verify_token)]
)
auth_api_route.include_router(
    login_router,
    dependencies=[Depends(verify_token)]
)

