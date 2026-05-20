#!/usr/bin/env python3
"""
测试页面重定向功能
"""

import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, Request, Depends
from fastapi.responses import RedirectResponse
from auth import require_login_page, require_admin_page, PageRedirectException

# 创建测试应用
app = FastAPI()

# 添加异常处理器
@app.exception_handler(PageRedirectException)
async def page_redirect_exception_handler(request: Request, exc: PageRedirectException):
    """处理页面重定向异常"""
    return RedirectResponse(url=exc.url, status_code=302)

# 测试路由
@app.get("/user/test")
async def user_test_page(request: Request, current_user = Depends(require_login_page)):
    return {"message": "用户页面", "user": current_user.username}

@app.get("/admin/test")
async def admin_test_page(request: Request, current_user = Depends(require_admin_page)):
    return {"message": "管理员页面", "user": current_user.username}

if __name__ == "__main__":
    import uvicorn
    print("=" * 60)
    print("测试服务器启动中...")
    print("访问 http://localhost:8881/user/test 应该重定向到 /login")
    print("访问 http://localhost:8881/admin/test 应该重定向到 /admin/login")
    print("=" * 60)
    uvicorn.run(app, host="0.0.0.0", port=8881)

