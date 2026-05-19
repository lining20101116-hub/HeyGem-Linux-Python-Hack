"""
开拍相关API接口
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
from database import (
    get_db_session,
    get_active_kaipai_config,
    get_all_kaipai_configs,
    create_kaipai_config,
    update_kaipai_config,
    delete_kaipai_config,
    get_kaipai_recipes,
    get_kaipai_recipe_count,
    User
)
from auth import require_login, require_admin

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api")


def get_db_with_pool():
    """获取数据库会话（带连接池）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()


# Request/Response Models
class KaipaiConfigCreateRequest(BaseModel):
    access_token: str
    mt_web_access_token: str
    description: Optional[str] = None


class KaipaiConfigUpdateRequest(BaseModel):
    access_token: Optional[str] = None
    mt_web_access_token: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[str] = None


class KaipaiConfigResponse(BaseModel):
    id: int
    access_token: str
    mt_web_access_token: str
    is_active: str
    description: Optional[str]
    created_time: str
    updated_time: str


# Kaipai Config API Endpoints
@router.get("/kaipai/configs")
async def get_kaipai_configs_api(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """获取所有开拍配置（管理员）"""
    try:
        configs = get_all_kaipai_configs(db)
        return {
            "code": 200,
            "msg": "success",
            "data": [{
                "id": config.id,
                "access_token": config.access_token,
                "mt_web_access_token": config.mt_web_access_token,
                "is_active": config.is_active,
                "description": config.description,
                "created_time": config.created_time.isoformat(),
                "updated_time": config.updated_time.isoformat()
            } for config in configs]
        }
    except Exception as e:
        logger.error(f"获取开拍配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/kaipai/configs/active")
async def get_active_kaipai_config_api(
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取当前激活的开拍配置"""
    try:
        config = get_active_kaipai_config(db)
        if not config:
            return {
                "code": 404,
                "msg": "未找到激活的开拍配置",
                "data": None
            }
        
        return {
            "code": 200,
            "msg": "success",
            "data": {
                "id": config.id,
                "access_token": config.access_token[:20] + "...",  # 只返回前20个字符用于显示
                "mt_web_access_token": config.mt_web_access_token[:20] + "...",
                "is_active": config.is_active,
                "description": config.description,
                "created_time": config.created_time.isoformat(),
                "updated_time": config.updated_time.isoformat()
            }
        }
    except Exception as e:
        logger.error(f"获取激活的开拍配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/kaipai/configs")
async def create_kaipai_config_api(
    request: KaipaiConfigCreateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """创建开拍配置（管理员）"""
    try:
        config = create_kaipai_config(
            db,
            access_token=request.access_token,
            mt_web_access_token=request.mt_web_access_token,
            description=request.description
        )
        
        logger.info(f"管理员 {current_user.username} 创建了开拍配置")
        
        return {
            "code": 200,
            "msg": "开拍配置创建成功",
            "data": {
                "id": config.id,
                "created_time": config.created_time.isoformat()
            }
        }
    except Exception as e:
        logger.error(f"创建开拍配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/kaipai/configs/{config_id}")
async def update_kaipai_config_api(
    config_id: int,
    request: KaipaiConfigUpdateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """更新开拍配置（管理员）"""
    try:
        config = update_kaipai_config(
            db,
            config_id=config_id,
            access_token=request.access_token,
            mt_web_access_token=request.mt_web_access_token,
            description=request.description,
            is_active=request.is_active
        )
        
        if not config:
            raise HTTPException(status_code=404, detail="配置不存在")
        
        logger.info(f"管理员 {current_user.username} 更新了开拍配置 {config_id}")
        
        return {
            "code": 200,
            "msg": "开拍配置更新成功",
            "data": {
                "id": config.id,
                "updated_time": config.updated_time.isoformat()
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新开拍配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/kaipai/configs/{config_id}")
async def delete_kaipai_config_api(
    config_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """删除开拍配置（管理员）"""
    try:
        success = delete_kaipai_config(db, config_id)
        
        if not success:
            raise HTTPException(status_code=404, detail="配置不存在")
        
        logger.info(f"管理员 {current_user.username} 删除了开拍配置 {config_id}")
        
        return {
            "code": 200,
            "msg": "开拍配置删除成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除开拍配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Kaipai Recipe API Endpoints
@router.get("/kaipai/recipes")
async def get_kaipai_recipes_api(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取开拍模板列表"""
    try:
        import json
        recipes = get_kaipai_recipes(db, skip=skip, limit=limit)
        total = get_kaipai_recipe_count(db)
        
        return {
            "code": 200,
            "msg": "success",
            "data": [{
                "id": recipe.id,
                "recipe_id": recipe.recipe_id,
                "recipe_name": recipe.recipe_name,
                "thumbnail": recipe.thumbnail,
                "change_vertical_thumbnail": recipe.change_vertical_thumbnail,
                "dynamic_thumbnail": recipe.dynamic_thumbnail,
                "recipe_type": recipe.recipe_type,
                "pay_type": recipe.pay_type,
                "is_fill_light": recipe.is_fill_light,
                "is_cutout": recipe.is_cutout,
                "theme_color_list": json.loads(recipe.theme_color_list) if recipe.theme_color_list else None,
                "created_time": recipe.created_time.isoformat(),
                "updated_time": recipe.updated_time.isoformat()
            } for recipe in recipes],
            "pagination": {
                "total": total,
                "skip": skip,
                "limit": limit,
                "has_more": skip + limit < total
            }
        }
    except Exception as e:
        logger.error(f"获取开拍模板列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/kaipai/recipes/sync")
async def sync_kaipai_recipes_api(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """手动同步开拍模板（管理员）"""
    try:
        from kaipai_sync_service import sync_kaipai_recipes
        
        success, message = sync_kaipai_recipes(db)
        
        if success:
            logger.info(f"管理员 {current_user.username} 手动触发开拍模板同步")
            return {
                "code": 200,
                "msg": message
            }
        else:
            logger.error(f"同步开拍模板失败: {message}")
            return {
                "code": 500,
                "msg": message
            }
    except Exception as e:
        logger.error(f"同步开拍模板异常: {e}")
        raise HTTPException(status_code=500, detail=str(e))

