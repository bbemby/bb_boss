#! /usr/bin/python3
# -*- coding: utf-8 -*-
"""
login.py - Emby用户登录接口
Author: susu
Date: 2025/01/06
"""

import json
from typing import Optional
from fastapi import APIRouter, Request 
from pydantic import BaseModel

from bot.func_helper.emby import emby
from bot.sql_helper.sql_emby import Emby, sql_get_emby
from bot import LOGGER

router = APIRouter()

# 简单登录限流: 同 IP+用户名 5 分钟内失败 >=10 次拒绝
import time as _time
_login_failures = {}
_LOGIN_WINDOW = 300          # 限流窗口（秒）
_LOGIN_MAX_KEYS = 10000      # 字典条目上限，防 key 只增不减吃内存

def _prune_login_failures(now: float):
    # 清掉窗口外已无记录的 key；仍超上限时按最近失败时间删最旧的
    stale = [k for k, ts in _login_failures.items()
             if not ts or now - max(ts) >= _LOGIN_WINDOW]
    for k in stale:
        del _login_failures[k]
    if len(_login_failures) > _LOGIN_MAX_KEYS:
        oldest = sorted(_login_failures, key=lambda k: max(_login_failures[k]))
        for k in oldest[:len(_login_failures) - _LOGIN_MAX_KEYS]:
            del _login_failures[k]

def _login_rate_limited(key: str) -> bool:
    now = _time.time()
    hits = [t for t in _login_failures.get(key, []) if now - t < _LOGIN_WINDOW]
    if hits:
        _login_failures[key] = hits
    else:
        _login_failures.pop(key, None)
    return len(hits) >= 10

def _record_login_failure(key: str):
    now = _time.time()
    _login_failures.setdefault(key, []).append(now)
    if len(_login_failures) > _LOGIN_MAX_KEYS:
        _prune_login_failures(now)



class LoginRequest(BaseModel):
    """登录请求模型"""
    username: str
    password: str


class LoginResponse(BaseModel):
    """登录响应模型"""
    code: int
    message: str
    data: Optional[dict] = None


@router.post("/login", response_model=LoginResponse)
async def login(request: Request):
    """
    Emby用户登录接口
    
    Request Body:
    {
        "username": "user_name",
        "password": "user_password"
    }
    
    Success Response (200):
    {
        "code": 200,
        "message": "登录成功",
        "data": {
            "token": "xxxxxxxxxxxxx",
            "embyid": "user_id",
            "username": "user_name"
        }
    }
    
    Error Response:
    {
        "code": 401,
        "message": "用户名或密码错误"
    }
    """
    try:
        # 获取请求数据
        content_type = request.headers.get("content-type", "").lower()
        
        if "application/json" in content_type:
            data = await request.json()
            if isinstance(data, str):
                data = json.loads(data)
        else:
            form_data = await request.form()
            data = json.loads(form_data.get("data", "{}")) if "data" in form_data else dict(form_data)
        
        # 验证必要参数
        username = data.get("username")
        password = data.get("password")
        
        if not username:
            LOGGER.warning(f"Login attempt missing credentials")
            return LoginResponse(
                code=400,
                message="缺少用户名"
            )
        _rl_key = f"{request.client.host if request.client else '?'}:{username}"
        if _login_rate_limited(_rl_key):
            return LoginResponse(code=429, message="尝试次数过多，请稍后再试")
        embyindb = sql_get_emby(username)
        if not embyindb:
            LOGGER.warning(f"Login attempt for non-existent user: {username}")
            return LoginResponse(
                code=404,
                message="用户不存在"
            )
        
        # 调用Emby API进行身份验证
        success, embyid = await emby.authority_account(
            tg_id=0,
            username=username,
            password=password
        )
        
        if not success:
            _record_login_failure(_rl_key)
            LOGGER.warning(f"Login failed for user: {username}")
            return LoginResponse(
                code=401,
                message="用户名或密码错误"
            )
        
        LOGGER.info(f"User logged in successfully: {username}")
        
        return LoginResponse(
            code=200,
            message="登录成功",
            data={
                "embyid": str(embyid),
                "username": username
            }
        )
        
    except json.JSONDecodeError:
        LOGGER.error(f"Invalid JSON format in login request")
        return LoginResponse(
            code=400,
            message="无效的JSON格式"
        )
    except Exception as e:
        LOGGER.error(f"Login error: {str(e)}")
        return LoginResponse(
            code=500,
            message="服务器错误"
        )