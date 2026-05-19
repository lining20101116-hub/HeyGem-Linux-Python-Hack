"""
模型管理API模块
包含音频模型的增删改查功能
"""

import os
import shutil
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel

from database import (
    get_db_session, User, Model,
    get_models_by_user, get_all_models, get_models_count_by_user, get_all_models_count,
    create_model, get_completed_models_by_user, get_all_completed_models
)
from auth import require_login, check_model_permission
from config_manager import get_download_url_prefix

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api", tags=["模型管理"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()


class ModelCreateRequest(BaseModel):
    model_name: str

@router.get("/models")
async def get_models(
    skip: int = 0,
    limit: int = 50,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取模型列表"""
    if current_user.is_admin():
        models = get_all_models(db, skip, limit)
        total = get_all_models_count(db)
    else:
        models = get_models_by_user(db, current_user.id, skip, limit)
        total = get_models_count_by_user(db, current_user.id)

    return {
        "code": 200,
        "data": [
            {
                "id": model.id,
                "model_name": model.model_name,
                "model_uuid": model.model_uuid,
                "train_status": model.train_status,
                "download_url": f"{get_download_url_prefix()}/models/{model.model_uuid}" if model.train_status == 'completed' else None,
                "error_reason": model.error_reason,
                "created_time": model.created_time.isoformat(),
                "updated_time": model.updated_time.isoformat(),
                "owner": model.owner.nickname if current_user.is_admin() else None
            }
            for model in models
        ],
        "pagination": {
            "total": total,
            "skip": skip,
            "limit": limit,
            "has_more": skip + limit < total
        }
    }

@router.get("/models/completed")
async def get_completed_models(
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取已完成的模型列表（用于任务创建）"""
    try:
        if current_user.is_admin():
            # 管理员查看所有已完成的模型，使用优化的数据库函数
            models = get_all_completed_models(db, limit=100)

            models_data = [
                {
                    "model_uuid": model.model_uuid,
                    "model_name": model.model_name,
                    "owner": model.owner.nickname if model.owner else None
                }
                for model in models
            ]
        else:
            # 普通用户只查看自己的已完成模型，使用优化的数据库函数
            models = get_completed_models_by_user(
                db, current_user.id, limit=50)

            models_data = [
                {
                    "model_uuid": model.model_uuid,
                    "model_name": model.model_name,
                    "owner": None
                }
                for model in models
            ]

        return {
            "code": 200,
            "data": models_data
        }

    except Exception as e:
        logger.error(f"Error getting completed models: {str(e)}")
        return {
            "code": 500,
            "data": [],
            "msg": "获取模型列表失败"
        }

@router.post("/models")
async def create_model_api(
    request: ModelCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """创建模型"""
    # 检查模型名称唯一性
    existing_models = get_models_by_user(db, current_user.id)
    existing_model_names = {model.model_name for model in existing_models}
    if request.model_name in existing_model_names:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="模型名称已存在，请使用不同的名称"
        )
    
    model = create_model(db, current_user.id, request.model_name)

    return {
        "code": 200,
        "msg": "模型创建成功",
        "data": {
            "id": model.id,
            "model_name": model.model_name,
            "model_uuid": model.model_uuid,
            "train_status": model.train_status
        }
    }

@router.put("/models/{model_id}")
async def update_model(
    model_id: int,
    request: ModelCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """更新模型"""
    model = db.query(Model).filter(Model.id == model_id).first()
    if not model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="模型不存在"
        )

    if not check_model_permission(current_user, model.user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限操作此模型"
        )

    model.model_name = request.model_name
    model.updated_time = datetime.now()
    db.commit()

    return {"code": 200, "msg": "模型更新成功"}

@router.delete("/models/{model_id}")
async def delete_model(
    model_id: int,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """删除模型"""
    model = db.query(Model).filter(Model.id == model_id).first()
    if not model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="模型不存在"
        )

    if not check_model_permission(current_user, model.user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限操作此模型"
        )

    # Delete model files
    model_dir = os.path.join("audio", model.model_uuid)
    if os.path.exists(model_dir):
        shutil.rmtree(model_dir)

    db.delete(model)
    db.commit()

    return {"code": 200, "msg": "模型删除成功"}

@router.get("/models/count")
async def get_models_count(
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取模型数量（轻量级API）"""
    try:
        if current_user.is_admin():
            total = get_all_models_count(db)
        else:
            total = get_models_count_by_user(db, current_user.id)

        return {
            "code": 200,
            "data": {
                "total": total
            }
        }
    except Exception as e:
        logger.error(f"Error getting models count: {str(e)}")
        return {
            "code": 500,
            "msg": "获取模型数量失败"
        }