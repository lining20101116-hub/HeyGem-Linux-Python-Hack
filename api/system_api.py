"""
系统设置API模块
包含系统设置的增删改查功能
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional

from database import (
    get_db_session, User, SystemSetting,
    get_system_setting, get_all_system_settings, create_or_update_system_setting, delete_system_setting
)
from auth import require_admin

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api", tags=["系统设置"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

def get_app_name(db: Session) -> str:
    """获取应用名称"""
    try:
        app_name_setting = get_system_setting(db, "app_name")
        if app_name_setting:
            return app_name_setting.setting_value
        else:
            return "HeyGem管理系统"  # 默认应用名称
    except Exception as e:
        logger.error(f"获取应用名称失败: {str(e)}")
        return "HeyGem管理系统"  # 默认应用名称

class SystemSettingRequest(BaseModel):
    setting_key: str = Field(..., description="设置键名")
    setting_value: str = Field(..., description="设置值")
    setting_type: str = Field(default="text", description="设置类型")
    description: Optional[str] = Field(None, description="设置描述")

@router.get("/system_settings")
async def get_system_settings(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """获取所有系统设置（管理员）"""
    settings = get_all_system_settings(db)
    return {
        "code": 200,
        "data": [
            {
                "id": setting.id,
                "setting_key": setting.setting_key,
                "setting_value": setting.setting_value,
                "setting_type": setting.setting_type,
                "description": setting.description,
                "created_time": setting.created_time.isoformat(),
                "updated_time": setting.updated_time.isoformat()
            }
            for setting in settings
        ]
    }

@router.get("/system_settings/{setting_key}")
async def get_system_setting_by_key(
    setting_key: str,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """根据键名获取系统设置（管理员）"""
    setting = get_system_setting(db, setting_key)
    if not setting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="设置项不存在"
        )

    return {
        "code": 200,
        "data": {
            "id": setting.id,
            "setting_key": setting.setting_key,
            "setting_value": setting.setting_value,
            "setting_type": setting.setting_type,
            "description": setting.description,
            "created_time": setting.created_time.isoformat(),
            "updated_time": setting.updated_time.isoformat()
        }
    }

@router.post("/system_settings")
async def create_or_update_system_setting_api(
    request: SystemSettingRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """创建或更新系统设置（管理员）"""
    try:
        setting = create_or_update_system_setting(
            db,
            request.setting_key,
            request.setting_value,
            request.setting_type,
            request.description
        )

        return {
            "code": 200,
            "msg": "系统设置保存成功",
            "data": {
                "id": setting.id,
                "setting_key": setting.setting_key,
                "setting_value": setting.setting_value,
                "setting_type": setting.setting_type,
                "description": setting.description
            }
        }
    except Exception as e:
        logger.error(f"保存系统设置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存失败: {str(e)}"
        )

@router.delete("/system_settings/{setting_key}")
async def delete_system_setting_api(
    setting_key: str,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """删除系统设置（管理员）"""
    try:
        success = delete_system_setting(db, setting_key)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="设置项不存在"
            )

        return {
            "code": 200,
            "msg": "系统设置删除成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除系统设置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除失败: {str(e)}"
        )