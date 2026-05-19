"""
认证相关API模块
包含登录、登出、验证码等功能
"""

from fastapi import APIRouter, Depends, HTTPException, status, Response
from sqlalchemy.orm import Session
from pydantic import BaseModel

from database import get_db_session, User
from auth import login_user
from captcha_utils import captcha_generator

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api", tags=["认证"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

class LoginRequest(BaseModel):
    username: str
    password: str
    captcha_id: str
    captcha_code: str

@router.get("/captcha")
async def get_captcha():
    """获取验证码"""
    try:
        captcha_id, image_data = captcha_generator.generate_captcha()
        return {
            "code": 200,
            "data": {
                "captcha_id": captcha_id,
                "image": image_data
            }
        }
    except Exception as e:
        logger.error(f"生成验证码失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="验证码生成失败"
        )

@router.post("/login")
async def login(request: LoginRequest, response: Response, db: Session = Depends(get_db_with_pool)):
    """用户登录"""
    # 验证验证码
    if not captcha_generator.verify_captcha(request.captcha_id, request.captcha_code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="验证码错误或已过期"
        )

    access_token, user = login_user(db, request.username, request.password)
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误"
        )

    # Set cookie
    response.set_cookie(
        key="access_token",
        value=access_token,
        max_age=24*60*60,  # 24 hours
        httponly=True,
        secure=False,  # Set to True in production with HTTPS
        samesite="lax"
    )

    return {
        "code": 200,
        "msg": "登录成功",
        "user_type": user.user_type,
        "nickname": user.nickname
    }

@router.post("/logout")
async def logout(response: Response):
    """用户登出"""
    response.delete_cookie(key="access_token")
    return {"code": 200, "msg": "登出成功"}