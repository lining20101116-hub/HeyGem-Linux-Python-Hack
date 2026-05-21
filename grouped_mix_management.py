# -*- coding: utf-8 -*-
"""
分组混剪管理模块
实现将数字人分组与素材分组进行批量混剪合成
"""
import os
import uuid
import time
import random
import threading
import shutil
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional
from datetime import datetime

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from moviepy.editor import VideoFileClip, concatenate_videoclips, AudioFileClip

from database import (
    get_db, User, Material, Task, GroupedMixVideo, Group, VideoModel,
    GroupedDigitalHuman, GroupedMaterial,
    get_grouped_mix_video_by_uuid, update_grouped_mix_video_status,
    get_group_by_uuid, SessionLocal
)
from auth import require_login, require_admin
from y_utils.logger import logger
from config_manager import get_result_dir, get_data_dir, get_video_quality_config
from process_video import merge_digital_with_material
from material_sync_service import resolve_material_path, get_material_sync_service
from bgm_processor import add_bgm_to_video, get_bgm_processor
import configparser
import re

# ✅ 线程池配置 - 支持并发处理，每个任务使用独立目录
grouped_mix_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="GroupedMixWorker")


def get_grouped_mix_output_path_format() -> str:
    """
    从配置文件获取分组混剪输出路径格式

    Returns:
        'uuid' - 按UUID存放: result/grouped_mix/{uuid}/final_output.mp4
        'group_video' - 按素材分组+视频名称存放: result/grouped_mix/{group_name}/{video_name}.mp4
    """
    try:
        config = configparser.ConfigParser()
        config.read('config/config.ini', encoding='utf-8')
        if config.has_section('GROUPED_MIX'):
            return config.get('GROUPED_MIX', 'output_path_format', fallback='uuid').strip()
    except Exception as e:
        logger.warning(f"读取分组混剪路径配置失败: {e}")
    return 'uuid'


def set_grouped_mix_output_path_format(path_format: str) -> bool:
    """
    设置分组混剪输出路径格式

    Args:
        path_format: 'uuid' 或 'group_video'

    Returns:
        是否设置成功
    """
    try:
        config = configparser.ConfigParser()
        config.read('config/config.ini', encoding='utf-8')

        if not config.has_section('GROUPED_MIX'):
            config.add_section('GROUPED_MIX')

        config.set('GROUPED_MIX', 'output_path_format', path_format)

        with open('config/config.ini', 'w', encoding='utf-8') as f:
            config.write(f)

        logger.info(f"分组混剪输出路径格式已设置为: {path_format}")
        return True
    except Exception as e:
        logger.error(f"设置分组混剪路径配置失败: {e}")
        return False


def sanitize_filename(name: str) -> str:
    """
    清理文件名，移除不合法字符
    """
    # 移除或替换不合法的文件名字符
    sanitized = re.sub(r'[\\/:*?"<>|]', '_', name)
    # 移除前后空格
    sanitized = sanitized.strip()
    # 限制长度
    if len(sanitized) > 100:
        sanitized = sanitized[:100]
    return sanitized or 'unnamed'


def normalize_path(path: str) -> str:
    """
    标准化路径格式（Windows本地环境）

    示例:
        E:\\shipin\\sucai\\长城 -> E:/shipin/sucai/长城
        E:/shipin/sucai/长城 -> E:/shipin/sucai/长城 (不变)
        /mnt/e/shipin/sucai/长城 -> E:/shipin/sucai/长城 (WSL路径转Windows)

    Args:
        path: 输入路径（可能是Windows格式或WSL格式）

    Returns:
        标准化的本地路径（使用正斜杠）
    """
    if not path:
        return path

    path = path.strip()

    # 如果是 WSL 路径格式，转换为 Windows 路径
    if path.startswith('/mnt/'):
        # /mnt/e/shipin/sucai -> E:/shipin/sucai
        parts = path.split('/')
        if len(parts) >= 3:
            drive_letter = parts[2].upper()
            rest_path = '/'.join(parts[3:])
            path = f"{drive_letter}:/{rest_path}"
            logger.info(f"路径转换(WSL->Windows): {path}")
            return path

    # 检测 Windows 路径格式: C:\xxx 或 C:/xxx，统一为正斜杠
    windows_path_pattern = re.match(r'^([A-Za-z]):[/\\](.*)$', path)
    if windows_path_pattern:
        drive_letter = windows_path_pattern.group(1).upper()
        rest_path = windows_path_pattern.group(2)
        # 将反斜杠替换为正斜杠
        rest_path = rest_path.replace('\\', '/')
        return f"{drive_letter}:/{rest_path}"

    # 其他情况，尝试将反斜杠替换为正斜杠
    return path.replace('\\', '/')


# 检测运行环境
def is_running_in_wsl() -> bool:
    """检测当前是否在WSL环境中运行"""
    try:
        with open('/proc/version', 'r') as f:
            content = f.read().lower()
            return 'microsoft' in content or 'wsl' in content
    except:
        return False


# 转换Windows路径为WSL路径（当运行在WSL环境时）
def convert_windows_path_to_wsl(path: str) -> str:
    """
    转换Windows路径为WSL路径格式

    当运行在WSL环境时，将Windows路径转换为WSL可识别的格式：
        E:\\shipin\\sucai -> /mnt/e/shipin/sucai
        E:/shipin/sucai -> /mnt/e/shipin/sucai

    当运行在Windows原生环境时，返回规范化的Windows路径

    Args:
        path: 输入路径（可能是Windows格式）

    Returns:
        转换后的路径
    """
    if not path:
        return path

    path = path.strip()

    # 如果已经是WSL路径格式，直接返回
    if path.startswith('/mnt/'):
        return path

    # 检测是否在WSL环境运行
    running_in_wsl = is_running_in_wsl()

    # 检测 Windows 路径格式: C:\xxx 或 C:/xxx
    windows_path_pattern = re.match(r'^([A-Za-z]):[/\\](.*)$', path)

    if windows_path_pattern:
        drive_letter = windows_path_pattern.group(1).lower()
        rest_path = windows_path_pattern.group(2)
        # 将反斜杠替换为正斜杠
        rest_path = rest_path.replace('\\', '/')

        if running_in_wsl:
            # WSL环境：转换为 /mnt/x/... 格式
            wsl_path = f"/mnt/{drive_letter}/{rest_path}"
            logger.info(f"路径转换(Windows->WSL): {path} -> {wsl_path}")
            return wsl_path
        else:
            # Windows原生环境：返回规范化的Windows路径
            return f"{drive_letter.upper()}:/{rest_path}"

    # 其他情况，尝试将反斜杠替换为正斜杠
    return path.replace('\\', '/')


def generate_grouped_mix_output_path(grouped_mix_uuid: str, group_name: str, video_name: str) -> str:
    """
    根据配置生成分组混剪输出路径

    Args:
        grouped_mix_uuid: 混剪UUID
        group_name: 素材分组名称
        video_name: 视频名称

    Returns:
        输出文件完整路径
    """
    path_format = get_grouped_mix_output_path_format()
    result_base = get_result_dir()

    if path_format == 'group_video':
        # 按素材分组+视频名称存放
        safe_group_name = sanitize_filename(group_name)
        safe_video_name = sanitize_filename(video_name)
        result_dir = os.path.join(result_base, "grouped_mix", safe_group_name)
        os.makedirs(result_dir, exist_ok=True)
        return os.path.join(result_dir, f"{safe_video_name}.mp4")
    else:
        # 默认按UUID存放
        result_dir = os.path.join(result_base, "grouped_mix", grouped_mix_uuid)
        os.makedirs(result_dir, exist_ok=True)
        return os.path.join(result_dir, "final_output.mp4")


class GroupedMixStartRequest(BaseModel):
    grouped_mix_uuid: str = Field(..., description="分组混剪UUID")


def register_grouped_mix_apis(app: FastAPI):
    """注册分组混剪管理相关的API"""
    
    @app.post("/api/grouped_mix_videos/{grouped_mix_uuid}/synthesize")
    async def synthesize_grouped_mix_video(
        grouped_mix_uuid: str,
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """开始合成分组混剪"""
        grouped_mix = get_grouped_mix_video_by_uuid(db, grouped_mix_uuid)
        if not grouped_mix:
            raise HTTPException(status_code=404, detail="分组混剪不存在")

        # 检查权限
        if not current_user.is_admin() and grouped_mix.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此分组混剪")

        # 检查状态（只有新建和失败状态可以重新合成）
        if grouped_mix.status not in ['new', 'failed']:
            raise HTTPException(status_code=400, detail="只有新建或失败状态的分组混剪可以合成")

        # 检查关联的分组任务是否已完成
        from database import get_grouped_task_by_uuid
        grouped_task = get_grouped_task_by_uuid(db, grouped_mix.grouped_task_uuid)
        if not grouped_task:
            raise HTTPException(status_code=400, detail="关联的分组任务不存在")

        # 状态映射（用于友好显示）
        status_names = {
            'new': '新建',
            'pending': '等待中',
            'processing': '处理中',
            'completed': '已完成',
            'failed': '失败'
        }
        task_status_name = status_names.get(grouped_task.status, grouped_task.status)

        if grouped_task.status == 'failed':
            raise HTTPException(status_code=400,
                detail=f"关联的分组任务已失败，请先重新处理分组任务")

        if grouped_task.status != 'completed':
            raise HTTPException(status_code=400,
                detail=f"分组任务尚未完成（当前状态: {task_status_name}），请等待任务完成后再合成混剪")

        # 提交合成任务
        grouped_mix_executor.submit(process_grouped_mix_video, grouped_mix_uuid)

        return {
            "code": 200,
            "msg": "分组混剪合成任务已提交"
        }


def register_grouped_mix_download_api(app: FastAPI):
    """注册分组混剪下载API"""

    @app.get("/grouped_mix/{grouped_mix_uuid}")
    def download_grouped_mix_video(grouped_mix_uuid: str, db: Session = Depends(get_db)):
        """分组混剪成品下载接口"""
        grouped_mix = get_grouped_mix_video_by_uuid(db, grouped_mix_uuid)
        if not grouped_mix:
            raise HTTPException(status_code=404, detail="分组混剪不存在")

        if grouped_mix.status != 'completed':
            raise HTTPException(status_code=400, detail="分组混剪未完成")

        if not grouped_mix.output_file_path or not os.path.exists(grouped_mix.output_file_path):
            raise HTTPException(status_code=404, detail="分组混剪文件不存在")

        return FileResponse(
            path=grouped_mix.output_file_path,
            filename=f"{grouped_mix.name}.mp4",
            media_type='video/mp4'
        )


def process_grouped_mix_video(grouped_mix_uuid: str):
    """处理分组混剪合成任务"""
    db = None
    try:
        db = SessionLocal()

        # 获取分组混剪记录
        grouped_mix = get_grouped_mix_video_by_uuid(db, grouped_mix_uuid)
        if not grouped_mix:
            logger.error(f"分组混剪记录不存在: {grouped_mix_uuid}")
            return

        # 更新状态为处理中
        update_grouped_mix_video_status(db, grouped_mix_uuid, 'processing')
        logger.info(f"开始处理分组混剪任务: {grouped_mix_uuid}")

        # 获取分组任务
        from database import get_grouped_task_by_uuid
        grouped_task = get_grouped_task_by_uuid(db, grouped_mix.grouped_task_uuid)

        if not grouped_task:
            update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason="关联的分组任务不存在")
            return

        # 检查素材来源：优先使用material_folder_path，其次使用material_group_uuid
        use_folder_path = bool(grouped_mix.material_folder_path and grouped_mix.material_folder_path.strip())
        material_group = None

        if not use_folder_path:
            # 兼容旧逻辑：使用素材分组
            if grouped_mix.material_group_uuid:
                material_group = get_group_by_uuid(db, grouped_mix.material_group_uuid)
            if not material_group:
                update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason="未指定素材文件夹路径或素材分组")
                return

        # 检查分组任务是否已完成
        if grouped_task.status != 'completed':
            update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason="分组任务尚未完成")
            return

        # 从分组任务的扩展JSON中获取最终合成的数字人视频
        digital_human_video_path = None
        if grouped_task.ext_json:
            try:
                import json
                ext_data = json.loads(grouped_task.ext_json)
                # 使用final_video_path，这是已经合成好的完整数字人视频
                digital_human_video_path = ext_data.get('final_video_path')
                
                if digital_human_video_path:
                    if os.path.exists(digital_human_video_path):
                        logger.info(f"找到已合成的数字人视频: {digital_human_video_path}")
                    else:
                        logger.error(f"数字人视频文件不存在: {digital_human_video_path}")
                        digital_human_video_path = None
                else:
                    logger.error("ext_json中没有final_video_path字段")
                        
            except Exception as e:
                logger.error(f"解析分组任务扩展数据失败: {e}")
                import traceback
                traceback.print_exc()

        if not digital_human_video_path:
            update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason="分组任务中没有可用的数字人视频文件")
            return
            
        logger.info(f"使用数字人视频: {digital_human_video_path}")

        # 获取素材视频列表
        material_videos = []
        video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.wmv', '.flv']

        if use_folder_path:
            # 新逻辑：直接扫描本地文件夹
            # 自动转换 Windows 路径为 WSL 路径
            folder_path = convert_windows_path_to_wsl(grouped_mix.material_folder_path.strip())
            logger.info(f"从本地文件夹扫描素材: {folder_path}")

            if not os.path.isdir(folder_path):
                error_msg = f"素材文件夹不存在或无法访问: {folder_path}"
                logger.error(error_msg)
                update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason=error_msg)
                return

            # 扫描文件夹中的视频文件
            video_files = []
            for file_name in os.listdir(folder_path):
                file_extension = os.path.splitext(file_name)[1].lower()
                if file_extension in video_extensions:
                    file_path = os.path.join(folder_path, file_name)
                    if os.path.isfile(file_path):
                        video_files.append((file_name, file_path))

            # 按文件名排序
            video_files.sort(key=lambda x: x[0])

            logger.info(f"文件夹 {folder_path} 包含 {len(video_files)} 个视频文件")

            for idx, (file_name, file_path) in enumerate(video_files):
                material_videos.append({
                    'path': file_path,
                    'order_index': idx,
                    'uuid': f"folder_{idx}",  # 生成一个唯一标识
                    'file_name': file_name
                })
                logger.info(f"✓ 找到素材: {file_name}")

            if not material_videos:
                error_msg = f"文件夹中没有视频文件: {folder_path}"
                logger.error(error_msg)
                update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason=error_msg)
                return

            logger.info(f"从文件夹扫描到 {len(material_videos)} 个视频文件")

        else:
            # 旧逻辑：从数据库素材分组获取
            grouped_materials = db.query(GroupedMaterial).filter(
                GroupedMaterial.group_uuid == material_group.group_uuid
            ).order_by(GroupedMaterial.order_index).all()

            # 初始化素材同步服务（确保索引已建立）
            material_sync_service = get_material_sync_service()
            if not material_sync_service._file_index:
                logger.info("素材索引为空，执行一次扫描...")
                material_sync_service.force_scan()

            logger.info(f"素材分组 {material_group.name} 包含 {len(grouped_materials)} 条素材记录")

            for grouped_material in grouped_materials:
                material = db.query(Material).filter(
                    Material.material_uuid == grouped_material.material_uuid
                ).first()
                if not material:
                    logger.warning(f"素材记录不存在: {grouped_material.material_uuid}")
                    continue

                # 使用智能路径匹配
                resolved_path = resolve_material_path(material.file_path)

                if resolved_path:
                    # 如果路径发生变化，更新数据库
                    if resolved_path != material.file_path:
                        logger.info(f"更新素材路径: {material.file_name}")
                        logger.info(f"  旧路径: {material.file_path}")
                        logger.info(f"  新路径: {resolved_path}")
                        material.file_path = resolved_path
                        db.commit()

                    # 检查是否为视频文件
                    file_extension = os.path.splitext(material.file_name)[1].lower()
                    if file_extension in video_extensions:
                        material_videos.append({
                            'path': resolved_path,
                            'order_index': grouped_material.order_index,
                            'uuid': material.material_uuid
                        })
                        logger.info(f"✓ 找到素材: {material.file_name}")
                    else:
                        logger.warning(f"非视频文件: {material.file_name} ({file_extension})")
                else:
                    logger.warning(f"✗ 素材文件不存在且无法匹配: {material.file_name}")
                    logger.warning(f"  原路径: {material.file_path}")

            if not material_videos:
                # 提供更详细的错误信息
                error_msg = f"素材分组中没有可用的视频素材 (共{len(grouped_materials)}条记录均无法解析)"
                logger.error(error_msg)
                logger.error(f"请检查素材目录配置: {material_sync_service.base_dir}")
                update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason=error_msg)
                return

            logger.info(f"成功解析 {len(material_videos)}/{len(grouped_materials)} 个素材文件")

        # 将素材拆分成2秒的片段
        logger.info(f"开始将 {len(material_videos)} 个素材拆分成2秒片段")
        material_segments = []
        # ✅ 使用独立的任务目录，避免并发冲突
        task_work_dir = os.path.join("temp", "grouped_mix", grouped_mix_uuid)
        os.makedirs(task_work_dir, exist_ok=True)  # 确保临时工作目录存在
        # ✅ 将segment文件放到任务相关的目录中，而不是根目录
        segment_dir = os.path.join("data", "grouped_mix", grouped_mix_uuid, "segments")
        os.makedirs(segment_dir, exist_ok=True)
        logger.info(f"使用独立工作目录: {task_work_dir}")
        logger.info(f"segment文件将保存到任务目录: {segment_dir}")

        # 读取视频质量配置
        vq_config = get_video_quality_config()
        target_resolution = vq_config.get('target_resolution')
        res_label = f"{target_resolution[0]}x{target_resolution[1]}" if target_resolution else "auto(跟随数字人)"
        logger.info(f"视频质量配置: fps_mode={vq_config['fps_mode']}, resolution={res_label}, "
                     f"intermediate={vq_config['intermediate_bitrate']}/{vq_config['intermediate_preset']}, "
                     f"output={vq_config['output_bitrate']}/{vq_config['output_preset']}")

        # fps 自动检测：auto 模式下跟随数字人视频帧率，fixed 模式使用配置值
        if vq_config['fps_mode'] == 'auto':
            dh_probe = VideoFileClip(digital_human_video_path)
            target_fps = int(dh_probe.fps)
            dh_probe.close()
            logger.info(f"fps_mode=auto: 检测到数字人帧率 {target_fps}fps，使用该帧率")
        else:
            target_fps = vq_config['fixed_fps']
            logger.info(f"fps_mode=fixed: 使用配置帧率 {target_fps}fps")

        for mat_idx, material_video in enumerate(material_videos):
            try:
                logger.info(f"拆分素材 {mat_idx + 1}/{len(material_videos)}: {material_video['uuid']}")
                clip = VideoFileClip(material_video['path'])
                duration = clip.duration
                segment_duration = 2.0  # 2秒片段
                
                # 计算需要拆分的片段数
                num_segments = int(duration // segment_duration)
                if duration % segment_duration > 0.5:  # 如果剩余时长超过0.5秒，也算一个片段
                    num_segments += 1
                
                logger.info(f"素材时长 {duration:.2f}秒，将拆分为 {num_segments} 个片段")
                
                # 拆分视频片段
                for seg_idx in range(num_segments):
                    start_time = seg_idx * segment_duration
                    end_time = min((seg_idx + 1) * segment_duration, duration)
                    
                    # 跳过太短的片段（小于0.5秒）
                    if end_time - start_time < 0.5:
                        continue
                    
                    segment_path = os.path.join(segment_dir, f"segment_{mat_idx}_{seg_idx}.mp4")
                    
                    # 提取片段
                    segment_clip = clip.subclip(start_time, end_time)
                    
                    # 尝试写入视频文件，处理音频可能出错的情况
                    try:
                        # ✅ 检查片段是否有音频，没有音频就直接无音频输出
                        has_audio = segment_clip.audio is not None

                        if has_audio:
                            segment_clip.write_videofile(
                                segment_path,
                                codec='libx264',
                                audio_codec='aac',
                                fps=target_fps,
                                preset=vq_config['intermediate_preset'],
                                bitrate=vq_config['intermediate_bitrate'],
                                logger=None,
                                temp_audiofile=os.path.join(task_work_dir, f"temp_audio_{mat_idx}_{seg_idx}.m4a")
                            )
                        else:
                            logger.info(f"片段 {mat_idx}_{seg_idx} 无音频轨道，使用无音频输出")
                            segment_clip.write_videofile(
                                segment_path,
                                codec='libx264',
                                audio=False,
                                fps=target_fps,
                                preset=vq_config['intermediate_preset'],
                                bitrate=vq_config['intermediate_bitrate'],
                                logger=None
                            )
                    except (AttributeError, OSError, TypeError) as audio_error:
                        logger.warning(f"音频处理失败(片段 {mat_idx}_{seg_idx})，尝试无音频输出: {audio_error}")
                        try:
                            segment_clip.write_videofile(
                                segment_path,
                                codec='libx264',
                                audio=False,
                                fps=target_fps,
                                preset=vq_config['intermediate_preset'],
                                bitrate=vq_config['intermediate_bitrate'],
                                logger=None
                            )
                            logger.info(f"✓ 片段 {mat_idx}_{seg_idx} 已使用无音频输出成功生成")
                        except Exception as e:
                            logger.error(f"✗ 无音频输出也失败(片段 {mat_idx}_{seg_idx}): {e}")
                            segment_clip.close()
                            continue
                    
                    segment_clip.close()
                    
                    if os.path.exists(segment_path):
                        material_segments.append({
                            'path': segment_path,
                            'order_index': material_video['order_index'],
                            'segment_index': seg_idx,
                            'uuid': f"{material_video['uuid']}_seg{seg_idx}",
                            'parent_uuid': material_video['uuid']
                        })
                        logger.info(f"生成片段: {segment_path} ({start_time:.2f}s - {end_time:.2f}s)")
                    
                clip.close()
                
            except Exception as e:
                logger.error(f"拆分素材 {material_video['path']} 失败: {str(e)}")
                import traceback
                traceback.print_exc()
                continue
        
        if not material_segments:
            update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason="素材拆分失败，没有生成任何片段")
            return
        
        logger.info(f"素材拆分完成，共生成 {len(material_segments)} 个2秒片段")
        
        # 用拆分后的片段替换原始素材列表
        material_videos = material_segments

        # 按照指定顺序排序素材片段
        material_order = grouped_mix.material_order
        if material_order == 'sequential':
            # 按原始素材顺序和片段索引排序
            material_videos.sort(key=lambda x: (x['order_index'], x.get('segment_index', 0)))
        elif material_order == 'reverse':
            # 按原始素材逆序和片段索引排序
            material_videos.sort(key=lambda x: (x['order_index'], x.get('segment_index', 0)), reverse=True)
        elif material_order == 'random':
            # 随机打乱所有片段
            random.shuffle(material_videos)
        elif material_order == 'custom' and grouped_mix.custom_material_order:
            # 自定义顺序
            try:
                custom_order = [int(x.strip()) for x in grouped_mix.custom_material_order.split(',')]
                # 创建顺序映射
                order_map = {order: idx for idx, order in enumerate(custom_order)}
                material_videos.sort(key=lambda x: (order_map.get(x['order_index'], 9999), x.get('segment_index', 0)))
            except Exception as e:
                logger.warning(f"自定义素材顺序解析失败: {e}，使用默认顺序")
                material_videos.sort(key=lambda x: (x['order_index'], x.get('segment_index', 0)))

        # 创建输出目录（使用独立的任务工作目录）
        output_dir = os.path.join(task_work_dir, "output")
        os.makedirs(output_dir, exist_ok=True)
        logger.info(f"使用独立输出目录: {output_dir}")

        # 开始混剪：将完整的数字人视频与素材片段进行混剪
        logger.info(f"=" * 60)
        logger.info(f"开始混剪：1个数字人视频 × {len(material_videos)} 个2秒素材片段")
        logger.info(f"数字人视频: {digital_human_video_path}")
        logger.info(f"素材占用比例: {grouped_mix.material_ratio}")
        logger.info(f"素材顺序: {material_order}")
        logger.info(f"=" * 60)
        
        material_ratio = float(grouped_mix.material_ratio)
        
        # 获取数字人视频时长，用于合理分配素材
        dh_clip = VideoFileClip(digital_human_video_path)
        dh_duration = dh_clip.duration
        dh_clip.close()
        logger.info(f"数字人视频总时长: {dh_duration:.2f}秒")
        
        # 循环使用所有素材片段创建一个完整的素材背景视频
        logger.info(f"创建素材背景视频，循环使用 {len(material_videos)} 个素材片段")
        material_clips = []
        current_duration = 0
        material_idx = 0
        
        while current_duration < dh_duration:
            material_video = material_videos[material_idx % len(material_videos)]
            try:
                mat_clip = VideoFileClip(material_video['path'])
                material_clips.append(mat_clip)
                current_duration += mat_clip.duration
                logger.info(f"添加素材片段 {material_idx + 1}: {material_video['path']} ({mat_clip.duration:.2f}s)")
                material_idx += 1
            except Exception as e:
                logger.error(f"加载素材片段失败: {e}")
                material_idx += 1
                continue
        
        if not material_clips:
            dh_clip.close()
            update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason="无法加载任何素材片段")
            return
        
        # 拼接素材片段
        logger.info(f"拼接 {len(material_clips)} 个素材片段")
        full_material_clip = concatenate_videoclips(material_clips)
        
        # 截取与数字人视频相同时长
        if full_material_clip.duration > dh_duration:
            full_material_clip = full_material_clip.subclip(0, dh_duration)
        
        # 生成完整的素材背景视频
        temp_material_bg = os.path.join(output_dir, "material_background.mp4")
        logger.info(f"生成素材背景视频: {temp_material_bg}")
        full_material_clip.write_videofile(
            temp_material_bg,
            codec='libx264',
            audio=False,
            fps=target_fps,
            preset=vq_config['intermediate_preset'],
            bitrate=vq_config['intermediate_bitrate'],
            logger=None
        )
        
        # 清理素材clips
        for clip in material_clips:
            clip.close()
        full_material_clip.close()
        
        # 使用混剪函数合成最终视频
        final_output = os.path.join(output_dir, "final_output.mp4")
        logger.info(f"混剪数字人视频与素材背景")
        
        try:
            # 转场参数
            transition_enabled = getattr(grouped_mix, 'transition_enabled', 'false') == 'true'
            transition_type = getattr(grouped_mix, 'transition_type', 'fade')
            transition_duration = float(getattr(grouped_mix, 'transition_duration', '0.5') or '0.5')
            dm_transition = getattr(grouped_mix, 'digital_material_transition', 'true') == 'true'
            mm_transition = getattr(grouped_mix, 'material_material_transition', 'true') == 'true'

            merge_digital_with_material(
                digital_video=digital_human_video_path,
                material_video=temp_material_bg,
                output_video=final_output,
                target_fps=target_fps,
                target_resolution=target_resolution,
                subtitles=None,  # 分组混剪暂不添加字幕
                material_percent=material_ratio,
                highlight_color=["#F3DF07"],
                min_segment_duration=1.0,  # 最小1秒片段
                max_segment_duration=3.0,  # 最大3秒片段
                # 转场配置
                transition_enabled=transition_enabled,
                transition_type=transition_type,
                transition_duration=transition_duration,
                dm_transition=dm_transition,
                mm_transition=mm_transition,
                output_bitrate=vq_config['output_bitrate'],
                output_preset=vq_config['output_preset'],
                material_scale_quality=vq_config.get('material_scale_quality', 'high'),
                material_max_upscale_ratio=vq_config.get('material_max_upscale_ratio', 2.0)
            )
            
            dh_clip.close()
            
            if not os.path.exists(final_output):
                logger.error(f"混剪输出文件未生成: {final_output}")
                update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason="混剪失败")
                return
                
            logger.info(f"✓ 混剪完成: {final_output}")
                    
        except Exception as e:
            dh_clip.close()
            logger.error(f"混剪失败: {str(e)}")
            import traceback
            traceback.print_exc()
            update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason=f"混剪失败: {str(e)}")
            return
        
        # 继续后续处理（复制最终混剪结果）
        final_result_path = None
        
        try:
            # 混剪已完成，final_output就是最终结果
            if os.path.exists(final_output):
                logger.info(f"混剪输出文件存在: {final_output}")
            else:
                logger.error(f"混剪输出文件不存在: {final_output}")
                update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason="混剪输出文件不存在")
                return
            
            # 直接使用已生成的final_output，不需要拼接
            logger.info(f"混剪已完成，输出文件: {final_output}")
            
            # 检查输出文件是否生成
            if os.path.exists(final_output):
                # ✅ 使用配置的路径格式生成输出路径
                final_result_path = generate_grouped_mix_output_path(
                    grouped_mix_uuid=grouped_mix_uuid,
                    group_name=material_group.name if material_group else 'unknown',
                    video_name=grouped_mix.name if grouped_mix else grouped_mix_uuid
                )
                # 确保目录存在
                os.makedirs(os.path.dirname(final_result_path), exist_ok=True)

                try:
                    shutil.move(final_output, final_result_path)
                    logger.info(f"✓ 最终文件已移动到: {final_result_path}")
                except Exception as e:
                    logger.error(f"移动最终文件失败: {e}")
                    final_result_path = final_output  # 使用原路径

                # ✅ 封面处理 - 在BGM之前添加封面
                if grouped_mix.cover_enabled == 'true':
                    logger.info("=" * 60)
                    logger.info("开始添加视频封面...")
                    logger.info(f"封面标题: {grouped_mix.cover_title or grouped_mix.name}")
                    logger.info(f"文字位置: {grouped_mix.cover_position or 'center'}")
                    logger.info(f"封面时长: {grouped_mix.cover_duration or '2.0'}秒")
                    logger.info(f"自定义封面图: {grouped_mix.cover_image_path or '从视频提取'}")
                    logger.info("=" * 60)

                    try:
                        from cover_generator import CoverGenerator, CoverConfig

                        # 创建封面配置
                        cover_config = CoverConfig(
                            text_position=grouped_mix.cover_position or 'center',
                            cover_duration=float(grouped_mix.cover_duration or 2.0)
                        )

                        generator = CoverGenerator(cover_config)

                        # 封面标题（优先使用配置的标题，否则使用任务名称）
                        cover_title = grouped_mix.cover_title or grouped_mix.name or "精彩视频"

                        # 封面图片和输出路径
                        cover_output_dir = os.path.dirname(final_result_path)
                        cover_image_path = os.path.join(cover_output_dir, f"{grouped_mix_uuid}_cover.jpg")
                        cover_video_output = final_result_path.replace('.mp4', '_with_cover.mp4')

                        # 如果用户提供了自定义封面图片
                        # 转换封面图片路径（Windows -> WSL）
                        custom_cover_path = convert_windows_path_to_wsl(grouped_mix.cover_image_path) if grouped_mix.cover_image_path else None
                        if custom_cover_path and os.path.exists(custom_cover_path):
                            logger.info(f"使用自定义封面图: {custom_cover_path}")
                            # 直接使用自定义封面添加到视频
                            cover_success = generator.add_cover_to_video(
                                video_path=final_result_path,
                                cover_image_path=custom_cover_path,
                                output_path=cover_video_output
                            )
                            if cover_success:
                                cover_image_path = custom_cover_path
                        else:
                            # 从视频生成封面
                            result = generator.process_video_with_cover(
                                video_path=final_result_path,
                                title=cover_title,
                                output_video_path=cover_video_output,
                                cover_image_path=cover_image_path
                            )
                            cover_success = result.get('success', False)
                            if result.get('cover_image_path'):
                                cover_image_path = result['cover_image_path']

                        if cover_success and os.path.exists(cover_video_output):
                            # 替换原视频
                            os.remove(final_result_path)
                            shutil.move(cover_video_output, final_result_path)
                            logger.info(f"✓ 封面添加成功: {final_result_path}")
                            logger.info(f"✓ 封面图片: {cover_image_path}")

                            # 更新数据库中的封面图片路径
                            try:
                                grouped_mix.cover_image_path = cover_image_path
                                db.commit()
                            except Exception as db_e:
                                logger.warning(f"更新封面图片路径失败: {db_e}")
                        else:
                            logger.warning("⚠️ 封面处理失败，继续使用原视频")
                            # 清理临时文件
                            if os.path.exists(cover_video_output):
                                os.remove(cover_video_output)

                    except Exception as cover_e:
                        logger.error(f"封面处理异常: {cover_e}")
                        import traceback
                        traceback.print_exc()
                        logger.warning("⚠️ 封面处理失败，继续使用原视频")

                # ✅ 特效处理 - 随机特效叠加 + 字幕特效
                effects_enabled = getattr(grouped_mix, 'effects_enabled', 'false') == 'true'
                camera_hit_enabled = getattr(grouped_mix, 'camera_hit_enabled', 'false') == 'true'
                subtitle_effect_enabled = getattr(grouped_mix, 'subtitle_effect_enabled', 'false') == 'true'

                # 任一特效启用时进入处理流程
                if effects_enabled or camera_hit_enabled or subtitle_effect_enabled:
                    logger.info("=" * 60)
                    logger.info("开始添加视频/字幕特效...")
                    effects_density = getattr(grouped_mix, 'effects_density', 'medium')
                    effects_seed = getattr(grouped_mix, 'effects_random_seed', None)
                    render_quality = getattr(grouped_mix, 'render_quality', 'high')
                    camera_hit_intensity = getattr(grouped_mix, 'camera_hit_intensity', 'high')
                    # 新增参数
                    trigger_mode = getattr(grouped_mix, 'trigger_mode', 'random')
                    atmosphere_filter = getattr(grouped_mix, 'atmosphere_filter', None)
                    # subtitle_effect_enabled 已在条件判断前获取
                    subtitle_effect_type = getattr(grouped_mix, 'subtitle_effect_type', 'outline')
                    logger.info(f"特效密度: {effects_density}")
                    logger.info(f"随机种子: {effects_seed or '随机'}")
                    logger.info(f"渲染质量: {render_quality}")
                    logger.info(f"镜头裂纹: {camera_hit_enabled}, 强度: {camera_hit_intensity}")
                    logger.info(f"触发模式: {trigger_mode}")
                    logger.info(f"氛围滤镜: {atmosphere_filter or '无'}")
                    logger.info(f"字幕特效: {subtitle_effect_enabled}, 类型: {subtitle_effect_type}")
                    logger.info("=" * 60)

                    try:
                        from video_effects_system import process_video_with_effects_and_transitions

                        effects_temp_output = final_result_path.replace('.mp4', '_with_effects.mp4')

                        # 解析随机种子
                        seed_value = None
                        if effects_seed:
                            try:
                                seed_value = int(effects_seed)
                            except ValueError:
                                pass

                        success, msg = process_video_with_effects_and_transitions(
                            video_path=final_result_path,
                            output_path=effects_temp_output,
                            transition_enabled=False,  # 转场已在混剪时处理
                            effects_enabled=effects_enabled,
                            effects_density=effects_density,
                            random_seed=seed_value,
                            camera_hit_enabled=camera_hit_enabled,
                            camera_hit_intensity=camera_hit_intensity,
                            render_quality=render_quality,
                            # 新增参数
                            trigger_mode=trigger_mode,
                            atmosphere_filter=atmosphere_filter,
                            subtitle_effect_enabled=subtitle_effect_enabled,
                            subtitle_effect_type=subtitle_effect_type
                        )

                        if success and os.path.exists(effects_temp_output):
                            # 比较文件大小以确认特效已应用
                            original_size = os.path.getsize(final_result_path) / (1024*1024)
                            effects_size = os.path.getsize(effects_temp_output) / (1024*1024)
                            logger.info(f"  原始文件大小: {original_size:.2f}MB")
                            logger.info(f"  特效文件大小: {effects_size:.2f}MB")

                            os.remove(final_result_path)
                            shutil.move(effects_temp_output, final_result_path)
                            logger.info(f"✅ 特效添加成功: {final_result_path}")
                            logger.info(f"  处理结果: {msg}")
                        else:
                            logger.warning(f"⚠️ 特效添加失败: {msg}，继续使用原视频")
                            if os.path.exists(effects_temp_output):
                                os.remove(effects_temp_output)

                    except ImportError as ie:
                        logger.warning(f"⚠️ 特效模块未安装: {ie}，跳过特效处理")
                    except Exception as effects_e:
                        logger.error(f"特效处理异常: {effects_e}")
                        import traceback
                        traceback.print_exc()
                        logger.warning("⚠️ 特效处理失败，继续使用原视频")

                # ✅ 清理临时工作文件和segment文件
                logger.info("开始清理临时文件...")
                try:
                    # 删除临时工作目录
                    if os.path.exists(task_work_dir):
                        shutil.rmtree(task_work_dir)
                        logger.info(f"✓ 已删除临时工作目录: {task_work_dir}")
                    
                    # 删除segment文件（已完成混剪，不再需要）
                    if os.path.exists(segment_dir):
                        shutil.rmtree(segment_dir)
                        logger.info(f"✓ 已删除segment文件目录: {segment_dir}")
                    
                    # 清理空的父目录
                    parent_dir = os.path.dirname(segment_dir)
                    if os.path.exists(parent_dir) and not os.listdir(parent_dir):
                        os.rmdir(parent_dir)
                        logger.info(f"✓ 已删除空目录: {parent_dir}")
                        
                except Exception as e:
                    logger.warning(f"清理临时文件失败: {e}")
                
                # 检查是否需要使用网感效果处理
                wanggan_success = False  # 标记网感效果是否成功
                wanggan_error_msg = None  # 网感失败原因
                wanggan_method = None  # 使用的处理方式 (kaipai/local)

                if grouped_mix.use_kaipai == 'true' and grouped_mix.kaipai_recipe_id:
                    logger.info("=" * 60)
                    logger.info("开始网感效果处理（智能路由）...")
                    logger.info(f"开拍模板ID: {grouped_mix.kaipai_recipe_id}")
                    logger.info("=" * 60)

                    try:
                        # 使用智能路由处理器
                        from wanggan_processor import process_wanggan_effect

                        # 准备输出路径
                        wanggan_output_dir = os.path.join(get_result_dir(), "grouped_mix", grouped_mix_uuid)
                        os.makedirs(wanggan_output_dir, exist_ok=True)
                        wanggan_output_path = os.path.join(wanggan_output_dir, "final_output.mp4")

                        # 获取标题文本（用于本地渲染或开拍备用文本）
                        title_text = grouped_mix.cover_title or grouped_mix.name

                        # 调用智能路由处理
                        # 策略: kaipai_first - 优先使用开拍，失败自动降级到本地渲染
                        wanggan_success, wanggan_final_path, wanggan_msg = process_wanggan_effect(
                            video_path=final_result_path,
                            output_path=wanggan_output_path,
                            db=db,
                            grouped_mix_uuid=grouped_mix_uuid,
                            recipe_id=grouped_mix.kaipai_recipe_id,
                            title_text=title_text,
                            strategy="kaipai_first"  # 开拍优先，失败降级本地
                        )

                        if wanggan_success:
                            # 网感处理成功（可能是开拍或本地降级）
                            if "[本地降级]" in wanggan_msg or "[本地]" in wanggan_msg:
                                wanggan_method = "local"
                            else:
                                wanggan_method = "kaipai"

                            # 更新最终输出路径
                            if os.path.exists(wanggan_final_path):
                                final_result_path = wanggan_final_path
                                logger.info(f"✓ 网感效果处理成功 ({wanggan_method})")
                                logger.info(f"✓ 输出: {wanggan_final_path}")
                            else:
                                wanggan_success = False
                                wanggan_error_msg = "网感输出文件不存在"
                        else:
                            wanggan_error_msg = wanggan_msg
                            logger.warning(f"✗ 网感效果处理失败: {wanggan_error_msg}")

                    except Exception as e:
                        wanggan_error_msg = str(e)
                        logger.error(f"网感效果处理异常: {e}")
                        logger.exception("详细错误信息:")

                    # 网感处理失败的处理
                    if not wanggan_success:
                        logger.error(f"✗ 网感效果处理失败，使用原始混剪视频")
                        logger.error(f"✗ 失败原因: {wanggan_error_msg}")

                # ✅ BGM背景音乐处理 - 在开拍渲染之后添加BGM，确保BGM不会被开拍覆盖
                if grouped_mix.bgm_enabled == 'true':
                    logger.info("=" * 60)
                    logger.info("开始添加背景音乐...")
                    logger.info(f"BGM文件: {grouped_mix.bgm_path or '随机选择'}")
                    logger.info(f"BGM音量: {grouped_mix.bgm_volume}")
                    logger.info(f"淡入时长: {grouped_mix.bgm_fade_in}秒")
                    logger.info(f"淡出时长: {grouped_mix.bgm_fade_out}秒")
                    logger.info(f"智能闪避: {grouped_mix.bgm_smart_duck}")
                    logger.info("=" * 60)

                    try:
                        # 创建临时输出文件路径
                        bgm_temp_output = final_result_path.replace('.mp4', '_with_bgm.mp4')

                        # 获取BGM处理器
                        bgm_processor = get_bgm_processor()

                        # 解析参数
                        bgm_volume = float(grouped_mix.bgm_volume) if grouped_mix.bgm_volume else 0.20
                        fade_in = float(grouped_mix.bgm_fade_in) if grouped_mix.bgm_fade_in else 1.5
                        fade_out = float(grouped_mix.bgm_fade_out) if grouped_mix.bgm_fade_out else 2.5
                        smart_duck = grouped_mix.bgm_smart_duck == 'true'

                        # 转换BGM路径（Windows -> WSL）
                        bgm_file_path = convert_windows_path_to_wsl(grouped_mix.bgm_path) if grouped_mix.bgm_path else None

                        # 添加BGM
                        if smart_duck and bgm_file_path:
                            success, msg = bgm_processor.add_background_music_smart_duck(
                                video_path=final_result_path,
                                output_path=bgm_temp_output,
                                bgm_path=bgm_file_path,
                                bgm_volume=bgm_volume
                            )
                        else:
                            success, msg = bgm_processor.add_background_music(
                                video_path=final_result_path,
                                output_path=bgm_temp_output,
                                bgm_path=bgm_file_path,
                                bgm_volume=bgm_volume,
                                fade_in=fade_in,
                                fade_out=fade_out
                            )

                        if success and os.path.exists(bgm_temp_output):
                            # 替换原文件
                            os.remove(final_result_path)
                            shutil.move(bgm_temp_output, final_result_path)
                            logger.info(f"✓ 背景音乐添加成功: {final_result_path}")
                        else:
                            logger.warning(f"⚠️ 背景音乐添加失败: {msg}，继续使用原视频")
                            # 清理临时文件
                            if os.path.exists(bgm_temp_output):
                                os.remove(bgm_temp_output)

                    except Exception as bgm_e:
                        logger.error(f"BGM处理异常: {bgm_e}")
                        import traceback
                        traceback.print_exc()
                        logger.warning("⚠️ BGM处理失败，继续使用原视频")

                # 更新状态为完成
                # 如果设置了use_kaipai但网感处理失败，在error_reason中记录
                if grouped_mix.use_kaipai == 'true' and grouped_mix.kaipai_recipe_id and not wanggan_success:
                    wanggan_fail_note = f"[网感效果渲染失败: {wanggan_error_msg}] - 已使用原始混剪视频"
                    update_grouped_mix_video_status(db, grouped_mix_uuid, 'completed',
                                                    output_file_path=final_result_path,
                                                    error_reason=wanggan_fail_note)
                    logger.warning(f"⚠️ 任务已完成，但网感效果渲染失败: {wanggan_error_msg}")
                else:
                    update_grouped_mix_video_status(db, grouped_mix_uuid, 'completed', output_file_path=final_result_path)
                    if wanggan_success:
                        method_desc = "开拍" if wanggan_method == "kaipai" else "本地渲染"
                        logger.info(f"✓ 网感效果渲染成功 (使用{method_desc})")

                logger.info("=" * 60)
                logger.info(f"✓ 分组混剪合成完成: {grouped_mix_uuid}")
                logger.info(f"✓ 输出文件: {final_result_path}")
                if grouped_mix.use_kaipai == 'true':
                    if wanggan_success:
                        method_desc = "开拍API" if wanggan_method == "kaipai" else "本地渲染"
                        logger.info(f"✓ 网感效果: 已渲染 ({method_desc})")
                    else:
                        logger.info(f"✓ 网感效果: 未渲染(失败)")
                logger.info("✓ 临时文件已清理")
                logger.info("=" * 60)
            else:
                update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason="最终输出文件未生成")

        except Exception as e:
            logger.error(f"拼接最终视频失败: {str(e)}")
            update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason=f"视频拼接失败: {str(e)}")

    except Exception as e:
        logger.error(f"处理分组混剪任务异常: {str(e)}", exc_info=True)
        
        # ✅ 异常情况下也要清理临时文件和segment文件
        try:
            if 'task_work_dir' in locals() and os.path.exists(task_work_dir):
                logger.info("异常情况下清理临时工作文件...")
                shutil.rmtree(task_work_dir)
                logger.info(f"✓ 已清理异常工作目录: {task_work_dir}")
            
            # 清理segment文件
            if 'segment_dir' in locals() and os.path.exists(segment_dir):
                shutil.rmtree(segment_dir)
                logger.info(f"✓ 已清理segment文件目录: {segment_dir}")
                
                # 清理空的父目录
                parent_dir = os.path.dirname(segment_dir)
                if os.path.exists(parent_dir) and not os.listdir(parent_dir):
                    os.rmdir(parent_dir)
                    logger.info(f"✓ 已删除空目录: {parent_dir}")
        except Exception as cleanup_error:
            logger.warning(f"异常清理失败: {cleanup_error}")
        
        if db:
            try:
                update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason=f"处理异常: {str(e)}")
            except Exception as update_error:
                logger.error(f"更新失败状态时发生错误: {update_error}")
    finally:
        if db:
            db.close()

