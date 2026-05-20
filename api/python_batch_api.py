"""
Python批量处理API模块
用于批量扫描本地文件夹并创建分组任务和分组混剪
"""

import os
import uuid
import random
import threading
import configparser
from datetime import datetime
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks, Body
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from database import (
    get_db_session, User, BatchProcess, Material,
    create_group, get_group_by_uuid, get_or_create_group,
    create_grouped_task, get_grouped_task_by_uuid,
    create_grouped_material, create_material,
    create_grouped_mix_video,
    get_active_wanggan_templates,
    get_kaipai_recipes,
    create_batch_process, update_batch_process, get_batch_processes_by_user,
    get_batch_process_by_id, delete_batch_process
)
from auth import require_login
from grouped_task_processor import get_grouped_task_processor

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api/python_batch", tags=["Python批量处理"])

def get_default_kaipai_template():
    """从配置文件获取默认开拍模板"""
    try:
        config = configparser.ConfigParser()
        config.read('config/config.ini', encoding='utf-8')

        if config.has_section('KAIPAI'):
            recipe_id = config.get('KAIPAI', 'default_recipe_id', fallback='').strip()
            recipe_name = config.get('KAIPAI', 'default_recipe_name', fallback='').strip()

            if recipe_id and recipe_id != '0':
                return {
                    'recipe_id': recipe_id,
                    'recipe_name': recipe_name or '默认模板'
                }
    except Exception as e:
        logger.error(f"读取默认开拍模板配置失败: {e}")

    return None

def set_default_kaipai_template(recipe_id: str, recipe_name: str):
    """设置默认开拍模板到配置文件"""
    try:
        config = configparser.ConfigParser()
        config.read('config/config.ini', encoding='utf-8')

        if not config.has_section('KAIPAI'):
            config.add_section('KAIPAI')

        config.set('KAIPAI', 'default_recipe_id', str(recipe_id))
        config.set('KAIPAI', 'default_recipe_name', recipe_name)

        with open('config/config.ini', 'w') as f:
            config.write(f)

        return True
    except Exception as e:
        logger.error(f"保存默认开拍模板配置失败: {e}")
        return False

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

# 批次状态存储（内存中，用于实时更新）
batch_status_store: Dict[str, Dict[str, Any]] = {}

class ScanRequest(BaseModel):
    materials_path: str = Field(..., description="素材文件夹路径，支持Windows格式（如 E:\\shipin\\sucai 或 E:/shipin/sucai），系统会自动转换")
    articles_path: str = Field(..., description="文案文件夹路径，支持Windows格式（如 E:\\wenan 或 E:/wenan），系统会自动转换")

class BatchProcessRequest(BaseModel):
    material_folder_paths: List[str] = Field(..., description="素材文件夹路径列表，支持Windows格式（如 E:\\shipin\\sucai），系统会自动转换")
    articles_path: str = Field(..., description="文案文件夹路径，支持Windows格式（如 E:\\wenan），系统会自动转换")
    group_uuid: Optional[str] = Field(None, description="目标数字人分组UUID（选择分组模式）")
    digital_human_folder_path: Optional[str] = Field(None, description="本地数字人文件夹路径（选择本地文件夹模式）")
    digital_human_count: int = Field(1, description="数字人数量")
    digital_human_order: str = Field("random", description="出镜顺序")
    voice_model_uuid: Optional[str] = Field(None, description="声音模型UUID")
    material_ratio: str = Field("0.5", description="素材占用比例")
    material_order: str = Field("random", description="素材合成顺序")
    material_assignment: str = Field("all", description="素材分配方式: random-随机选一个, all-全部使用")
    # BGM背景音乐配置
    bgm_enabled: str = Field("false", description="是否启用BGM: true/false")
    bgm_path: Optional[str] = Field(None, description="BGM文件路径，支持Windows格式（如 E:/music/bgm.mp3），系统会自动转换，留空则随机选择")
    bgm_volume: str = Field("0.20", description="BGM音量(0-1)")
    bgm_fade_in: str = Field("1.5", description="淡入时长(秒)")
    bgm_fade_out: str = Field("2.5", description="淡出时长(秒)")
    bgm_smart_duck: str = Field("false", description="智能闪避: true/false")
    # 随机封面配置
    cover_enabled: str = Field("false", description="是否启用随机封面: true/false")
    cover_duration: str = Field("2.0", description="封面时长(秒)")
    cover_position: str = Field("center", description="文字位置: top/center/bottom")
    # 转场效果配置
    transition_enabled: str = Field("false", description="是否启用转场: true/false")
    transition_type: str = Field("fade", description="转场类型: fade/dissolve/wipe/slide等")
    transition_duration: str = Field("0.5", description="转场时长(秒)")
    digital_material_transition: str = Field("true", description="数字人↔素材切换添加转场: true/false")
    material_material_transition: str = Field("true", description="素材↔素材切换添加转场: true/false")
    # 随机特效配置
    effects_enabled: str = Field("false", description="是否启用随机特效: true/false")
    effects_density: str = Field("medium", description="特效密度: low/medium/high")
    effects_random_seed: Optional[str] = Field(None, description="随机种子(可选)")
    render_quality: str = Field("high", description="渲染质量: fast/balanced/high/ultra")
    # 镜头裂纹特效配置
    camera_hit_enabled: str = Field("false", description="是否启用镜头裂纹: true/false")
    camera_hit_intensity: str = Field("high", description="裂纹强度: low/medium/high")

def is_running_in_wsl() -> bool:
    """检测当前是否在WSL环境中运行"""
    try:
        with open('/proc/version', 'r') as f:
            content = f.read().lower()
            return 'microsoft' in content or 'wsl' in content
    except:
        return False

def normalize_path(path: str) -> str:
    r"""
    标准化路径格式（支持Windows/WSL双向转换）
    - 自动检测运行环境
    - 在WSL环境中: Windows路径 (E:\xxx) -> WSL路径 (/mnt/e/xxx)
    - 在Windows环境中: WSL路径 (/mnt/d/xxx) -> Windows路径 (D:/xxx)
    """
    import re

    if not path:
        return path

    path = path.strip()

    # 已是WSL路径格式
    if path.startswith('/mnt/'):
        if is_running_in_wsl():
            # 在WSL中，保持WSL路径
            return path
        else:
            # 在Windows中，转换为Windows路径
            parts = path.split('/')
            if len(parts) >= 3:
                drive_letter = parts[2].upper()
                rest_path = '/'.join(parts[3:])
                return f"{drive_letter}:/{rest_path}"
            return path

    # 检测Windows路径格式 (E:\xxx 或 E:/xxx)
    match = re.match(r'^([A-Za-z]):[/\\](.*)', path)
    if match:
        drive_letter = match.group(1).lower()
        rest_path = match.group(2).replace('\\', '/')
        if is_running_in_wsl():
            # 在WSL中，转换为WSL路径
            wsl_path = f"/mnt/{drive_letter}/{rest_path}"
            logger.info(f"路径转换(Windows->WSL): {path} -> {wsl_path}")
            return wsl_path
        else:
            # 在Windows中，统一使用正斜杠
            return f"{drive_letter.upper()}:/{rest_path}"

    # 其他路径，统一使用正斜杠
    return path.replace('\\', '/')

def scan_folder(folder_path: str) -> Dict[str, Any]:
    """扫描文件夹结构"""
    local_path = normalize_path(folder_path)

    if not os.path.exists(local_path):
        raise ValueError(f"路径不存在: {folder_path}")

    if not os.path.isdir(local_path):
        raise ValueError(f"不是有效的文件夹: {folder_path}")

    result = {
        'path': folder_path,
        'local_path': local_path,
        'wsl_path': local_path,  # 兼容WSL路径访问
        'subfolders': [],
        'files': []
    }

    for item in os.listdir(local_path):
        item_path = os.path.join(local_path, item)
        if os.path.isdir(item_path):
            # 统计子文件夹中的文件数量
            file_count = 0
            for root, dirs, files in os.walk(item_path):
                file_count += len([f for f in files if not f.startswith('.')])
            result['subfolders'].append({
                'name': item,
                'path': item_path,
                'file_count': file_count
            })
        elif item.endswith('.txt') and not item.startswith('.'):
            # 统计txt文件行数
            try:
                with open(item_path, 'r', encoding='utf-8') as f:
                    lines = [line.strip() for line in f if line.strip()]
                result['files'].append({
                    'name': item,
                    'path': item_path,
                    'line_count': len(lines)
                })
            except Exception as e:
                logger.warning(f"无法读取文件 {item}: {e}")

    return result

def import_materials_from_folder(
    db: Session,
    user_id: int,
    group_uuid: str,
    folder_path: str
) -> Dict[str, Any]:
    """
    从文件夹导入视频素材到指定分组

    Args:
        db: 数据库会话
        user_id: 用户ID
        group_uuid: 素材分组UUID
        folder_path: WSL路径格式的文件夹路径

    Returns:
        导入结果统计
    """
    result = {
        'imported': 0,
        'skipped': 0,
        'errors': []
    }

    video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.MP4', '.AVI', '.MOV', '.MKV']

    if not os.path.exists(folder_path):
        result['errors'].append(f"文件夹不存在: {folder_path}")
        return result

    # 获取已存在的素材路径，避免重复导入
    existing_materials = db.query(Material.file_path).filter(
        Material.user_id == user_id
    ).all()
    existing_paths = set(m.file_path for m in existing_materials)

    # 扫描文件夹中的所有视频文件
    order_index = 0
    for root, dirs, files in os.walk(folder_path):
        for file_name in sorted(files):
            # 检查是否为视频文件
            ext = os.path.splitext(file_name)[1]
            if ext not in video_extensions:
                continue

            file_path = os.path.join(root, file_name)

            # 检查是否已存在
            if file_path in existing_paths:
                result['skipped'] += 1
                continue

            try:
                # 获取文件大小
                file_size = os.path.getsize(file_path)

                # 确定文件类型
                file_type = 'video'

                # 创建素材记录
                material = create_material(
                    db,
                    user_id,
                    file_name,
                    file_path,
                    file_size,
                    file_type
                )

                # 创建素材与分组的关联
                create_grouped_material(
                    db,
                    group_uuid,
                    material.material_uuid,
                    order_index
                )

                order_index += 1
                result['imported'] += 1

            except Exception as e:
                result['errors'].append(f"导入失败 {file_name}: {str(e)}")

    return result

@router.post("/scan")
async def scan_folders_api(
    request: ScanRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """扫描文件夹获取结构信息"""
    try:
        # 扫描素材文件夹
        materials_info = scan_folder(request.materials_path)

        # 扫描文案文件夹
        articles_info = scan_folder(request.articles_path)

        return {
            "code": 200,
            "msg": "扫描成功",
            "data": {
                "material_folders": materials_info['subfolders'],
                "article_files": articles_info['files'],
                "materials_wsl_path": materials_info['wsl_path'],
                "articles_wsl_path": articles_info['wsl_path']
            }
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"扫描文件夹失败: {e}")
        raise HTTPException(status_code=500, detail=f"扫描失败: {str(e)}")

def process_batch_async(
    batch_id: str,
    user_id: int,
    material_folder_paths: List[str],
    articles_path: str,
    group_uuid: Optional[str],
    digital_human_count: int,
    digital_human_order: str,
    voice_model_uuid: Optional[str],
    digital_human_folder_path: Optional[str],
    material_ratio: str,
    material_order: str,
    material_assignment: str,
    bgm_enabled: str = 'false',
    bgm_path: Optional[str] = None,
    bgm_volume: str = '0.20',
    bgm_fade_in: str = '1.5',
    bgm_fade_out: str = '2.5',
    bgm_smart_duck: str = 'false',
    cover_enabled: str = 'false',
    cover_duration: str = '2.0',
    cover_position: str = 'center',
    # 转场效果配置
    transition_enabled: str = 'false',
    transition_type: str = 'fade',
    transition_duration: str = '0.5',
    digital_material_transition: str = 'true',
    material_material_transition: str = 'true',
    # 随机特效配置
    effects_enabled: str = 'false',
    effects_density: str = 'medium',
    effects_random_seed: Optional[str] = None,
    render_quality: str = 'high',
    # 镜头裂纹特效配置
    camera_hit_enabled: str = 'false',
    camera_hit_intensity: str = 'high'
):
    """异步执行批量处理（使用本地文件夹路径，不入库）"""
    from database import get_db_session

    db = get_db_session()
    try:
        status_info = batch_status_store[batch_id]
        status_info['status'] = 'processing'
        status_info['current_step'] = '正在验证素材文件夹...'
        add_batch_log(batch_id, '开始处理批次')

        # 更新数据库状态
        update_batch_process(db, batch_id, status='processing', current_step='正在验证素材文件夹...')

        # 验证素材文件夹路径（Windows本地环境）
        valid_material_folders = []
        for folder_path in material_folder_paths:
            local_path = normalize_path(folder_path)
            if os.path.isdir(local_path):
                # 统计视频文件数量
                video_count = 0
                video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.MP4', '.AVI', '.MOV', '.MKV']
                for file_name in os.listdir(local_path):
                    ext = os.path.splitext(file_name)[1]
                    if ext in video_extensions:
                        video_count += 1

                folder_name = os.path.basename(local_path.rstrip('/'))
                valid_material_folders.append({
                    'name': folder_name,
                    'path': local_path,  # 使用标准化后的本地路径
                    'local_path': local_path,
                    'video_count': video_count
                })
                add_batch_log(batch_id, f'✓ 素材文件夹有效: {folder_name} ({video_count} 个视频)')
            else:
                add_batch_log(batch_id, f'✗ 素材文件夹无效或不存在: {folder_path}', 'warning')

        if not valid_material_folders:
            raise Exception("没有有效的素材文件夹")

        # 扫描文案文件夹
        status_info['current_step'] = '正在扫描文案文件夹...'
        articles_info = scan_folder(articles_path)
        article_files = articles_info['files']

        if not article_files:
            raise Exception("文案文件夹中没有找到 .txt 文件")

        # 计算总步骤数
        if material_assignment == 'all':
            total_mix_count = len(article_files) * len(valid_material_folders)
        else:
            total_mix_count = len(article_files)

        total_steps = len(article_files) + total_mix_count
        current_step = 0

        add_batch_log(batch_id, f'扫描完成: {len(valid_material_folders)} 个素材文件夹, {len(article_files)} 个文案文件')
        add_batch_log(batch_id, f'素材分配方式: {"全部使用" if material_assignment == "all" else "随机选择"}')

        # 更新状态（不再创建素材分组）
        status_info['material_groups_created'] = len(valid_material_folders)

        # 2. 获取可用的开拍模板（用于网感效果）
        kaipai_templates = get_kaipai_recipes(db, limit=100)
        default_kaipai_template = get_default_kaipai_template()  # 获取默认模板配置

        if not kaipai_templates:
            if default_kaipai_template:
                add_batch_log(batch_id, f'数据库中没有同步的开拍模板，将使用默认模板: {default_kaipai_template["recipe_name"]}')
            else:
                add_batch_log(batch_id, '警告: 没有可用的开拍模板，将不使用网感效果。请先在网感设置中同步开拍模板或设置默认模板。', 'warning')
        else:
            add_batch_log(batch_id, f'获取到 {len(kaipai_templates)} 个开拍模板')

        # 3. 创建分组任务
        status_info['current_step'] = '正在创建分组任务...'
        task_uuids = []

        for article in article_files:
            try:
                # 读取文案内容
                with open(article['path'], 'r', encoding='utf-8') as f:
                    content = f.read()

                # 生成任务名称：时间戳 + 文件名
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                task_name = f"{timestamp}_{article['name'].replace('.txt', '')}"

                # 创建分组任务
                task = create_grouped_task(
                    db,
                    user_id,
                    task_name,
                    group_uuid,
                    voice_model_uuid,
                    content,
                    digital_human_count,
                    digital_human_order,
                    None,  # custom_order
                    digital_human_folder_path=digital_human_folder_path
                )

                # 封面标题使用文案文件名（不含扩展名）
                cover_title_text = article['name'].replace('.txt', '')

                task_uuids.append({
                    'grouped_task_uuid': task.grouped_task_uuid,
                    'name': task_name,
                    'cover_title': cover_title_text
                })

                status_info['tasks_created'] += 1
                current_step += 1
                status_info['progress'] = int(current_step / total_steps * 100)
                add_batch_log(batch_id, f'创建分组任务: {task_name}')
            except Exception as e:
                logger.error(f"创建分组任务失败: {e}")
                add_batch_log(batch_id, f'创建分组任务失败: {article["name"]} - {str(e)}', 'error')

        # 4. 创建分组混剪（使用本地文件夹路径）
        status_info['current_step'] = '正在创建分组混剪...'

        for task_info in task_uuids:
            # 根据分配方式确定要使用的素材文件夹
            if material_assignment == 'all':
                # 全部使用：为每个任务创建多个混剪，每个素材文件夹一个
                folders_to_use = valid_material_folders
            else:
                # 随机选择：只选一个素材文件夹
                folders_to_use = [random.choice(valid_material_folders)]

            for material_folder in folders_to_use:
                # 为每个混剪随机选择开拍模板（用于网感效果）
                use_kaipai = 'false'
                kaipai_recipe_id = None
                if kaipai_templates:
                    # 优先使用数据库中的模板（随机选择）
                    selected_template = random.choice(kaipai_templates)
                    use_kaipai = 'true'
                    kaipai_recipe_id = selected_template.recipe_id
                elif default_kaipai_template:
                    # 没有数据库模板时，使用默认模板
                    use_kaipai = 'true'
                    kaipai_recipe_id = default_kaipai_template['recipe_id']

                try:
                    mix_name = f'{task_info["name"]}_mix_{material_folder["name"]}'

                    # 使用 material_folder_path 而不是 material_group_uuid
                    mix_video = create_grouped_mix_video(
                        db,
                        user_id,
                        mix_name,
                        task_info['grouped_task_uuid'],
                        None,  # material_group_uuid (不再使用)
                        material_order,
                        None,  # custom_material_order
                        material_ratio,
                        None,  # wanggan_template (旧字段，不再使用)
                        use_kaipai,
                        kaipai_recipe_id,
                        material_folder['path'],  # 使用本地文件夹路径
                        bgm_enabled,
                        bgm_path,
                        bgm_volume,
                        bgm_fade_in,
                        bgm_fade_out,
                        bgm_smart_duck,
                        # 随机封面配置
                        cover_enabled,
                        task_info['cover_title'] if cover_enabled == 'true' else None,
                        cover_position,
                        cover_duration,
                        # 转场效果配置
                        transition_enabled,
                        transition_type,
                        transition_duration,
                        digital_material_transition,
                        material_material_transition,
                        # 随机特效配置
                        effects_enabled,
                        effects_density,
                        effects_random_seed,
                        render_quality,
                        # 镜头裂纹特效配置
                        camera_hit_enabled,
                        camera_hit_intensity
                    )

                    status_info['mix_videos_created'] += 1
                    current_step += 1
                    status_info['progress'] = int(current_step / total_steps * 100)
                    add_batch_log(batch_id, f'创建分组混剪: {mix_name} (素材: {material_folder["name"]})')
                except Exception as e:
                    logger.error(f"创建分组混剪失败: {e}")
                    add_batch_log(batch_id, f'创建分组混剪失败 - {str(e)}', 'error')

        # 5. 自动触发分组任务合成（渲染）
        status_info['current_step'] = '正在启动自动渲染...'
        add_batch_log(batch_id, f'开始自动渲染 {len(task_uuids)} 个分组任务')

        synthesis_started = 0
        try:
            task_processor = get_grouped_task_processor()

            for task_info in task_uuids:
                try:
                    task_uuid = task_info['grouped_task_uuid']
                    task_name = task_info['name']

                    # 启动后台合成任务
                    task_processor.start_background_processing(task_uuid)
                    synthesis_started += 1

                    add_batch_log(batch_id, f'已启动渲染: {task_name}')
                    logger.info(f"Python批量处理: 已启动任务 {task_uuid} 的渲染")

                except Exception as e:
                    logger.error(f"启动任务渲染失败 {task_info['name']}: {e}")
                    add_batch_log(batch_id, f'启动渲染失败: {task_info["name"]} - {str(e)}', 'error')

            add_batch_log(batch_id, f'已启动 {synthesis_started}/{len(task_uuids)} 个任务的渲染', 'success')

        except Exception as e:
            logger.error(f"自动渲染启动失败: {e}")
            add_batch_log(batch_id, f'自动渲染启动失败: {str(e)}', 'error')

        # 完成
        status_info['status'] = 'completed'
        status_info['progress'] = 100
        status_info['current_step'] = '处理完成（渲染已在后台运行）'
        status_info['completed_at'] = datetime.now().isoformat()
        status_info['synthesis_started'] = synthesis_started
        add_batch_log(batch_id, f'批次处理完成: {status_info["tasks_created"]}个任务, {status_info["mix_videos_created"]}个混剪, {synthesis_started}个任务已开始渲染', 'success')

        # 更新数据库
        update_batch_process(
            db, batch_id,
            status='completed',
            progress=100,
            current_step='处理完成（渲染已在后台运行）',
            tasks_created=status_info['tasks_created'],
            mix_videos_created=status_info['mix_videos_created'],
            material_groups_created=status_info['material_groups_created'],
            synthesis_started=synthesis_started
        )

    except Exception as e:
        logger.error(f"批量处理失败: {e}")
        status_info['status'] = 'failed'
        status_info['error'] = str(e)
        status_info['current_step'] = '处理失败'
        add_batch_log(batch_id, f'批次处理失败: {str(e)}', 'error')

        # 更新数据库
        update_batch_process(db, batch_id, status='failed', error=str(e), current_step='处理失败')
    finally:
        db.close()

def add_batch_log(batch_id: str, message: str, level: str = 'info'):
    """添加批次日志"""
    if batch_id in batch_status_store:
        log_id = str(uuid.uuid4())[:8]
        batch_status_store[batch_id]['logs'].append({
            'id': log_id,
            'message': message,
            'level': level,
            'timestamp': datetime.now().isoformat()
        })

@router.post("/process")
async def start_batch_processing(
    request: BatchProcessRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """开始批量处理"""
    try:
        # 规范化空字符串
        if request.group_uuid and isinstance(request.group_uuid, str) and not request.group_uuid.strip():
            request.group_uuid = None
        if request.digital_human_folder_path and isinstance(request.digital_human_folder_path, str) and not request.digital_human_folder_path.strip():
            request.digital_human_folder_path = None

        # 验证数字人来源
        if not request.group_uuid and not request.digital_human_folder_path:
            raise HTTPException(status_code=400, detail="请选择数字人分组或指定本地数字人文件夹路径")

        # 验证分组存在（如果使用分组模式）
        if request.group_uuid:
            group = get_group_by_uuid(db, request.group_uuid)
            if not group:
                raise HTTPException(status_code=404, detail="分组不存在")
            # 权限检查
            if not current_user.is_admin() and group.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="无权限使用此分组")

        # 创建批次ID
        batch_id = str(uuid.uuid4())

        # 初始化状态（内存）
        batch_status_store[batch_id] = {
            'batch_id': batch_id,
            'user_id': current_user.id,
            'status': 'pending',
            'material_folder_paths': request.material_folder_paths,
            'articles_path': request.articles_path,
            'digital_human_folder_path': request.digital_human_folder_path,
            'material_assignment': request.material_assignment,
            'progress': 0,
            'material_groups_created': 0,
            'tasks_created': 0,
            'mix_videos_created': 0,
            'current_step': '等待处理...',
            'error': None,
            'logs': [],
            'created_at': datetime.now().isoformat(),
            'completed_at': None
        }

        # 保存到数据库（materials_path 存储为 JSON 格式的路径列表）
        import json
        materials_path_json = json.dumps(request.material_folder_paths, ensure_ascii=False)
        create_batch_process(
            db,
            batch_id=batch_id,
            user_id=current_user.id,
            materials_path=materials_path_json,
            articles_path=request.articles_path,
            group_uuid=request.group_uuid,
            digital_human_count=request.digital_human_count,
            digital_human_order=request.digital_human_order,
            voice_model_uuid=request.voice_model_uuid,
            material_ratio=request.material_ratio,
            material_order=request.material_order
        )

        # 在后台线程中执行处理
        # 标准化BGM路径（如果有的话）
        bgm_local_path = None
        if request.bgm_path:
            bgm_local_path = normalize_path(request.bgm_path)

        # 标准化数字人文件夹路径
        dh_folder_path = None
        if request.digital_human_folder_path:
            dh_folder_path = normalize_path(request.digital_human_folder_path)

        thread = threading.Thread(
            target=process_batch_async,
            args=(
                batch_id,
                current_user.id,
                request.material_folder_paths,
                request.articles_path,
                request.group_uuid,
                request.digital_human_count,
                request.digital_human_order,
                request.voice_model_uuid,
                dh_folder_path,
                request.material_ratio,
                request.material_order,
                request.material_assignment,
                request.bgm_enabled,
                bgm_local_path,
                request.bgm_volume,
                request.bgm_fade_in,
                request.bgm_fade_out,
                request.bgm_smart_duck,
                # 随机封面配置
                request.cover_enabled,
                request.cover_duration,
                request.cover_position,
                # 转场效果配置
                request.transition_enabled,
                request.transition_type,
                request.transition_duration,
                request.digital_material_transition,
                request.material_material_transition,
                # 随机特效配置
                request.effects_enabled,
                request.effects_density,
                request.effects_random_seed,
                request.render_quality,
                # 镜头裂纹特效配置
                request.camera_hit_enabled,
                request.camera_hit_intensity
            )
        )
        thread.daemon = True
        thread.start()

        return {
            "code": 200,
            "msg": "批量处理已启动",
            "data": {
                "batch_id": batch_id
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启动批量处理失败: {e}")
        raise HTTPException(status_code=500, detail=f"启动失败: {str(e)}")

@router.get("/status/{batch_id}")
async def get_batch_status(
    batch_id: str,
    current_user: User = Depends(require_login)
):
    """获取批次处理状态"""
    if batch_id not in batch_status_store:
        raise HTTPException(status_code=404, detail="批次不存在")

    status_info = batch_status_store[batch_id]

    # 权限检查
    if not current_user.is_admin() and status_info['user_id'] != current_user.id:
        raise HTTPException(status_code=403, detail="无权限查看此批次")

    return {
        "code": 200,
        "msg": "success",
        "data": status_info
    }

@router.get("/history")
async def get_batch_history(
    all: Optional[str] = None,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """获取批量处理历史记录"""
    # 管理员可以查看所有记录
    show_all = all == 'true' and current_user.is_admin()

    # 从数据库获取历史记录
    if show_all:
        from database import get_all_batch_processes
        batch_records = get_all_batch_processes(db)
    else:
        batch_records = get_batch_processes_by_user(db, current_user.id)

    history = []
    for record in batch_records:
        item = {
            'batch_id': record.batch_id,
            'materials_path': record.materials_path,
            'articles_path': record.articles_path,
            'status': record.status,
            'tasks_created': record.tasks_created or 0,
            'mix_videos_created': record.mix_videos_created or 0,
            'synthesis_started': record.synthesis_started or 0,
            'created_at': record.created_time.isoformat() if record.created_time else None
        }
        # 管理员视图显示用户名
        if show_all and hasattr(record, 'owner') and record.owner:
            item['owner_name'] = record.owner.nickname or record.owner.username
        history.append(item)

    return {
        "code": 200,
        "msg": "success",
        "data": history
    }

# 默认开拍模板管理API
class DefaultKaipaiTemplateRequest(BaseModel):
    recipe_id: str = Field(..., description="开拍模板ID")
    recipe_name: str = Field(..., description="开拍模板名称")

@router.get("/default_kaipai_template")
async def get_default_kaipai_template_api(
    current_user: User = Depends(require_login)
):
    """获取默认开拍模板配置"""
    template = get_default_kaipai_template()
    return {
        "code": 200,
        "msg": "success",
        "data": template
    }

@router.post("/default_kaipai_template")
async def set_default_kaipai_template_api(
    request: DefaultKaipaiTemplateRequest,
    current_user: User = Depends(require_login)
):
    """设置默认开拍模板"""
    if not current_user.is_admin():
        raise HTTPException(status_code=403, detail="只有管理员可以设置默认模板")

    success = set_default_kaipai_template(request.recipe_id, request.recipe_name)

    if success:
        return {
            "code": 200,
            "msg": "默认模板设置成功",
            "data": {
                "recipe_id": request.recipe_id,
                "recipe_name": request.recipe_name
            }
        }
    else:
        raise HTTPException(status_code=500, detail="保存默认模板失败")

@router.delete("/default_kaipai_template")
async def clear_default_kaipai_template_api(
    current_user: User = Depends(require_login)
):
    """清除默认开拍模板"""
    if not current_user.is_admin():
        raise HTTPException(status_code=403, detail="只有管理员可以清除默认模板")

    success = set_default_kaipai_template('', '')

    if success:
        return {
            "code": 200,
            "msg": "默认模板已清除"
        }
    else:
        raise HTTPException(status_code=500, detail="清除默认模板失败")


@router.post("/batch_delete")
async def batch_delete_batch_processes(
    batch_ids: List[str] = Body(..., embed=True),
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """
    批量删除Python批量处理历史记录

    Args:
        batch_ids: 要删除的批次ID列表
        current_user: 当前登录用户
        db: 数据库会话

    Returns:
        删除结果统计
    """
    try:
        # 参数验证
        if not batch_ids:
            raise HTTPException(status_code=400, detail="请选择要删除的记录")

        # 数量限制（普通用户最多20条）
        max_delete_count = 20
        if not current_user.is_admin() and len(batch_ids) > max_delete_count:
            raise HTTPException(
                status_code=400,
                detail=f"普通用户一次最多删除{max_delete_count}条记录"
            )

        success_count = 0
        failed_count = 0
        errors = []
        deleted_batches = []

        # 逐个删除记录
        for batch_id in batch_ids:
            try:
                # 查询记录
                batch = get_batch_process_by_id(db, batch_id)
                if not batch:
                    failed_count += 1
                    errors.append(f"记录{batch_id}不存在")
                    continue

                # 权限检查
                if not current_user.is_admin() and batch.user_id != current_user.id:
                    failed_count += 1
                    errors.append(f"记录{batch_id}:无权限删除")
                    continue

                # 状态检查（不允许删除处理中的记录）
                if batch.status == 'processing':
                    failed_count += 1
                    errors.append(f"记录{batch_id}:正在处理中，无法删除")
                    continue

                # 从内存状态存储中删除（如果存在）
                if batch_id in batch_status_store:
                    del batch_status_store[batch_id]

                # 删除数据库记录
                success = delete_batch_process(db, batch_id)
                if success:
                    success_count += 1
                    deleted_batches.append(batch_id)
                    logger.info(f"成功删除批量处理记录: {batch_id}")
                else:
                    failed_count += 1
                    errors.append(f"记录{batch_id}:数据库删除失败")

            except Exception as e:
                failed_count += 1
                errors.append(f"记录{batch_id}:{str(e)}")
                logger.error(f"删除批量处理记录{batch_id}失败: {e}")

        # 记录操作日志
        logger.info(
            f"用户{current_user.username}批量删除批处理记录: "
            f"成功{success_count}条, 失败{failed_count}条"
        )

        return {
            "code": 200,
            "msg": f"批量删除完成: 成功{success_count}条, 失败{failed_count}条",
            "data": {
                "success_count": success_count,
                "failed_count": failed_count,
                "total_count": len(batch_ids),
                "deleted_batches": deleted_batches,
                "errors": errors
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量删除失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"批量删除失败: {str(e)}"
        )
