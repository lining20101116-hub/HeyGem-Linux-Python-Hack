"""
用户管理API模块
包含用户的增删改查功能
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from datetime import datetime

from database import get_db_session, User, get_user_by_username, create_user, update_user
from auth import require_admin

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api", tags=["用户管理"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

class UserCreateRequest(BaseModel):
    username: str
    nickname: str
    password: str
    user_type: str = "user"
    expire_days: int = 30

class UserUpdateRequest(BaseModel):
    nickname: Optional[str] = None
    password: Optional[str] = None
    expire_time: Optional[str] = None  # ISO format datetime string

@router.get("/users")
async def get_users(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """获取用户列表（管理员）"""
    users = db.query(User).offset(skip).limit(limit).all()
    return {
        "code": 200,
        "data": [
            {
                "id": user.id,
                "username": user.username,
                "nickname": user.nickname,
                "user_type": user.user_type,
                "expire_time": user.expire_time.isoformat() if user.expire_time else None,
                "created_time": user.created_time.isoformat(),
                "is_expired": user.is_expired()
            }
            for user in users
        ]
    }

@router.post("/users")
async def create_user_api(
    request: UserCreateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """创建用户（管理员）"""
    # Check if username already exists
    existing_user = get_user_by_username(db, request.username)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="用户名已存在"
        )

    user = create_user(
        db, request.username, request.nickname, request.password,
        request.user_type, request.expire_days
    )

    return {
        "code": 200,
        "msg": "用户创建成功",
        "data": {
            "id": user.id,
            "username": user.username,
            "nickname": user.nickname,
            "user_type": user.user_type
        }
    }

@router.put("/users/{user_id}")
async def update_user_api(
    user_id: int,
    request: UserUpdateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """更新用户信息（管理员）"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在"
        )

    # Parse expire_time if provided
    expire_time = None
    if request.expire_time:
        try:
            expire_time = datetime.fromisoformat(
                request.expire_time.replace('Z', '+00:00'))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="过期时间格式错误"
            )

    updated_user = update_user(
        db, user_id, request.nickname, request.password, expire_time
    )

    if not updated_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在"
        )

    return {
        "code": 200,
        "msg": "用户更新成功",
        "data": {
            "id": updated_user.id,
            "username": updated_user.username,
            "nickname": updated_user.nickname,
            "user_type": updated_user.user_type,
            "expire_time": updated_user.expire_time.isoformat() if updated_user.expire_time else None
        }
    }

@router.delete("/users/{user_id}")
async def delete_user(
    user_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """删除用户（管理员）"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在"
        )

    if user.username == "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="不能删除管理员账号"
        )

    db.delete(user)
    db.commit()

    return {"code": 200, "msg": "用户删除成功"}