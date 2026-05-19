# -*- coding: utf-8 -*-
"""
素材同步API模块
提供素材同步服务的API接口
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Optional

from auth import require_admin
from database import get_db, User
from material_sync_service import get_material_sync_service

router = APIRouter(prefix="/api/materials", tags=["素材管理"])


class MaterialSyncStatusResponse(BaseModel):
    """素材同步状态响应"""
    running: bool
    base_dir: str
    auto_sync: bool
    sync_interval: int
    last_scan_time: Optional[str]
    indexed_files: int
    smart_match: bool


class MaterialIntegrityResponse(BaseModel):
    """素材完整性检查响应"""
    total: int
    valid: int
    missing: int
    recovered: int
    unrecoverable: int
    details: List[Dict]


class DirectoryGroupResponse(BaseModel):
    """目录分组响应"""
    name: str
    path: str
    count: int
    total_size: int


@router.get("/sync/status")
async def get_sync_status(current_user: User = Depends(require_admin)):
    """
    获取素材同步服务状态

    需要管理员权限
    """
    service = get_material_sync_service()
    status = service.get_status()
    return {
        "code": 200,
        "data": status
    }


@router.post("/sync/scan")
async def trigger_scan(current_user: User = Depends(require_admin)):
    """
    手动触发一次素材扫描

    需要管理员权限
    """
    service = get_material_sync_service()
    service.force_scan()
    return {
        "code": 200,
        "msg": "素材扫描已触发",
        "data": service.get_status()
    }


@router.get("/integrity/check")
async def check_integrity(current_user: User = Depends(require_admin)):
    """
    检查素材完整性

    检查所有素材记录的文件是否存在，尝试自动修复路径

    需要管理员权限
    """
    service = get_material_sync_service()

    # 先确保索引已建立
    if not service._file_index:
        service.force_scan()

    result = service.check_material_integrity()
    return {
        "code": 200,
        "data": result
    }


@router.get("/directories")
async def get_directory_groups(current_user: User = Depends(require_admin)):
    """
    获取素材目录分组信息

    列出素材根目录下的所有子目录及其文件统计

    需要管理员权限
    """
    service = get_material_sync_service()
    groups = service.get_directory_groups()

    # 格式化文件大小
    for group in groups:
        size_mb = group['total_size'] / (1024 * 1024)
        group['total_size_display'] = f"{size_mb:.2f} MB"

    return {
        "code": 200,
        "data": groups
    }


@router.post("/resolve")
async def resolve_path(
    file_path: str,
    current_user: User = Depends(require_admin)
):
    """
    解析素材路径

    根据智能匹配规则，查找文件的实际路径

    需要管理员权限
    """
    service = get_material_sync_service()

    # 确保索引已建立
    if not service._file_index:
        service.force_scan()

    resolved = service.resolve_material_path(file_path)

    return {
        "code": 200,
        "data": {
            "original_path": file_path,
            "resolved_path": resolved,
            "found": resolved is not None
        }
    }


@router.post("/sync/start")
async def start_sync_service(current_user: User = Depends(require_admin)):
    """
    启动素材同步服务

    需要管理员权限
    """
    service = get_material_sync_service()
    service.start()
    return {
        "code": 200,
        "msg": "素材同步服务已启动",
        "data": service.get_status()
    }


@router.post("/sync/stop")
async def stop_sync_service(current_user: User = Depends(require_admin)):
    """
    停止素材同步服务

    需要管理员权限
    """
    service = get_material_sync_service()
    service.stop()
    return {
        "code": 200,
        "msg": "素材同步服务已停止",
        "data": service.get_status()
    }
