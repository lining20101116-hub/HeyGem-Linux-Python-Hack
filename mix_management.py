# -*- coding: utf-8 -*-
import os
import uuid
import time
import threading
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional
from datetime import datetime

from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import openpyxl
import io

from database import (
    get_db, User, Material, Task, MixVideo,
    get_mix_videos_by_user, get_all_mix_videos, get_mix_videos_count_by_user, get_all_mix_videos_count,
    create_mix_video, get_mix_video_by_uuid, update_mix_video_status, delete_mix_video,
    get_materials_by_user, get_tasks_by_user, get_completed_tasks_by_user
)
from auth import require_login, require_admin
from y_utils.logger import logger
from config_manager import get_result_dir, get_data_dir
from zm.zm import generate_subtitle
from process_video import merge_digital_with_material

# 线程池配置
mix_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="MixWorker")

# 请求模型
class MixVideoCreateRequest(BaseModel):
    name: str = Field(..., description="混剪名称")
    material_uuid: str = Field(..., description="素材UUID")
    task_uuid: str = Field(..., description="任务UUID")

class MixVideoUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="混剪名称")
    material_uuid: Optional[str] = Field(None, description="素材UUID")
    task_uuid: Optional[str] = Field(None, description="任务UUID")

class MixVideoDeleteRequest(BaseModel):
    mix_uuids: List[str] = Field(..., description="要删除的混剪UUID列表")

class BatchMixRequest(BaseModel):
    mix_data: List[dict] = Field(..., description="批量混剪数据")


def register_mix_apis(app: FastAPI):
    """注册混剪管理相关的API"""
    
    @app.get("/api/mix_videos")
    async def get_mix_videos(
        skip: int = 0,
        limit: int = 20,
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """获取混剪列表"""
        if current_user.is_admin():
            mix_videos = get_all_mix_videos(db, skip, limit)
            total = get_all_mix_videos_count(db)
        else:
            mix_videos = get_mix_videos_by_user(db, current_user.id, skip, limit)
            total = get_mix_videos_count_by_user(db, current_user.id)
        
        # 构建返回数据
        mix_data = []
        for mix_video in mix_videos:
            mix_info = {
                "id": mix_video.id,
                "name": mix_video.name,
                "mix_uuid": mix_video.mix_uuid,
                "material_uuid": mix_video.material_uuid,
                "task_uuid": mix_video.task_uuid,
                "status": mix_video.status,
                "error_reason": mix_video.error_reason,
                "created_time": mix_video.created_time.isoformat(),
                "updated_time": mix_video.updated_time.isoformat(),
                "owner": mix_video.owner.nickname if hasattr(mix_video, 'owner') and mix_video.owner else None,
                "material_name": mix_video.material.file_name if hasattr(mix_video, 'material') and mix_video.material else None,
                "task_name": mix_video.task.task_name if hasattr(mix_video, 'task') and mix_video.task else None
            }
            mix_data.append(mix_info)
        
        return {
            "code": 200,
            "data": mix_data,
            "pagination": {
                "total": total,
                "skip": skip,
                "limit": limit,
                "has_more": skip + limit < total
            }
        }
    
    @app.post("/api/mix_videos")
    async def create_mix_video_api(
        request: MixVideoCreateRequest,
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """创建混剪"""
        # 验证素材是否存在且属于当前用户
        material = db.query(Material).filter(Material.material_uuid == request.material_uuid).first()
        if not material:
            raise HTTPException(status_code=404, detail="素材不存在")
        
        if not current_user.is_admin() and material.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限使用此素材")
        
        # 验证任务是否存在且属于当前用户且已完成
        task = db.query(Task).filter(Task.task_uuid == request.task_uuid).first()
        if not task:
            raise HTTPException(status_code=404, detail="任务不存在")
        
        if not current_user.is_admin() and task.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限使用此任务")
        
        if task.task_status != 'completed':
            raise HTTPException(status_code=400, detail="只能选择已完成的任务")
        
        # 检查名称是否重复
        existing_mix = db.query(MixVideo).filter(
            MixVideo.user_id == current_user.id,
            MixVideo.name == request.name
        ).first()
        if existing_mix:
            raise HTTPException(status_code=400, detail="混剪名称已存在")
        
        # 创建混剪记录
        mix_video = create_mix_video(
            db=db,
            user_id=current_user.id,
            name=request.name,
            material_uuid=request.material_uuid,
            task_uuid=request.task_uuid
        )
        
        return {
            "code": 200,
            "msg": "混剪创建成功",
            "data": {
                "mix_uuid": mix_video.mix_uuid,
                "name": mix_video.name,
                "status": mix_video.status
            }
        }
    
    @app.put("/api/mix_videos/{mix_uuid}")
    async def update_mix_video_api(
        mix_uuid: str,
        request: MixVideoUpdateRequest,
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """更新混剪（仅新建状态可编辑）"""
        mix_video = get_mix_video_by_uuid(db, mix_uuid)
        if not mix_video:
            raise HTTPException(status_code=404, detail="混剪不存在")
        
        # 检查权限
        if not current_user.is_admin() and mix_video.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限编辑此混剪")
        
        # 只有新建状态可以编辑
        if mix_video.status != 'new':
            raise HTTPException(status_code=400, detail="只有新建状态的混剪可以编辑")
        
        # 更新字段
        if request.name is not None:
            # 检查名称是否重复
            existing_mix = db.query(MixVideo).filter(
                MixVideo.user_id == current_user.id,
                MixVideo.name == request.name,
                MixVideo.mix_uuid != mix_uuid
            ).first()
            if existing_mix:
                raise HTTPException(status_code=400, detail="混剪名称已存在")
            mix_video.name = request.name
        
        if request.material_uuid is not None:
            # 验证素材
            material = db.query(Material).filter(Material.material_uuid == request.material_uuid).first()
            if not material:
                raise HTTPException(status_code=404, detail="素材不存在")
            if not current_user.is_admin() and material.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="无权限使用此素材")
            mix_video.material_uuid = request.material_uuid
        
        if request.task_uuid is not None:
            # 验证任务
            task = db.query(Task).filter(Task.task_uuid == request.task_uuid).first()
            if not task:
                raise HTTPException(status_code=404, detail="任务不存在")
            if not current_user.is_admin() and task.user_id != current_user.id:
                raise HTTPException(status_code=403, detail="无权限使用此任务")
            if task.task_status != 'completed':
                raise HTTPException(status_code=400, detail="只能选择已完成的任务")
            mix_video.task_uuid = request.task_uuid
        
        mix_video.updated_time = datetime.now()
        db.commit()
        
        return {
            "code": 200,
            "msg": "混剪更新成功"
        }
    
    @app.delete("/api/mix_videos")
    async def delete_mix_videos_api(
        request: MixVideoDeleteRequest,
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """批量删除混剪"""
        if not request.mix_uuids:
            return {"code": 400, "msg": "未选择要删除的混剪"}
        
        success_count = 0
        failed_count = 0
        
        for mix_uuid in request.mix_uuids:
            mix_video = get_mix_video_by_uuid(db, mix_uuid)
            if not mix_video:
                failed_count += 1
                continue
            
            # 检查权限
            if not current_user.is_admin() and mix_video.user_id != current_user.id:
                failed_count += 1
                continue
            
            # 检查状态（合成中不能删除）
            if mix_video.status == 'processing':
                failed_count += 1
                continue
            
            # 删除混剪
            if delete_mix_video(db, mix_uuid):
                success_count += 1
            else:
                failed_count += 1
        
        return {
            "code": 200,
            "msg": f"删除完成：成功 {success_count} 个，失败 {failed_count} 个"
        }

    @app.post("/api/mix_videos/{mix_uuid}/synthesize")
    async def synthesize_mix_video(
        mix_uuid: str,
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """开始合成混剪"""
        mix_video = get_mix_video_by_uuid(db, mix_uuid)
        if not mix_video:
            raise HTTPException(status_code=404, detail="混剪不存在")

        # 检查权限
        if not current_user.is_admin() and mix_video.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权限操作此混剪")

        # 检查状态（只有新建状态可以合成）
        if mix_video.status != 'new':
            raise HTTPException(status_code=400, detail="只有新建状态的混剪可以合成")

        # 提交合成任务
        mix_executor.submit(process_mix_video, mix_uuid)

        return {
            "code": 200,
            "msg": "合成任务已提交"
        }

    @app.get("/api/mix_videos/user_materials")
    async def get_user_materials_for_mix(
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """获取用户素材列表（用于混剪选择）"""
        materials = get_materials_by_user(db, current_user.id, skip=0, limit=1000)

        material_data = []
        for material in materials:
            material_data.append({
                "material_uuid": material.material_uuid,
                "file_name": material.file_name,
                "created_time": material.created_time.isoformat()
            })

        return {
            "code": 200,
            "data": material_data
        }

    @app.get("/api/mix_videos/completed_tasks")
    async def get_completed_tasks_for_mix(
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """获取已完成的任务列表（用于混剪选择）"""
        tasks = get_completed_tasks_by_user(db, current_user.id)

        task_data = []
        for task in tasks:
            task_data.append({
                "task_uuid": task.task_uuid,
                "task_name": task.task_name,
                "content": task.content[:100] + "..." if len(task.content) > 100 else task.content,
                "created_time": task.created_time.isoformat()
            })

        return {
            "code": 200,
            "data": task_data
        }

    @app.get("/api/mix_videos/download_template")
    async def download_mix_template(
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """下载混剪批量导入模板"""
        try:
            # 创建工作簿
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "混剪批量导入模板"

            # 设置标题行
            headers = ['素材', '任务名称']
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=header)
                cell.font = openpyxl.styles.Font(bold=True)
                cell.alignment = openpyxl.styles.Alignment(horizontal='center')

            # 获取用户的素材和已完成任务
            materials = get_materials_by_user(db, current_user.id, skip=0, limit=1000)
            completed_tasks = get_completed_tasks_by_user(db, current_user.id)

            # 根据名称前5个字符匹配素材和任务
            row = 2
            for material in materials:
                material_prefix = material.file_name[:5]
                for task in completed_tasks:
                    task_prefix = task.task_name[:5]
                    if material_prefix == task_prefix:
                        ws.cell(row=row, column=1, value=material.file_name)
                        ws.cell(row=row, column=2, value=task.task_name)
                        row += 1
                        break

            # 创建文件流
            file_stream = io.BytesIO()
            wb.save(file_stream)
            file_stream.seek(0)

            # 返回文件
            import urllib.parse
            filename = urllib.parse.quote("混剪批量导入模板.xlsx")
            return StreamingResponse(
                io.BytesIO(file_stream.getvalue()),
                media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                headers={'Content-Disposition': f'attachment; filename="{filename}"; filename*=UTF-8\'\'{filename}'}
            )

        except Exception as e:
            logger.error(f"生成混剪模板失败: {str(e)}")
            return {
                "code": 500,
                "msg": f"生成模板失败: {str(e)}"
            }

    @app.post("/api/mix_videos/batch_create_and_synthesize")
    async def batch_create_and_synthesize_mix(
        request: BatchMixRequest,
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """批量创建并合成混剪"""
        if not request.mix_data:
            return {"code": 400, "msg": "没有要处理的数据"}

        # 获取用户的素材和任务映射
        materials = get_materials_by_user(db, current_user.id, skip=0, limit=1000)
        completed_tasks = get_completed_tasks_by_user(db, current_user.id)

        material_map = {m.file_name: m.material_uuid for m in materials}
        task_map = {t.task_name: t.task_uuid for t in completed_tasks}

        created_mix_uuids = []
        success_count = 0
        failed_count = 0

        for mix_item in request.mix_data:
            try:
                material_name = mix_item.get('material_name', '').strip()
                task_name = mix_item.get('task_name', '').strip()

                if not material_name or not task_name:
                    failed_count += 1
                    continue

                # 查找对应的UUID
                material_uuid = material_map.get(material_name)
                task_uuid = task_map.get(task_name)

                if not material_uuid or not task_uuid:
                    failed_count += 1
                    continue

                # 生成混剪名称（使用素材名称）
                mix_name = material_name

                # 检查名称是否重复
                existing_mix = db.query(MixVideo).filter(
                    MixVideo.user_id == current_user.id,
                    MixVideo.name == mix_name
                ).first()
                if existing_mix:
                    # 添加时间戳避免重复
                    mix_name = f"{material_name}_{int(time.time())}"

                # 创建混剪记录
                mix_video = create_mix_video(
                    db=db,
                    user_id=current_user.id,
                    name=mix_name,
                    material_uuid=material_uuid,
                    task_uuid=task_uuid
                )

                created_mix_uuids.append(mix_video.mix_uuid)
                success_count += 1

            except Exception as e:
                logger.error(f"批量创建混剪失败: {str(e)}")
                failed_count += 1

        # 提交合成任务
        for mix_uuid in created_mix_uuids:
            mix_executor.submit(process_mix_video, mix_uuid)

        return {
            "code": 200,
            "msg": f"批量处理完成：成功创建 {success_count} 个混剪，失败 {failed_count} 个，已提交合成任务"
        }


def process_mix_video(mix_uuid: str):
    """处理混剪合成任务"""
    db = None
    try:
        from database import SessionLocal
        db = SessionLocal()

        # 获取混剪记录
        mix_video = get_mix_video_by_uuid(db, mix_uuid)
        if not mix_video:
            logger.error(f"混剪记录不存在: {mix_uuid}")
            return

        # 更新状态为合成中
        update_mix_video_status(db, mix_uuid, 'processing')
        logger.info(f"开始处理混剪任务: {mix_uuid}")

        # 获取关联的素材和任务
        material = db.query(Material).filter(Material.material_uuid == mix_video.material_uuid).first()
        task = db.query(Task).filter(Task.task_uuid == mix_video.task_uuid).first()

        if not material or not task:
            update_mix_video_status(db, mix_uuid, 'failed', "关联的素材或任务不存在")
            return

        # 检查任务结果文件是否存在
        digital_video_path = os.path.join("result", f"{task.task_uuid}.mp4")
        if not os.path.exists(digital_video_path):
            update_mix_video_status(db, mix_uuid, 'failed', "数字人视频文件不存在")
            return

        # 检查素材文件是否存在
        if not os.path.exists(material.file_path):
            update_mix_video_status(db, mix_uuid, 'failed', "素材文件不存在")
            return

        # 创建输出目录
        output_dir = os.path.join(get_data_dir(), "mix", mix_uuid)
        os.makedirs(output_dir, exist_ok=True)

        # 生成字幕文件
        subtitle_path = os.path.join(get_result_dir(), f"{task.task_uuid}.srt")
        # try:
        #     # 获取音频时长
        #     import subprocess
        #     result = subprocess.run([
        #         'ffprobe', '-v', 'quiet', '-show_entries', 'format=duration',
        #         '-of', 'default=noprint_wrappers=1:nokey=1', digital_video_path
        #     ], capture_output=True, text=True, check=True)
        #     duration = float(result.stdout.strip())

        #     # 生成字幕
        #     success = generate_subtitle(
        #         original_text=task.content,
        #         duration=duration,
        #         output_path=subtitle_path,
        #         max_chars_per_line=15,
        #         min_segment_duration=0.8
        #     )

        #     if not success:
        #         update_mix_video_status(db, mix_uuid, 'failed', "字幕生成失败")
        #         return

        # except Exception as e:
        #     logger.error(f"字幕生成失败: {str(e)}")
        #     update_mix_video_status(db, mix_uuid, 'failed', f"字幕生成失败: {str(e)}")
        #     return

        # 合成视频
        output_video_path = os.path.join(output_dir, "output.mp4")
        try:
            merge_digital_with_material(
                digital_video=digital_video_path,
                material_video=material.file_path,
                output_video=output_video_path,
                subtitles=subtitle_path,
                material_percent=0.4,
                highlight_color=["#F3DF07"]
            )

            # 检查输出文件是否生成
            if os.path.exists(output_video_path):
                # 更新状态为完成
                update_mix_video_status(db, mix_uuid, 'completed', output_file_path=output_video_path)
                logger.info(f"混剪合成完成: {mix_uuid}")
            else:
                update_mix_video_status(db, mix_uuid, 'failed', "输出文件未生成")

        except Exception as e:
            logger.error(f"视频合成失败: {str(e)}")
            update_mix_video_status(db, mix_uuid, 'failed', f"视频合成失败: {str(e)}")

    except Exception as e:
        logger.error(f"处理混剪任务异常: {str(e)}")
        if db:
            update_mix_video_status(db, mix_uuid, 'failed', f"处理异常: {str(e)}")
    finally:
        if db:
            db.close()


def register_mix_download_api(app: FastAPI):
    """注册混剪下载API"""

    @app.get("/mix/{mix_uuid}")
    def download_mix_video(mix_uuid: str, db: Session = Depends(get_db)):
        """混剪成品下载接口"""
        mix_video = get_mix_video_by_uuid(db, mix_uuid)
        if not mix_video:
            raise HTTPException(status_code=404, detail="混剪不存在")

        if mix_video.status != 'completed':
            raise HTTPException(status_code=400, detail="混剪未完成")

        if not mix_video.output_file_path or not os.path.exists(mix_video.output_file_path):
            raise HTTPException(status_code=404, detail="混剪文件不存在")

        return FileResponse(
            path=mix_video.output_file_path,
            filename=f"{mix_video.name}.mp4",
            media_type='video/mp4'
        )
