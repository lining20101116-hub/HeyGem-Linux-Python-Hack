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
from process_video import merge_digital_with_material

# ✅ 线程池配置 - 支持并发处理，每个任务使用独立目录
grouped_mix_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="GroupedMixWorker")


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

        # 获取分组任务和素材分组
        from database import get_grouped_task_by_uuid
        grouped_task = get_grouped_task_by_uuid(db, grouped_mix.grouped_task_uuid)
        material_group = get_group_by_uuid(db, grouped_mix.material_group_uuid)

        if not grouped_task or not material_group:
            update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason="关联的分组任务或素材分组不存在")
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

        # 获取素材分组中的所有素材
        material_videos = []
        grouped_materials = db.query(GroupedMaterial).filter(
            GroupedMaterial.group_uuid == material_group.group_uuid
        ).order_by(GroupedMaterial.order_index).all()
        
        for grouped_material in grouped_materials:
            material = db.query(Material).filter(
                Material.material_uuid == grouped_material.material_uuid
            ).first()
            if material and os.path.exists(material.file_path):
                # 检查是否为视频文件
                file_extension = os.path.splitext(material.file_name)[1].lower()
                if file_extension in ['.mp4', '.avi', '.mov', '.mkv']:
                    material_videos.append({
                        'path': material.file_path,
                        'order_index': grouped_material.order_index,
                        'uuid': material.material_uuid
                    })

        if not material_videos:
            update_grouped_mix_video_status(db, grouped_mix_uuid, 'failed', error_reason="素材分组中没有可用的视频素材")
            return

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
                        segment_clip.write_videofile(
                            segment_path,
                            codec='libx264',
                            audio_codec='aac',
                            fps=25,
                            preset='ultrafast',
                            bitrate='2000k',
                            logger=None,  # 减少日志输出
                            temp_audiofile=os.path.join(task_work_dir, f"temp_audio_{mat_idx}_{seg_idx}.m4a")  # 指定临时音频文件路径
                        )
                    except (AttributeError, OSError) as audio_error:
                        # 如果音频处理失败，尝试不带音频输出
                        logger.warning(f"音频处理失败，尝试无音频输出: {audio_error}")
                        try:
                            segment_clip.write_videofile(
                                segment_path,
                                codec='libx264',
                                audio=False,
                                fps=25,
                                preset='ultrafast',
                                bitrate='2000k',
                                logger=None
                            )
                        except Exception as e:
                            logger.error(f"无音频输出也失败: {e}")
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
            audio=False,  # 素材背景不需要音频
            fps=25,
            preset='ultrafast',
            bitrate='2000k',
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
            merge_digital_with_material(
                digital_video=digital_human_video_path,
                material_video=temp_material_bg,
                output_video=final_output,
                subtitles=None,  # 分组混剪暂不添加字幕
                material_percent=material_ratio,
                highlight_color=["#F3DF07"],
                min_segment_duration=1.0,  # 最小1秒片段
                max_segment_duration=3.0   # 最大3秒片段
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
                # ✅ 移动最终文件到结果目录
                result_dir = os.path.join("result", "grouped_mix", grouped_mix_uuid)
                os.makedirs(result_dir, exist_ok=True)
                final_result_path = os.path.join(result_dir, "final_output.mp4")
                
                try:
                    shutil.move(final_output, final_result_path)
                    logger.info(f"✓ 最终文件已移动到: {final_result_path}")
                except Exception as e:
                    logger.error(f"移动最终文件失败: {e}")
                    final_result_path = final_output  # 使用原路径
                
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
                
                # 检查是否需要使用开拍模板处理
                if grouped_mix.use_kaipai == 'true' and grouped_mix.kaipai_recipe_id:
                    logger.info("=" * 60)
                    logger.info("开始使用开拍模板处理视频...")
                    logger.info(f"开拍模板ID: {grouped_mix.kaipai_recipe_id}")
                    logger.info("=" * 60)
                    
                    try:
                        # 创建开拍任务记录
                        from database import create_grouped_mix_kaipai_task, get_grouped_mix_kaipai_task
                        kaipai_task = get_grouped_mix_kaipai_task(db, grouped_mix_uuid)
                        if not kaipai_task:
                            kaipai_task = create_grouped_mix_kaipai_task(db, grouped_mix_uuid, grouped_mix.kaipai_recipe_id)
                        
                        # 准备开拍处理的输出路径 - 使用与普通混剪相同的路径
                        kaipai_output_dir = os.path.join("result", "grouped_mix", grouped_mix_uuid)
                        os.makedirs(kaipai_output_dir, exist_ok=True)
                        kaipai_output_path = os.path.join(kaipai_output_dir, "final_output.mp4")
                        
                        # 调用完整的开拍工作流处理器
                        # 调用正式开拍工作流
                        from kaipai_workflow import process_kaipai_workflow
                        success = process_kaipai_workflow(
                            db,
                            grouped_mix_uuid,
                            final_result_path,
                            str(grouped_mix.kaipai_recipe_id),
                            kaipai_output_path
                        )
                        
                        if success and os.path.exists(kaipai_output_path):
                            # 开拍处理成功，使用开拍输出作为最终成品
                            logger.info("✓ 开拍模板处理成功")
                            logger.info(f"✓ 开拍输出: {kaipai_output_path}")
                            
                            # 可以选择删除原始混剪文件以节省空间
                            # try:
                            #     os.remove(final_result_path)
                            #     logger.info(f"✓ 已删除原始混剪文件: {final_result_path}")
                            # except Exception as e:
                            #     logger.warning(f"删除原始混剪文件失败: {e}")
                            
                            # 更新最终输出路径为开拍输出
                            final_result_path = kaipai_output_path
                        else:
                            logger.error("✗ 开拍模板处理失败，使用原始混剪视频")
                    
                    except Exception as e:
                        logger.error(f"开拍模板处理异常: {e}")
                        logger.exception("详细错误信息:")
                        # 继续使用原始混剪视频，不因开拍失败而整体失败
                
                # 更新状态为完成
                update_grouped_mix_video_status(db, grouped_mix_uuid, 'completed', output_file_path=final_result_path)
                logger.info("=" * 60)
                logger.info(f"✓ 分组混剪合成完成: {grouped_mix_uuid}")
                logger.info(f"✓ 输出文件: {final_result_path}")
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

