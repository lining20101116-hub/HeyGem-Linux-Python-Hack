"""
网感模板API模块
包含网感模板的增删改查功能
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional, List

from database import (
    get_db_session, User,
    get_wanggan_templates_by_user, get_all_wanggan_templates, get_wanggan_templates_count_by_user, get_all_wanggan_templates_count,
    create_wanggan_template, get_wanggan_template_by_id, update_wanggan_template, delete_wanggan_template, get_active_wanggan_templates
)
from auth import require_login, require_admin

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api", tags=["网感模板"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

class WangganTemplateCreateRequest(BaseModel):
    template_name: str = Field(..., description="模板名称")
    template_content: str = Field(..., description="模板内容")
    is_active: bool = Field(default=True, description="是否启用")
    description: Optional[str] = Field(None, description="模板描述")

class WangganTemplateUpdateRequest(BaseModel):
    template_name: Optional[str] = Field(None, description="模板名称")
    template_content: Optional[str] = Field(None, description="模板内容")
    is_active: Optional[bool] = Field(None, description="是否启用")
    description: Optional[str] = Field(None, description="模板描述")

class WangganSyncRequest(BaseModel):
    material_uuids: List[str] = Field(..., description="素材UUID列表")
    template_id: int = Field(..., description="网感模板ID")

@router.get("/wanggan_templates")
async def get_wanggan_templates_api(
    skip: int = 0,
    limit: int = 50,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取网感模板列表"""
    if current_user.is_admin():
        templates = get_all_wanggan_templates(db, skip, limit)
        total = get_all_wanggan_templates_count(db)
    else:
        templates = get_wanggan_templates_by_user(db, current_user.id, skip, limit)
        total = get_wanggan_templates_count_by_user(db, current_user.id)

    return {
        "code": 200,
        "data": [
            {
                "id": template.id,
                "template_name": template.template_name,
                "template_content": template.template_content,
                "is_active": template.is_active,
                "description": template.description,
                "created_time": template.created_time.isoformat(),
                "updated_time": template.updated_time.isoformat(),
                "owner": template.owner.nickname if current_user.is_admin() else None
            }
            for template in templates
        ],
        "pagination": {
            "total": total,
            "skip": skip,
            "limit": limit,
            "has_more": skip + limit < total
        }
    }

@router.get("/wanggan_templates/{template_id}")
async def get_wanggan_template_api(
    template_id: int,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取单个网感模板"""
    template = get_wanggan_template_by_id(db, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="网感模板不存在")

    # 检查权限
    if not current_user.is_admin() and template.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无���限访问此网感模板")

    return {
        "code": 200,
        "data": {
            "id": template.id,
            "template_name": template.template_name,
            "template_content": template.template_content,
            "is_active": template.is_active,
            "description": template.description,
            "created_time": template.created_time.isoformat(),
            "updated_time": template.updated_time.isoformat(),
            "owner": template.owner.nickname if current_user.is_admin() else None
        }
    }

@router.post("/wanggan_templates")
async def create_wanggan_template_api(
    request: WangganTemplateCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """创建网感模板"""
    try:
        template = create_wanggan_template(
            db, current_user.id, request.template_name, request.template_content,
            request.is_active, request.description
        )
        return {
            "code": 200,
            "msg": "网感模板创建成功",
            "data": {
                "id": template.id,
                "template_name": template.template_name,
                "template_content": template.template_content,
                "is_active": template.is_active,
                "description": template.description
            }
        }
    except Exception as e:
        logger.error(f"创建网感模板失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建失败: {str(e)}"
        )

@router.put("/wanggan_templates/{template_id}")
async def update_wanggan_template_api(
    template_id: int,
    request: WangganTemplateUpdateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """更新网感模板"""
    try:
        template = get_wanggan_template_by_id(db, template_id)
        if not template:
            raise HTTPException(status_code=404, detail="网感模板不存在")

        # 检查权限
        if not current_user.is_admin() and template.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此网感模板")

        updated_template = update_wanggan_template(
            db, template_id, request.template_name, request.template_content,
            request.is_active, request.description
        )
        if not updated_template:
            raise HTTPException(status_code=404, detail="网感模板不存在")

        return {
            "code": 200,
            "msg": "网感模板更新成功",
            "data": {
                "id": updated_template.id,
                "template_name": updated_template.template_name,
                "template_content": updated_template.template_content,
                "is_active": updated_template.is_active,
                "description": updated_template.description
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新网感模板失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新失败: {str(e)}"
        )

@router.delete("/wanggan_templates/{template_id}")
async def delete_wanggan_template_api(
    template_id: int,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """删除网感模板"""
    try:
        template = get_wanggan_template_by_id(db, template_id)
        if not template:
            raise HTTPException(status_code=404, detail="网感模板不存在")

        # 检查权限
        if not current_user.is_admin() and template.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此网感模板")

        success = delete_wanggan_template(db, template_id)
        if not success:
            raise HTTPException(status_code=404, detail="网感模板不存在")

        return {
            "code": 200,
            "msg": "网感模板删除成功"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除网感模板失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除失败: {str(e)}"
        )

@router.get("/wanggan_templates/active/list")
async def get_active_wanggan_templates_api(
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取活跃的网感模板列表"""
    try:
        if current_user.is_admin():
            templates = get_active_wanggan_templates(db)
        else:
            # 普通用户只能看到自己的活跃模板
            all_templates = get_wanggan_templates_by_user(db, current_user.id)
            templates = [t for t in all_templates if t.is_active]

        return {
            "code": 200,
            "data": [
                {
                    "id": template.id,
                    "template_name": template.template_name,
                    "template_content": template.template_content,
                    "description": template.description,
                    "owner": template.owner.nickname if current_user.is_admin() else None
                }
                for template in templates
            ]
        }
    except Exception as e:
        logger.error(f"获取活跃网感模板失败: {str(e)}")
        return {
            "code": 500,
            "msg": f"获取失败: {str(e)}",
            "data": []
        }

@router.post("/wanggan_sync")
async def sync_wanggan_materials_api(
    request: WangganSyncRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """同步网感素材"""
    try:
        # 验证模板是否存在
        template = get_wanggan_template_by_id(db, request.template_id)
        if not template:
            raise HTTPException(status_code=404, detail="网感模板不存在")

        # 检查权限
        if not current_user.is_admin() and template.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限使用此网感模板")

        # 验证素材UUID列表
        if not request.material_uuids:
            raise HTTPException(status_code=400, detail="素材列表不能为空")

        # TODO: 这里应该实现实际的网感同步逻辑
        # 现在只是返回成功响应
        logger.info(f"用户 {current_user.username} 请求同步网感素材，模板ID: {request.template_id}, 素材数量: {len(request.material_uuids)}")

        return {
            "code": 200,
            "msg": f"网感同步任务已提交，共 {len(request.material_uuids)} 个素材",
            "data": {
                "template_id": request.template_id,
                "template_name": template.template_name,
                "material_count": len(request.material_uuids),
                "sync_status": "submitted"
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"网感同步失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"同步失败: {str(e)}"
        )


# ============ 网感效果处理健康监控API ============

class StrategyRequest(BaseModel):
    """路由策略设置请求"""
    strategy: str = Field(..., description="路由策略: kaipai_first, local_first, smart, kaipai_only, local_only")


@router.get("/wanggan/health")
async def get_wanggan_health_status(
    current_user: User = Depends(require_admin)
):
    """
    获取网感处理健康状态（管理员）

    返回开拍API和本地渲染的健康指标
    """
    try:
        from wanggan_processor import get_wanggan_health
        health = get_wanggan_health()
        return {
            "code": 0,
            "message": "success",
            "data": health
        }
    except Exception as e:
        logger.error(f"获取健康状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/wanggan/strategies")
async def get_available_strategies_api(
    current_user: User = Depends(require_admin)
):
    """获取可用的路由策略列表（管理员）"""
    strategies = [
        {
            "id": "kaipai_first",
            "name": "开拍优先",
            "description": "优先使用开拍API，失败时自动降级到本地渲染",
            "recommended": True
        },
        {
            "id": "local_first",
            "name": "本地优先",
            "description": "优先使用本地渲染，适合开拍API不稳定时使用"
        },
        {
            "id": "smart",
            "name": "智能选择",
            "description": "根据健康评分自动选择最佳处理方式"
        },
        {
            "id": "kaipai_only",
            "name": "仅开拍",
            "description": "只使用开拍API，不使用本地渲染降级"
        },
        {
            "id": "local_only",
            "name": "仅本地",
            "description": "只使用本地渲染，不调用开拍API"
        }
    ]

    return {
        "code": 0,
        "message": "success",
        "data": strategies
    }


@router.post("/wanggan/strategy")
async def set_wanggan_strategy_api(
    request: StrategyRequest,
    current_user: User = Depends(require_admin)
):
    """设置路由策略（管理员）"""
    try:
        from wanggan_smart_router import RoutingStrategy
        from wanggan_processor import set_wanggan_strategy

        valid_strategies = [s.value for s in RoutingStrategy]
        if request.strategy not in valid_strategies:
            raise HTTPException(
                status_code=400,
                detail=f"无效的策略: {request.strategy}，可选值: {valid_strategies}"
            )

        set_wanggan_strategy(request.strategy)

        return {
            "code": 0,
            "message": f"策略已设置为: {request.strategy}",
            "data": {"strategy": request.strategy}
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"设置策略失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/wanggan/effects")
async def get_local_effects_api(
    current_user: User = Depends(require_login)
):
    """获取可用的本地效果列表"""
    try:
        from wanggan_processor import get_available_local_effects
        effects = get_available_local_effects()

        # 按类别分组
        by_category = {}
        for effect_id, info in effects.items():
            category = info['category']
            if category not in by_category:
                by_category[category] = []
            by_category[category].append({
                "id": effect_id,
                **info
            })

        return {
            "code": 0,
            "message": "success",
            "data": {
                "effects": effects,
                "by_category": by_category,
                "categories": list(by_category.keys())
            }
        }
    except Exception as e:
        logger.error(f"获取本地效果列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/wanggan/statistics")
async def get_wanggan_statistics_api(
    current_user: User = Depends(require_admin)
):
    """获取处理统计信息（管理员）"""
    try:
        from wanggan_processor import get_wanggan_health
        health = get_wanggan_health()

        # 计算汇总统计
        kaipai = health.get('kaipai', {})
        local = health.get('local', {})

        stats = {
            "total_requests": kaipai.get('total_requests', 0) + local.get('total_requests', 0),
            "kaipai_requests": kaipai.get('total_requests', 0),
            "local_requests": local.get('total_requests', 0),
            "degradation_count": health.get('degradation_count', 0),
            "kaipai_success_rate": kaipai.get('success_rate', 0),
            "local_success_rate": local.get('success_rate', 0),
            "kaipai_health_score": kaipai.get('health_score', 0),
            "local_health_score": local.get('health_score', 0),
            "current_strategy": health.get('current_strategy', 'unknown'),
            "recommended_strategy": health.get('recommended_strategy', 'unknown')
        }

        return {
            "code": 0,
            "message": "success",
            "data": stats
        }
    except Exception as e:
        logger.error(f"获取统计信息失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))