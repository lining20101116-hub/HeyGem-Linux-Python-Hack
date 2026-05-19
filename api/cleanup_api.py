"""
清理管理 API
提供缓存清理和历史数据清理接口
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
from datetime import datetime

from database import get_db_session, User
from auth import require_login, require_admin, get_current_user
from cleanup_service import get_cleanup_service, CleanupStats

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api/cleanup", tags=["清理管理"])


def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()


# ==================== 请求/响应模型 ====================

class CleanupRequest(BaseModel):
    """清理请求"""
    password: str  # 用户密码确认
    confirm: bool = False  # 二次确认


class CleanupResponse(BaseModel):
    """清理响应"""
    code: int
    message: str
    data: Optional[Dict[str, Any]] = None


# ==================== API 端点 ====================

@router.get("/preview")
async def preview_cleanup(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    预览要清理的数据量
    - 管理员可以看到所有数据
    - 普通用户只能看到自己的数据
    """
    try:
        service = get_cleanup_service()
        is_admin = current_user.is_admin()
        user_id = None if is_admin else current_user.id

        preview = service.preview_cleanup(user_id=user_id, is_admin=is_admin)

        # 获取视频文件统计
        video_stats = service.get_user_video_files_stats(current_user.id)

        # 获取运行中任务数量
        running_tasks = service.get_running_tasks_count(user_id=current_user.id if not is_admin else None)

        return {
            "code": 200,
            "message": "预览成功",
            "data": {
                "preview": preview.to_dict(),
                "video_files": video_stats,
                "running_tasks": running_tasks,
                "is_admin": is_admin,
                "user_id": current_user.id,
                "username": current_user.username
            }
        }
    except Exception as e:
        logger.error(f"预览清理数据失败: {e}")
        return {
            "code": 500,
            "message": f"预览失败: {str(e)}",
            "data": None
        }


@router.post("/cache")
async def cleanup_cache(
    request: CleanupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    清理缓存
    - 需要输入密码确认
    - 仅管理员可以清理所有缓存
    """
    # 验证密码
    if not current_user.verify_password(request.password):
        return {
            "code": 401,
            "message": "密码错误",
            "data": None
        }

    # 二次确认
    if not request.confirm:
        return {
            "code": 400,
            "message": "请确认清理操作",
            "data": None
        }

    # 普通用户不能清理全局缓存
    if not current_user.is_admin():
        return {
            "code": 403,
            "message": "缓存清理需要管理员权限",
            "data": None
        }

    try:
        service = get_cleanup_service()
        stats = service.cleanup_all_cache()

        logger.info(f"用户 {current_user.username} 执行了缓存清理操作")

        return {
            "code": 200,
            "message": "缓存清理成功",
            "data": {
                "stats": stats.to_dict(),
                "operator": current_user.username,
                "timestamp": datetime.now().isoformat()
            }
        }
    except Exception as e:
        logger.error(f"缓存清理失败: {e}")
        return {
            "code": 500,
            "message": f"清理失败: {str(e)}",
            "data": None
        }


@router.post("/history")
async def cleanup_history(
    request: CleanupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    清理历史数据
    - 需要输入密码确认
    - 管理员清理所有数据
    - 普通用户只能清理自己的数据
    """
    # 验证密码
    if not current_user.verify_password(request.password):
        return {
            "code": 401,
            "message": "密码错误",
            "data": None
        }

    # 二次确认
    if not request.confirm:
        return {
            "code": 400,
            "message": "请确认清理操作",
            "data": None
        }

    try:
        service = get_cleanup_service()
        is_admin = current_user.is_admin()
        user_id = None if is_admin else current_user.id

        stats = service.cleanup_all_history(user_id=user_id, is_admin=is_admin)

        logger.info(f"用户 {current_user.username} 执行了历史数据清理操作，is_admin={is_admin}")

        return {
            "code": 200,
            "message": "历史数据清理成功",
            "data": {
                "stats": stats.to_dict(),
                "operator": current_user.username,
                "is_admin": is_admin,
                "timestamp": datetime.now().isoformat()
            }
        }
    except Exception as e:
        logger.error(f"历史数据清理失败: {e}")
        return {
            "code": 500,
            "message": f"清理失败: {str(e)}",
            "data": None
        }


@router.post("/all")
async def cleanup_all(
    request: CleanupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    清理所有（缓存 + 历史数据）
    - 需要输入密码确认
    - 管理员清理所有数据
    - 普通用户只能清理自己的历史数据（缓存需要管理员权限）
    """
    # 验证密码
    if not current_user.verify_password(request.password):
        return {
            "code": 401,
            "message": "密码错误",
            "data": None
        }

    # 二次确认
    if not request.confirm:
        return {
            "code": 400,
            "message": "请确认清理操作",
            "data": None
        }

    try:
        service = get_cleanup_service()
        is_admin = current_user.is_admin()
        user_id = None if is_admin else current_user.id

        results = {}

        # 缓存清理（仅管理员）
        if is_admin:
            results["cache"] = service.cleanup_all_cache().to_dict()
        else:
            results["cache"] = {"message": "缓存清理需要管理员权限", "skipped": True}

        # 历史数据清理
        results["history"] = service.cleanup_all_history(user_id=user_id, is_admin=is_admin).to_dict()

        logger.info(f"用户 {current_user.username} 执行了全面清理操作，is_admin={is_admin}")

        return {
            "code": 200,
            "message": "清理完成",
            "data": {
                "results": results,
                "operator": current_user.username,
                "is_admin": is_admin,
                "timestamp": datetime.now().isoformat()
            }
        }
    except Exception as e:
        logger.error(f"全面清理失败: {e}")
        return {
            "code": 500,
            "message": f"清理失败: {str(e)}",
            "data": None
        }


# ==================== 选择性清理接口 ====================

@router.post("/videos")
async def cleanup_videos_only(
    request: CleanupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    仅清理视频文件（不删除数据库记录）
    - 需要输入密码确认
    - 管理员清理所有用户的视频文件
    - 普通用户只能清理自己的视频文件
    - 运行中的任务会被自动保护
    """
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        is_admin = current_user.is_admin()
        user_id = None if is_admin else current_user.id

        stats = CleanupStats()
        service.cleanup_result_directory(stats, user_id=user_id, is_admin=is_admin, protect_running=True)

        logger.info(f"用户 {current_user.username} 执行了视频文件清理操作")

        return {
            "code": 200,
            "message": "视频文件清理成功",
            "data": {
                "stats": stats.to_dict(),
                "operator": current_user.username,
                "timestamp": datetime.now().isoformat()
            }
        }
    except Exception as e:
        logger.error(f"视频文件清理失败: {e}")
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


@router.post("/database")
async def cleanup_database_only(
    request: CleanupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    仅清理数据库记录（不删除视频文件）
    - 需要输入密码确认
    - 管理员清理所有用户的数据库记录
    - 普通用户只能清理自己的数据库记录
    - 运行中的任务会被自动保护
    """
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        is_admin = current_user.is_admin()
        user_id = None if is_admin else current_user.id

        stats = CleanupStats()
        service.cleanup_database_records(stats, user_id=user_id, is_admin=is_admin, protect_running=True)

        logger.info(f"用户 {current_user.username} 执行了数据库记录清理操作")

        return {
            "code": 200,
            "message": "数据库记录清理成功",
            "data": {
                "stats": stats.to_dict(),
                "operator": current_user.username,
                "timestamp": datetime.now().isoformat()
            }
        }
    except Exception as e:
        logger.error(f"数据库记录清理失败: {e}")
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


@router.get("/running-tasks")
async def get_running_tasks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    获取运行中的任务数量
    - 管理员可以看到所有运行中的任务
    - 普通用户只能看到自己运行中的任务
    """
    try:
        service = get_cleanup_service()
        is_admin = current_user.is_admin()
        user_id = None if is_admin else current_user.id

        running_tasks = service.get_running_tasks_count(user_id=user_id)

        return {
            "code": 200,
            "message": "获取成功",
            "data": {
                "running_tasks": running_tasks,
                "is_admin": is_admin
            }
        }
    except Exception as e:
        logger.error(f"获取运行中任务失败: {e}")
        return {"code": 500, "message": f"获取失败: {str(e)}", "data": None}


@router.post("/grouped-tasks")
async def cleanup_grouped_tasks_only(
    request: CleanupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    仅清理分组任务（数据库记录和视频文件）
    - 需要输入密码确认
    - 管理员清理所有用户的分组任务
    - 普通用户只能清理自己的分组任务
    - 运行中的任务会被自动保护
    """
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        is_admin = current_user.is_admin()
        user_id = None if is_admin else current_user.id

        stats = CleanupStats()
        cleaned_count = service.cleanup_grouped_tasks_only(stats, user_id=user_id, is_admin=is_admin, protect_running=True)

        logger.info(f"用户 {current_user.username} 执行了分组任务清理操作，清理 {cleaned_count} 条记录")

        return {
            "code": 200,
            "message": f"分组任务清理成功，共清理 {cleaned_count} 条记录",
            "data": {
                "stats": stats.to_dict(),
                "cleaned_count": cleaned_count,
                "operator": current_user.username,
                "timestamp": datetime.now().isoformat()
            }
        }
    except Exception as e:
        logger.error(f"分组任务清理失败: {e}")
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


@router.post("/grouped-mix")
async def cleanup_grouped_mix_only(
    request: CleanupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    仅清理分组混剪（数据库记录和视频文件）
    - 需要输入密码确认
    - 管理员清理所有用户的分组混剪
    - 普通用户只能清理自己的分组混剪
    - 运行中的任务会被自动保护
    """
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        is_admin = current_user.is_admin()
        user_id = None if is_admin else current_user.id

        stats = CleanupStats()
        cleaned_count = service.cleanup_grouped_mix_only(stats, user_id=user_id, is_admin=is_admin, protect_running=True)

        logger.info(f"用户 {current_user.username} 执行了分组混剪清理操作，清理 {cleaned_count} 条记录")

        return {
            "code": 200,
            "message": f"分组混剪清理成功，共清理 {cleaned_count} 条记录",
            "data": {
                "stats": stats.to_dict(),
                "cleaned_count": cleaned_count,
                "operator": current_user.username,
                "timestamp": datetime.now().isoformat()
            }
        }
    except Exception as e:
        logger.error(f"分组混剪清理失败: {e}")
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


@router.post("/batch-processes")
async def cleanup_batch_processes_only(
    request: CleanupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    仅清理批处理任务（数据库记录和关联文件）
    - 需要输入密码确认
    - 管理员清理所有用户的批处理任务
    - 普通用户只能清理自己的批处理任务
    - 运行中的任务会被自动保护
    """
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        is_admin = current_user.is_admin()
        user_id = None if is_admin else current_user.id

        stats = CleanupStats()
        cleaned_count = service.cleanup_batch_processes_only(stats, user_id=user_id, is_admin=is_admin, protect_running=True)

        logger.info(f"用户 {current_user.username} 执行了批处理任务清理操作，清理 {cleaned_count} 条记录")

        return {
            "code": 200,
            "message": f"批处理任务清理成功，共清理 {cleaned_count} 条记录",
            "data": {
                "stats": stats.to_dict(),
                "cleaned_count": cleaned_count,
                "operator": current_user.username,
                "timestamp": datetime.now().isoformat()
            }
        }
    except Exception as e:
        logger.error(f"批处理任务清理失败: {e}")
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


@router.post("/group-management")
async def cleanup_group_management_only(
    request: CleanupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    仅清理分组管理（Group、GroupedDigitalHuman、GroupedMaterial）
    - 需要输入密码确认
    - 管理员清理所有用户的分组管理
    - 普通用户只能清理自己的分组管理
    - 有运行中任务的分组会被自动保护
    """
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        is_admin = current_user.is_admin()
        user_id = None if is_admin else current_user.id

        stats = CleanupStats()
        cleaned_count = service.cleanup_group_management_only(stats, user_id=user_id, is_admin=is_admin, protect_running=True)

        logger.info(f"用户 {current_user.username} 执行了分组管理清理操作，清理 {cleaned_count} 个分组")

        return {
            "code": 200,
            "message": f"分组管理清理成功，共清理 {cleaned_count} 个分组",
            "data": {
                "stats": stats.to_dict(),
                "cleaned_count": cleaned_count,
                "operator": current_user.username,
                "timestamp": datetime.now().isoformat()
            }
        }
    except Exception as e:
        logger.error(f"分组管理清理失败: {e}")
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


# ==================== 管理员专用接口 ====================

@router.post("/admin/temp")
async def admin_cleanup_temp(
    request: CleanupRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """管理员清理 temp 目录"""
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        stats = CleanupStats()
        service.cleanup_temp_directory(stats)

        return {
            "code": 200,
            "message": "temp 目录清理成功",
            "data": {"stats": stats.to_dict()}
        }
    except Exception as e:
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


@router.post("/admin/moviepy")
async def admin_cleanup_moviepy(
    request: CleanupRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """管理员清理 MoviePy 临时文件"""
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        stats = CleanupStats()
        service.cleanup_moviepy_temp(stats)

        return {
            "code": 200,
            "message": "MoviePy 临时文件清理成功",
            "data": {"stats": stats.to_dict()}
        }
    except Exception as e:
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


@router.post("/admin/segments")
async def admin_cleanup_segments(
    request: CleanupRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """管理员清理视频片段缓存"""
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        stats = CleanupStats()
        service.cleanup_segments(stats)

        return {
            "code": 200,
            "message": "视频片段缓存清理成功",
            "data": {"stats": stats.to_dict()}
        }
    except Exception as e:
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


@router.post("/admin/redis")
async def admin_cleanup_redis(
    request: CleanupRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """管理员清理 Redis 缓存"""
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        stats = CleanupStats()
        service.cleanup_redis_cache(stats)

        return {
            "code": 200,
            "message": "Redis 缓存清理成功",
            "data": {"stats": stats.to_dict()}
        }
    except Exception as e:
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


@router.post("/admin/logs")
async def admin_cleanup_logs(
    request: CleanupRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """管理员清理日志文件"""
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        stats = CleanupStats()
        service.cleanup_log_directory(stats)

        return {
            "code": 200,
            "message": "日志文件清理成功",
            "data": {"stats": stats.to_dict()}
        }
    except Exception as e:
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


@router.post("/admin/database")
async def admin_cleanup_database(
    request: CleanupRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """管理员清理数据库记录"""
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        service = get_cleanup_service()
        stats = CleanupStats()
        service.cleanup_database_records(stats, user_id=None, is_admin=True)

        return {
            "code": 200,
            "message": "数据库记录清理成功",
            "data": {"stats": stats.to_dict()}
        }
    except Exception as e:
        return {"code": 500, "message": f"清理失败: {str(e)}", "data": None}


# ==================== 定时清理管理接口 ====================

@router.get("/scheduled/status")
async def get_scheduled_cleanup_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    获取定时清理服务状态
    """
    try:
        from scheduled_cleanup import get_scheduler_manager
        scheduler = get_scheduler_manager()
        status = scheduler.get_status()

        return {
            "code": 200,
            "message": "获取成功",
            "data": status
        }
    except Exception as e:
        logger.error(f"获取定时清理状态失败: {e}")
        return {
            "code": 500,
            "message": f"获取失败: {str(e)}",
            "data": None
        }


@router.get("/scheduled/preview")
async def preview_scheduled_cleanup(
    hours: int = 24,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_pool)
):
    """
    预览将要被定时清理的数据

    Args:
        hours: 过期时间阈值（小时），默认24小时
    """
    try:
        from scheduled_cleanup import get_scheduler_manager
        scheduler = get_scheduler_manager()
        preview = scheduler.preview_cleanup()

        return {
            "code": 200,
            "message": "预览成功",
            "data": preview
        }
    except Exception as e:
        logger.error(f"预览定时清理数据失败: {e}")
        return {
            "code": 500,
            "message": f"预览失败: {str(e)}",
            "data": None
        }


@router.post("/scheduled/run")
async def run_scheduled_cleanup_now(
    request: CleanupRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """
    立即执行一次定时清理（仅管理员）
    """
    if not current_user.verify_password(request.password):
        return {"code": 401, "message": "密码错误", "data": None}

    if not request.confirm:
        return {"code": 400, "message": "请确认清理操作", "data": None}

    try:
        from scheduled_cleanup import get_scheduler_manager
        scheduler = get_scheduler_manager()
        result = scheduler.run_now()

        logger.info(f"管理员 {current_user.username} 手动触发了定时清理")

        return {
            "code": 200,
            "message": "清理执行完成",
            "data": {
                "result": result,
                "operator": current_user.username,
                "timestamp": datetime.now().isoformat()
            }
        }
    except Exception as e:
        logger.error(f"执行定时清理失败: {e}")
        return {
            "code": 500,
            "message": f"执行失败: {str(e)}",
            "data": None
        }


class ScheduledCleanupConfigRequest(BaseModel):
    """定时清理配置请求"""
    enabled: Optional[bool] = None
    interval_hours: Optional[float] = None
    expire_hours: Optional[int] = None


@router.put("/scheduled/config")
async def update_scheduled_cleanup_config(
    request: ScheduledCleanupConfigRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """
    更新定时清理配置（仅管理员）

    注意：更改配置后需要重启服务才能完全生效
    """
    try:
        from scheduled_cleanup import get_scheduler_manager
        scheduler = get_scheduler_manager()

        status = scheduler.update_config(
            enabled=request.enabled,
            interval_hours=request.interval_hours,
            expire_hours=request.expire_hours
        )

        logger.info(f"管理员 {current_user.username} 更新了定时清理配置: "
                   f"enabled={request.enabled}, interval={request.interval_hours}, expire={request.expire_hours}")

        return {
            "code": 200,
            "message": "配置更新成功",
            "data": status
        }
    except Exception as e:
        logger.error(f"更新定时清理配置失败: {e}")
        return {
            "code": 500,
            "message": f"更新失败: {str(e)}",
            "data": None
        }


@router.post("/scheduled/start")
async def start_scheduled_cleanup(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """
    启动定时清理服务（仅管理员）
    """
    try:
        from scheduled_cleanup import get_scheduler_manager
        scheduler = get_scheduler_manager()

        if scheduler.start():
            logger.info(f"管理员 {current_user.username} 启动了定时清理服务")
            return {
                "code": 200,
                "message": "定时清理服务已启动",
                "data": scheduler.get_status()
            }
        else:
            return {
                "code": 400,
                "message": "定时清理服务已在运行中或已禁用",
                "data": scheduler.get_status()
            }
    except Exception as e:
        logger.error(f"启动定时清理服务失败: {e}")
        return {
            "code": 500,
            "message": f"启动失败: {str(e)}",
            "data": None
        }


@router.post("/scheduled/stop")
async def stop_scheduled_cleanup(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db_with_pool)
):
    """
    停止定时清理服务（仅管理员）
    """
    try:
        from scheduled_cleanup import get_scheduler_manager
        scheduler = get_scheduler_manager()

        if scheduler.stop():
            logger.info(f"管理员 {current_user.username} 停止了定时清理服务")
            return {
                "code": 200,
                "message": "定时清理服务已停止",
                "data": scheduler.get_status()
            }
        else:
            return {
                "code": 400,
                "message": "定时清理服务未在运行",
                "data": scheduler.get_status()
            }
    except Exception as e:
        logger.error(f"停止定时清理服务失败: {e}")
        return {
            "code": 500,
            "message": f"停止失败: {str(e)}",
            "data": None
        }
