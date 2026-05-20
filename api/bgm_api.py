# -*- coding: utf-8 -*-
"""
BGM背景音乐管理API
提供BGM库管理、配置更新等功能
"""
import os
import configparser
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db, User
from auth import require_login, require_admin
from bgm_processor import get_bgm_processor, BGMProcessor

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api/bgm", tags=["BGM管理"])


# ==================== 数据模型 ====================

class BGMFile(BaseModel):
    """BGM文件信息"""
    name: str
    filename: str
    path: str
    category: str
    size: int
    size_mb: float


class BGMConfig(BaseModel):
    """BGM配置"""
    library_path: str = Field(..., description="BGM库路径")
    default_volume: float = Field(0.20, description="默认音量(0-1)")
    fade_in_duration: float = Field(1.5, description="淡入时长(秒)")
    fade_out_duration: float = Field(2.5, description="淡出时长(秒)")
    smart_duck_enabled: bool = Field(True, description="是否启用智能闪避")
    duck_threshold: float = Field(-30, description="闪避阈值(dB)")
    duck_reduction: float = Field(0.10, description="闪避降低比例")


class BGMConfigUpdate(BaseModel):
    """BGM配置更新请求"""
    library_path: Optional[str] = None
    default_volume: Optional[float] = None
    fade_in_duration: Optional[float] = None
    fade_out_duration: Optional[float] = None
    smart_duck_enabled: Optional[bool] = None


# ==================== API路由 ====================

@router.get("/library")
async def get_bgm_library(
    category: Optional[str] = None,
    current_user: User = Depends(require_login)
):
    """
    获取BGM库中的所有音乐文件

    Args:
        category: 可选，按分类筛选
    """
    try:
        processor = get_bgm_processor()
        bgm_files = processor.get_bgm_library_files()

        # 按分类筛选
        if category:
            bgm_files = [f for f in bgm_files if f['category'] == category]

        # 添加格式化的文件大小
        for f in bgm_files:
            f['size_mb'] = round(f['size'] / 1024 / 1024, 2)

        # 获取所有分类
        categories = list(set(f['category'] for f in processor.get_bgm_library_files()))

        return {
            "code": 200,
            "msg": "获取成功",
            "data": {
                "files": bgm_files,
                "total": len(bgm_files),
                "categories": categories,
                "library_path": processor.config['bgm_library_path']
            }
        }
    except Exception as e:
        logger.error(f"获取BGM库失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取BGM库失败: {str(e)}")


@router.get("/categories")
async def get_bgm_categories(current_user: User = Depends(require_login)):
    """获取BGM分类列表"""
    try:
        processor = get_bgm_processor()
        bgm_files = processor.get_bgm_library_files()

        # 统计每个分类的文件数量
        category_counts = {}
        for f in bgm_files:
            cat = f['category']
            category_counts[cat] = category_counts.get(cat, 0) + 1

        categories = [
            {"name": cat, "count": count}
            for cat, count in category_counts.items()
        ]

        return {
            "code": 200,
            "msg": "获取成功",
            "data": categories
        }
    except Exception as e:
        logger.error(f"获取BGM分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/config")
async def get_bgm_config(current_user: User = Depends(require_admin)):
    """获取BGM配置（仅管理员）"""
    try:
        processor = get_bgm_processor()
        config = processor.config

        return {
            "code": 200,
            "msg": "获取成功",
            "data": {
                "library_path": config.get('bgm_library_path', 'D:/bgm_library'),
                "default_volume": config.get('default_volume', 0.20),
                "fade_in_duration": config.get('fade_in_duration', 1.5),
                "fade_out_duration": config.get('fade_out_duration', 2.5),
                "smart_duck_enabled": config.get('smart_duck_enabled', True),
                "duck_threshold": config.get('duck_threshold', -30),
                "duck_reduction": config.get('duck_reduction', 0.10)
            }
        }
    except Exception as e:
        logger.error(f"获取BGM配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/config")
async def update_bgm_config(
    config_update: BGMConfigUpdate,
    current_user: User = Depends(require_admin)
):
    """更新BGM配置（仅管理员）"""
    try:
        config_path = 'config/config.ini'
        parser = configparser.ConfigParser()
        parser.read(config_path)

        # 确保BGM节存在
        if not parser.has_section('BGM'):
            parser.add_section('BGM')

        # 更新配置
        if config_update.library_path is not None:
            parser.set('BGM', 'library_path', config_update.library_path)
        if config_update.default_volume is not None:
            parser.set('BGM', 'default_volume', str(config_update.default_volume))
        if config_update.fade_in_duration is not None:
            parser.set('BGM', 'fade_in_duration', str(config_update.fade_in_duration))
        if config_update.fade_out_duration is not None:
            parser.set('BGM', 'fade_out_duration', str(config_update.fade_out_duration))
        if config_update.smart_duck_enabled is not None:
            parser.set('BGM', 'smart_duck_enabled', str(config_update.smart_duck_enabled).lower())

        # 写入配置文件
        with open(config_path, 'w', encoding='utf-8') as f:
            parser.write(f)

        # 重新加载BGM处理器配置
        global _bgm_processor
        from bgm_processor import _bgm_processor
        _bgm_processor = None  # 重置单例，下次获取时会重新加载配置

        logger.info(f"BGM配置已更新")

        return {
            "code": 200,
            "msg": "配置已更新",
            "data": None
        }
    except Exception as e:
        logger.error(f"更新BGM配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/random")
async def get_random_bgm(
    category: Optional[str] = None,
    current_user: User = Depends(require_login)
):
    """随机获取一个BGM文件"""
    try:
        processor = get_bgm_processor()
        bgm_path = processor.get_random_bgm(category)

        if not bgm_path:
            return {
                "code": 404,
                "msg": "没有可用的BGM文件",
                "data": None
            }

        # 获取文件信息
        filename = os.path.basename(bgm_path)
        name = os.path.splitext(filename)[0]
        size = os.path.getsize(bgm_path) if os.path.exists(bgm_path) else 0

        return {
            "code": 200,
            "msg": "获取成功",
            "data": {
                "name": name,
                "filename": filename,
                "path": bgm_path,
                "size": size,
                "size_mb": round(size / 1024 / 1024, 2)
            }
        }
    except Exception as e:
        logger.error(f"获取随机BGM失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/duration/{bgm_path:path}")
async def get_bgm_duration(
    bgm_path: str,
    current_user: User = Depends(require_login)
):
    """获取BGM文件时长"""
    try:
        processor = get_bgm_processor()
        duration = processor.get_audio_duration(bgm_path)

        return {
            "code": 200,
            "msg": "获取成功",
            "data": {
                "path": bgm_path,
                "duration": duration,
                "duration_str": f"{int(duration // 60)}:{int(duration % 60):02d}"
            }
        }
    except Exception as e:
        logger.error(f"获取BGM时长失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/scan")
async def scan_bgm_library(current_user: User = Depends(require_admin)):
    """手动扫描BGM库（仅管理员）"""
    try:
        # 重置单例，强制重新扫描
        import bgm_processor
        bgm_processor._bgm_processor = None

        processor = get_bgm_processor()
        bgm_files = processor.get_bgm_library_files()

        # 统计信息
        total_size = sum(f['size'] for f in bgm_files)
        categories = list(set(f['category'] for f in bgm_files))

        logger.info(f"BGM库扫描完成: {len(bgm_files)} 个文件, {len(categories)} 个分类")

        return {
            "code": 200,
            "msg": "扫描完成",
            "data": {
                "total_files": len(bgm_files),
                "total_size_mb": round(total_size / 1024 / 1024, 2),
                "categories": categories,
                "library_path": processor.config['bgm_library_path']
            }
        }
    except Exception as e:
        logger.error(f"扫描BGM库失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
