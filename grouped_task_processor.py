import json
import os
import re
import asyncio
import threading
import time
import uuid
from typing import List, Dict, Any, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
import subprocess

from y_utils.logger import logger
from grouped_task_manager import get_grouped_task_manager
from database import (
    get_db_session, GroupedTask, GroupedDigitalHuman, VideoModel,
    update_grouped_task_status, get_grouped_task_by_uuid,
    get_grouped_digital_humans_by_user, get_all_grouped_digital_humans
)
from sqlalchemy.orm import joinedload
from management_api import generate_audio_from_text, generate_fallback_audio, generate_audio_from_ref_audio, ensure_ref_audio_from_video


class GroupedTaskProcessor:
    """
    分组任务处理器
    负责处理分组任务的完整合成流程
    """

    def __init__(self, max_workers: int = 3):
        """
        初始化分组任务处理器
        
        Args:
            max_workers: 最大并发处理数量
        """
        self.max_workers = max_workers
        self.task_manager = get_grouped_task_manager()
        self.executor = ThreadPoolExecutor(max_workers=max_workers)
        self.processing_tasks = set()  # 正在处理的任务集合

    def split_content_into_segments(self, content: str, num_segments: int) -> List[str]:
        """
        将文案按换行符和标点符号拆分为指定数量的片段
        
        Args:
            content: 原始文案内容
            num_segments: 需要拆分的片段数量
            
        Returns:
            拆分后的文案片段列表
        """
        # 首先按换行符拆分
        lines = content.strip().split('\n')
        lines = [line.strip() for line in lines if line.strip()]
        return lines
        
        # 如果行数已经够了，直接返回
        # if len(lines) >= num_segments:
        #     return lines[:num_segments]
        
        # # 如果行数不够，需要进一步拆分
        # segments = []
        # for line in lines:
        #     # 按标点符号拆分
        #     # 支持中文标点符号：。！？；，以及英文标点符号：.!?;,
        #     sub_segments = re.split(r'[。！？；，.!?;,]', line)
        #     sub_segments = [seg.strip() for seg in sub_segments if seg.strip()]
        #     segments.extend(sub_segments)
        
        # # 如果拆分后的片段数量仍然不够，进行长句子拆分
        # if len(segments) < num_segments:
        #     final_segments = []
        #     for segment in segments:
        #         if len(segment) > 50:  # 对于长句子进行进一步拆分
        #             # 按照句子中的连词或者字数拆分
        #             words = list(segment)
        #             chunk_size = len(words) // 2
        #             if chunk_size > 10:
        #                 mid = len(words) // 2
        #                 final_segments.append(''.join(words[:mid]))
        #                 final_segments.append(''.join(words[mid:]))
        #             else:
        #                 final_segments.append(segment)
        #         else:
        #             final_segments.append(segment)
        #     segments = final_segments
        
        # # 如果还是不够，尝试组合一些短句子
        # if len(segments) < num_segments:
        #     # 将短句子组合
        #     combined_segments = []
        #     current_segment = ""
        #     for i, segment in enumerate(segments):
        #         if len(current_segment) + len(segment) < 30:
        #             current_segment = current_segment + segment if not current_segment else current_segment + "，" + segment
        #         else:
        #             if current_segment:
        #                 combined_segments.append(current_segment)
        #             current_segment = segment
            
        #     if current_segment:
        #         combined_segments.append(current_segment)
            
        #     segments = combined_segments

        # # 确保返回指定数量的片段
        # if len(segments) > num_segments:
        #     return segments[:num_segments]
        # elif len(segments) < num_segments:
        #     # 如果还是不够，重复最后一个片段
        #     while len(segments) < num_segments:
        #         segments.append(segments[-1] if segments else "测试文案")
        
        # return segments

    def get_digital_humans_in_order(self, group_uuid: str, digital_human_count: int, 
                                  digital_human_order: str, custom_order: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        按照指定顺序获取分组中的数字人信息
        
        Args:
            group_uuid: 分组UUID
            digital_human_count: 需要的数字人数量
            digital_human_order: 顺序类型 (sequential, random, reverse, custom)
            custom_order: 自定义顺序
            
        Returns:
            排序后的数字人信息字典列表
        """
        db = get_db_session()
        try:
            # 获取分组中所有数字人，并预加载video_model关联
            humans = db.query(GroupedDigitalHuman)\
                       .options(joinedload(GroupedDigitalHuman.video_model))\
                       .filter(GroupedDigitalHuman.group_uuid == group_uuid)\
                       .limit(1000)\
                       .all()
            
            if len(humans) < digital_human_count:
                raise ValueError(f"分组中只有{len(humans)}个数字人，无法提供{digital_human_count}个数字人")
            
            # 根据order_index排序
            humans.sort(key=lambda x: x.order_index or 999)
            
            if digital_human_order == 'sequential':
                # 顺序：按order_index顺序
                selected_humans = humans[:digital_human_count]
            elif digital_human_order == 'reverse':
                # 倒序：按order_index倒序
                selected_humans = humans[:digital_human_count]
                selected_humans.reverse()
            elif digital_human_order == 'random':
                # 随机：随机选择并打乱顺序
                import random
                selected_humans = random.sample(humans, digital_human_count)
            elif digital_human_order == 'custom' and custom_order:
                # 自定义顺序：按照custom_order指定的索引顺序
                try:
                    indices = [int(i.strip()) - 1 for i in custom_order.split(',')]  # 转换为0基索引
                    selected_humans = []
                    for idx in indices[:digital_human_count]:
                        if 0 <= idx < len(humans):
                            selected_humans.append(humans[idx])
                    
                    # 如果自定义顺序数量不够，补充剩余的
                    if len(selected_humans) < digital_human_count:
                        remaining_count = digital_human_count - len(selected_humans)
                        remaining_humans = [h for h in humans if h not in selected_humans]
                        selected_humans.extend(remaining_humans[:remaining_count])
                except (ValueError, IndexError) as e:
                    logger.warning(f"自定义顺序解析失败，使用顺序模式: {str(e)}")
                    selected_humans = humans[:digital_human_count]
            else:
                # 默认使用顺序
                selected_humans = humans[:digital_human_count]
            
            # 将SQLAlchemy对象转换为字典格式，避免会话绑定问题
            result = []
            for human in selected_humans:
                human_info = {
                    'grouped_human_uuid': human.grouped_human_uuid,
                    'video_model_uuid': human.video_model.model_uuid if human.video_model else None,
                    'video_model_name': human.video_model.model_name if human.video_model else f"数字人{len(result)+1}",
                    'order_index': human.order_index
                }
                result.append(human_info)
            
            return result
            
        finally:
            db.close()

    async def generate_audio_for_segment(self, segment: str, model_uuid: str, task_id: str, segment_index: int, digital_human_info: Dict[str, Any]) -> Tuple[str, str]:
        """
        为单个文案片段生成音频
        
        Args:
            segment: 文案片段
            model_uuid: 声音模型UUID
            task_id: 任务ID
            segment_index: 片段索引
            
        Returns:
            (音频文件路径, 片段文本)
        """
        try:
            # 创建片段专用的临时目录
            segment_dir = os.path.join("temp", task_id, f"segment_{segment_index}")
            os.makedirs(segment_dir, exist_ok=True)
            
            logger.info(f"开始为片段 {segment_index} 生成音频: {segment[:50]}...")
            
            # 调用音频生成：
            if not model_uuid:
                # 没有声音模型时，从对应数字人的视频目录读取参考音频 audio.mp3
                video_model_uuid = digital_human_info.get('video_model_uuid')
                if not video_model_uuid:
                    raise Exception("未找到对应数字人的视频模型UUID，无法定位参考音频")
                model_dir = os.path.join("videos", video_model_uuid)
                ref_audio_path = os.path.join(model_dir, "audio.mp3")
                # 若参考音频不存在，则从对应视频中提取并补齐至约10秒
                ensured_ref_audio = ensure_ref_audio_from_video(video_model_uuid, ref_audio_path, desired_seconds=10)
                logger.info(f"未指定声音模型，使用数字人参考音频: {ensured_ref_audio}")
                audio_path = await generate_audio_from_ref_audio(segment, f"{task_id}_seg_{segment_index}", segment_dir, ensured_ref_audio)
            else:
                audio_path = await generate_audio_from_text(segment, f"{task_id}_seg_{segment_index}", segment_dir, model_uuid)
            
            logger.info(f"片段 {segment_index} 音频生成成功: {audio_path}")
            return audio_path, segment
            
        except Exception as e:
            logger.error(f"片段 {segment_index} 音频生成失败: {str(e)}")
            raise

    async def generate_video_for_segment(self, audio_path: str, segment_text: str, digital_human_info: Dict[str, Any], 
                                       task_id: str, segment_index: int) -> Tuple[str, Dict[str, Any]]:
        """
        为单个片段生成数字人视频
        
        Args:
            audio_path: 音频文件路径
            segment_text: 片段文本
            digital_human_info: 数字人信息字典
            task_id: 任务ID
            segment_index: 片段索引
            
        Returns:
            (视频文件路径, 视频信息字典)
        """
        try:
            # 获取数字人的视频模型路径
            video_model_uuid = digital_human_info.get('video_model_uuid')
            if not video_model_uuid:
                raise ValueError(f"数字人 {digital_human_info.get('grouped_human_uuid')} 没有关联的视频模型")
                
            video_model_path = os.path.join("videos", video_model_uuid, "source.mp4")
            if not os.path.exists(video_model_path):
                raise FileNotFoundError(f"数字人视频模型文件不存在: {video_model_path}")

            video_model_path = os.path.abspath(video_model_path)
            
            # 导入视频合成器
            from video_synthesis import get_video_synthesizer
            video_synthesizer = get_video_synthesizer(num_workers=1)
            
            if video_synthesizer is None:
                raise RuntimeError("视频合成器未初始化")
            
            # 创建片段视频任务ID
            video_task_id = f"{task_id}_video_seg_{segment_index}"
            
            # 获取一个工作线程进行视频合成
            worker = video_synthesizer.get_next_worker()
            
            logger.info(f"开始为片段 {segment_index} 生成数字人视频...")
            
            # 同步调用视频合成
            output_video_path, msg = worker.process_video(
                audio_file=audio_path,
                video_file=video_model_path,
                watermark=False,
                digital_auth=False,
                task_id=video_task_id
            )
            
            if output_video_path is None:
                raise RuntimeError(f"视频合成失败: {msg}")
            
            # 检查输出文件是否真的存在
            if not os.path.exists(output_video_path):
                raise RuntimeError(f"视频合成失败，输出文件不存在: {output_video_path}")
            
            logger.info(f"片段 {segment_index} 视频合成成功，消息: {msg}, 输出文件: {output_video_path}")
            
            # 构建视频信息
            video_info = {
                'segment_index': segment_index,
                'segment_text': segment_text,
                'digital_human_uuid': digital_human_info.get('grouped_human_uuid'),
                'digital_human_name': digital_human_info.get('video_model_name', f"数字人{segment_index}"),
                'video_path': output_video_path,
                'audio_path': audio_path,
                'duration': self._get_video_duration(output_video_path)
            }
            
            logger.info(f"片段 {segment_index} 数字人视频生成成功: {output_video_path}")
            return output_video_path, video_info
            
        except Exception as e:
            logger.error(f"片段 {segment_index} 数字人视频生成失败: {str(e)}")
            raise

    def _get_video_duration(self, video_path: str) -> float:
        """获取视频时长"""
        try:
            result = subprocess.run([
                'ffprobe', '-v', 'quiet', '-show_entries', 'format=duration',
                '-of', 'default=noprint_wrappers=1:nokey=1', video_path
            ], capture_output=True, text=True, check=True)
            return float(result.stdout.strip())
        except Exception as e:
            logger.warning(f"获取视频时长失败: {str(e)}")
            return 0.0

    def merge_videos_in_order(self, video_info_list: List[Dict[str, Any]], task_id: str) -> str:
        """
        按顺序合并所有数字人视频
        
        Args:
            video_info_list: 视频信息列表
            task_id: 任务ID
            
        Returns:
            合并后的视频文件路径
        """
        try:
            # 按segment_index排序
            video_info_list.sort(key=lambda x: x['segment_index'])
            
            # 创建输出目录
            output_dir = os.path.join("data", "grouped_tasks", task_id)
            os.makedirs(output_dir, exist_ok=True)
            
            # 创建视频列表文件
            video_list_file = os.path.join(output_dir, "video_list.txt")
            with open(video_list_file, 'w', encoding='utf-8') as f:
                for video_info in video_info_list:
                    # 写入每个视频文件路径
                    video_path = os.path.abspath(video_info['video_path'])
                    f.write(f"file '{video_path}'\n")
            
            # 合并后的视频路径
            final_video_path = os.path.join(output_dir, f"{task_id}_final.mp4")
            
            # 使用ffmpeg合并视频
            cmd = [
                'ffmpeg', '-y', '-f', 'concat', '-safe', '0',
                '-i', video_list_file,
                '-c', 'copy',  # 不重新编码，直接复制
                final_video_path
            ]
            
            logger.info(f"开始合并视频，命令: {' '.join(cmd)}")
            
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            
            if os.path.exists(final_video_path):
                logger.info(f"视频合并成功: {final_video_path}")
                # 合成成功后删除临时列表文件
                try:
                    if os.path.exists(video_list_file):
                        os.remove(video_list_file)
                except Exception:
                    pass
                return final_video_path
            else:
                raise RuntimeError("视频合并后文件不存在")
                
        except subprocess.CalledProcessError as e:
            logger.error(f"ffmpeg命令执行失败: {e.stderr}")
            raise RuntimeError(f"视频合并失败: {e.stderr}")
        except Exception as e:
            logger.error(f"视频合并过程中发生错误: {str(e)}")
            raise
        finally:
            # 兜底清理 video_list.txt
            try:
                if 'video_list_file' in locals() and os.path.exists(video_list_file):
                    os.remove(video_list_file)
            except Exception:
                pass

    async def process_grouped_task(self, grouped_task_uuid: str):
        """
        处理分组任务的主要方法
        
        Args:
            grouped_task_uuid: 分组任务UUID
        """
        if grouped_task_uuid in self.processing_tasks:
            logger.warning(f"分组任务 {grouped_task_uuid} 已在处理中")
            return
        
        self.processing_tasks.add(grouped_task_uuid)
        
        try:
            logger.info(f"开始处理分组任务: {grouped_task_uuid}")
            
            # 获取任务信息
            db = get_db_session()
            try:
                grouped_task = get_grouped_task_by_uuid(db, grouped_task_uuid)
                if not grouped_task:
                    raise ValueError(f"分组任务不存在: {grouped_task_uuid}")
                
                # 更新数据库状态为processing
                update_grouped_task_status(db, grouped_task_uuid, 'processing')
                
            finally:
                db.close()
            
            # 添加到任务管理器
            self.task_manager.add_task(
                grouped_task_uuid=grouped_task_uuid,
                content=grouped_task.content,
                model_uuid=grouped_task.model_uuid,
                group_uuid=grouped_task.group_uuid,
                digital_human_count=grouped_task.digital_human_count,
                digital_human_order=grouped_task.digital_human_order,
                custom_order=grouped_task.custom_order
            )
            
            # 步骤1: 拆分文案
            logger.info(f"步骤1: 拆分文案")
            self.task_manager.update_task_step(grouped_task_uuid, 'content_splitting', 10)
            
            segments = self.split_content_into_segments(grouped_task.content, grouped_task.digital_human_count)
            logger.info(f"文案拆分完成，共 {len(segments)} 个片段: {segments}")
            
            # 步骤2: 获取数字人顺序
            logger.info(f"步骤2: 获取数字人顺序")
            self.task_manager.update_task_step(grouped_task_uuid, 'digital_humans_ordering', 20)
            
            digital_humans = self.get_digital_humans_in_order(
                grouped_task.group_uuid,
                grouped_task.digital_human_count,
                grouped_task.digital_human_order,
                grouped_task.custom_order
            )
            logger.info(f"数字人顺序确定，共 {len(digital_humans)} 个数字人")
            
            # 步骤3: 批量生成音频
            logger.info(f"步骤3: 批量生成音频")
            self.task_manager.update_task_step(grouped_task_uuid, 'audio_generation', 30)
            
            audio_tasks = []
            for i, segment in enumerate(segments):
                # 片段对应的数字人（循环分配）
                human_for_segment = digital_humans[i % len(digital_humans)] if len(digital_humans) > 0 else {}
                audio_path, segment_text = await self.generate_audio_for_segment(
                    segment, grouped_task.model_uuid, grouped_task_uuid, i, human_for_segment
                )
                audio_tasks.append({
                    'segment_index': i,
                    'segment_text': segment_text,
                    'audio_path': audio_path
                })
                
                # 更新进度
                progress = 30 + (i + 1) * 30 / len(segments)
                self.task_manager.update_task_step(grouped_task_uuid, 'audio_generation', int(progress))
            
            logger.info(f"所有音频生成完成")
            
            # 步骤4: 批量生成数字人视频
            logger.info(f"步骤4: 批量生成数字人视频")
            self.task_manager.update_task_step(grouped_task_uuid, 'video_generation', 60)
            
            video_info_list = []
            for i, audio_task in enumerate(audio_tasks):
                digital_human_info = digital_humans[i % len(digital_humans)]  # 循环使用数字人
                
                video_path, video_info = await self.generate_video_for_segment(
                    audio_task['audio_path'],
                    audio_task['segment_text'],
                    digital_human_info,
                    grouped_task_uuid,
                    i
                )
                video_info_list.append(video_info)
                
                # 更新进度
                progress = 60 + (i + 1) * 25 / len(audio_tasks)
                self.task_manager.update_task_step(grouped_task_uuid, 'video_generation', int(progress))
            
            logger.info(f"所有数字人视频生成完成")
            
            # 步骤5: 合并视频
            logger.info(f"步骤5: 合并视频")
            self.task_manager.update_task_step(grouped_task_uuid, 'video_merging', 85)
            
            final_video_path = self.merge_videos_in_order(video_info_list, grouped_task_uuid)
            
            # 步骤6: 更新数据库和任务状态
            logger.info(f"步骤6: 更新数据库")
            self.task_manager.update_task_step(grouped_task_uuid, 'finalizing', 95)
            
            # 更新数据库中的ext_json字段和download_url
            db = get_db_session()
            try:
                grouped_task = get_grouped_task_by_uuid(db, grouped_task_uuid)
                if grouped_task:
                    # 构建扩展JSON信息
                    ext_json = {
                        'segments': segments,
                        'digital_humans_order': [{'digital_human_uuid': dh.get('grouped_human_uuid'), 'model_name': dh.get('video_model_name', f"数字人{i}")} for i, dh in enumerate(digital_humans)],
                        'video_info_list': video_info_list,
                        'final_video_path': final_video_path,
                        'processing_time': time.time(),
                        'total_segments': len(segments),
                        'total_duration': sum([vi.get('duration', 0) for vi in video_info_list])
                    }
                    
                    grouped_task.ext_json = json.dumps(ext_json, ensure_ascii=False)
                    grouped_task.download_url = f"/api/grouped_tasks/{grouped_task_uuid}/download"
                    grouped_task.status = 'completed'
                    db.commit()
                    
                    logger.info(f"数据库更新完成")
                    
            finally:
                db.close()
            
            # 标记任务完成
            self.task_manager.mark_task_completed(
                grouped_task_uuid,
                final_video_path,
                f"/api/grouped_tasks/{grouped_task_uuid}/download"
            )
            
            logger.info(f"分组任务 {grouped_task_uuid} 处理完成")
            
        except Exception as e:
            logger.error(f"分组任务 {grouped_task_uuid} 处理失败: {str(e)}")
            
            # 更新数据库状态为失败
            db = get_db_session()
            try:
                update_grouped_task_status(db, grouped_task_uuid, 'failed', error_reason=str(e))
            finally:
                db.close()
            
            # 标记任务失败
            self.task_manager.mark_task_failed(grouped_task_uuid, str(e))
            
        finally:
            self.processing_tasks.discard(grouped_task_uuid)

    def start_background_processing(self, grouped_task_uuid: str):
        """
        在后台启动分组任务处理
        
        Args:
            grouped_task_uuid: 分组任务UUID
        """
        def run_async_task():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self.process_grouped_task(grouped_task_uuid))
            finally:
                loop.close()
        
        # 提交到线程池执行
        future = self.executor.submit(run_async_task)
        logger.info(f"分组任务 {grouped_task_uuid} 已提交到后台处理")
        return future


# 全局分组任务处理器实例
grouped_task_processor = None

def get_grouped_task_processor() -> GroupedTaskProcessor:
    """获取分组任务处理器实例"""
    global grouped_task_processor
    if grouped_task_processor is None:
        grouped_task_processor = GroupedTaskProcessor(max_workers=2)  # 限制并发数量
    return grouped_task_processor 