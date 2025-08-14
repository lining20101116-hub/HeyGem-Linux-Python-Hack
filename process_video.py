import os
import random
from moviepy.editor import *
from moviepy.config import change_settings
import re
from y_utils.logger import logger as log
from typing import List, Dict, Union, Optional, Tuple

class VideoMerger:
    """视频融合处理工具，将数字人视频与素材视频融合为竖屏格式"""
    
    def __init__(self, 
                 digital_video_path: str,
                 material_video_path: str,
                 output_path: str,
                 subtitle_path: Optional[str] = None,
                 font_path: str = "font/simhei.ttf",
                 target_resolution: Tuple[int, int] = (720, 1280),
                 target_fps: int = 25,
                 material_percent: Optional[float] = None,
                 min_segment_duration: float = 5.0,
                 max_segment_duration: float = 12.0,
                 material_crop_top: float = 0.05,
                 material_crop_bottom: float = 0.15,
                 highlight_colors: List[str] = None,
                 highlight_prob: Optional[float] = None,
                 font_size: int = 38,
                 highlight_font_size_increase: int = 10,
                 font_color: str = "white",
                 stroke_color: str = "black",
                 stroke_width: float = 1.5,
                 log_level: str = "INFO"):
        """
        初始化视频融合器
        
        :param digital_video_path: 数字人视频路径
        :param material_video_path: 素材视频路径
        :param output_path: 输出视频路径
        :param subtitle_path: 字幕文件路径 (可选)
        :param font_path: 字体文件路径
        :param target_resolution: 目标分辨率 (宽, 高)
        :param target_fps: 目标帧率
        :param material_percent: 素材视频占比 (0.0-1.0)
        :param min_segment_duration: 最小片段时长(秒)
        :param max_segment_duration: 最大片段时长(秒)
        :param material_crop_top: 素材顶部裁剪比例 (0.0-1.0)
        :param material_crop_bottom: 素材底部裁剪比例 (0.0-1.0)
        :param highlight_colors: 高亮颜色列表
        :param highlight_prob: 高亮概率 (0.0-1.0)
        :param font_size: 基本字体大小
        :param highlight_font_size_increase: 高亮字体大小增量
        :param font_color: 普通字体颜色
        :param stroke_color: 字体描边颜色
        :param stroke_width: 字体描边宽度
        :param log_level: 日志级别 (DEBUG, INFO, WARNING, ERROR)
        """
        # 配置日志
        self.logger =log
        
        # 基本参数
        self.digital_video_path = digital_video_path
        self.material_video_path = material_video_path
        self.output_path = output_path
        self.subtitle_path = subtitle_path
        self.font_path = font_path
        
        # 视频参数
        self.target_resolution = target_resolution
        self.target_fps = target_fps
        
        # 融合参数
        self.material_percent = material_percent or random.uniform(0.3, 0.4)
        self.min_segment_duration = min_segment_duration
        self.max_segment_duration = max_segment_duration
        self.material_crop_top = material_crop_top
        self.material_crop_bottom = material_crop_bottom
        
        # 字幕参数
        self.highlight_colors = highlight_colors or ["yellow", "lime", "#00FFFF", "#FF00FF", "orange"]
        self.highlight_prob = highlight_prob or random.uniform(0.2, 0.4)
        self.font_size = font_size
        self.highlight_font_size_increase = highlight_font_size_increase
        self.font_color = font_color
        self.stroke_color = stroke_color
        self.stroke_width = stroke_width
        
        # 验证参数
        self._validate_parameters()
        
        # 内部状态
        self.digital_clip = None
        self.material_clip = None
        self.audio = None
    
    def _validate_parameters(self):
        """验证输入参数是否有效"""
        if not os.path.exists(self.digital_video_path):
            raise FileNotFoundError(f"数字人视频文件不存在: {self.digital_video_path}")
        
        if not os.path.exists(self.material_video_path):
            raise FileNotFoundError(f"素材视频文件不存在: {self.material_video_path}")
        
        if self.subtitle_path and not os.path.exists(self.subtitle_path):
            self.logger.warning(f"字幕文件不存在: {self.subtitle_path}")
        
        if not os.path.exists(self.font_path):
            self.logger.warning(f"字体文件不存在: {self.font_path}")
        
        if not (0 <= self.material_percent <= 1):
            raise ValueError(f"素材占比必须在0.0-1.0之间: {self.material_percent}")
        
        if self.min_segment_duration > self.max_segment_duration:
            raise ValueError("最小片段时长不能大于最大片段时长")
    
    def preprocess_digital_video(self) -> VideoClip:
        """预处理数字人视频为竖屏格式"""
        try:
            self.logger.info(f"预处理数字人视频: {self.digital_video_path}")
            clip = VideoFileClip(self.digital_video_path)
            self.logger.info(f"原始尺寸: {clip.size}, 时长: {clip.duration:.2f}s, FPS: {clip.fps}")

            # 提取音频
            self.audio = clip.audio

            # 1. 统一帧率
            if clip.fps != self.target_fps:
                self.logger.info(f"调整帧率: {clip.fps} -> {self.target_fps}")
                clip = clip.set_fps(self.target_fps)

            # 2. 调整尺寸和裁剪
            target_w, target_h = self.target_resolution
            clip_w, clip_h = clip.size

            # 计算裁剪比例
            target_ratio = target_w / target_h
            clip_ratio = clip_w / clip_h

            if clip_ratio > target_ratio:
                # 视频比目标更宽，裁剪左右
                new_h = target_h
                clip = clip.resize(height=new_h)
                clip = clip.fx(vfx.crop, x_center=clip.w/2, width=target_w)
            else:
                # 视频比目标更高，裁剪上下
                new_w = target_w
                clip = clip.resize(width=new_w)
                clip = clip.fx(vfx.crop, y_center=clip.h/2, height=target_h)

            # 确保最终尺寸完全匹配
            clip = clip.resize(width=target_w, height=target_h)
            self.logger.info(f"预处理完成 -> 尺寸: {clip.size}, FPS: {clip.fps}")
            return clip
        except Exception as e:
            self.logger.error(f"处理数字人视频失败: {e}", exc_info=True)
            raise
    
    def preprocess_material_video(self) -> VideoClip:
        """预处理素材视频，先裁剪去除原始字幕，然后保持横屏比例并添加黑边"""
        try:
            self.logger.info(f"预处理素材视频: {self.material_video_path}")
            clip = VideoFileClip(self.material_video_path)
            self.logger.info(f"原始尺寸: {clip.size}, 时长: {clip.duration:.2f}s, FPS: {clip.fps}")

            # 裁剪
            original_h = clip.h
            crop_y1 = int(original_h * self.material_crop_top)
            crop_y2 = int(original_h * (1 - self.material_crop_bottom))
            if crop_y1 > 0 or crop_y2 < original_h:
                self.logger.info(f"裁剪素材视频: 原始高度 {original_h}px -> 裁剪后保留 Y 轴范围 ({crop_y1}px, {crop_y2}px)")
                clip = clip.fx(vfx.crop, y1=crop_y1, y2=crop_y2)
                self.logger.info(f"裁剪后尺寸: {clip.size}")

            # 1. 统一帧率
            if clip.fps != self.target_fps:
                self.logger.info(f"调整帧率: {clip.fps} -> {self.target_fps}")
                clip = clip.set_fps(self.target_fps)

            # 2. 保持横屏比例，添加黑边
            target_w, target_h = self.target_resolution
            new_width = target_w
            new_height = int(new_width / clip.aspect_ratio)
            
            if new_height > target_h:
                new_height = target_h
                new_width = int(new_height * clip.aspect_ratio)

            resized_clip = clip.resize(width=new_width, height=new_height)
            background = ColorClip(size=self.target_resolution, color=(0, 0, 0), duration=clip.duration)

            x_pos = (target_w - new_width) // 2
            y_pos = (target_h - new_height) // 2
            final_clip = CompositeVideoClip([
                background.set_duration(resized_clip.duration),
                resized_clip.set_position((x_pos, y_pos))
            ])
            self.logger.info(f"素材视频处理完成 -> 放置尺寸: {new_width}x{new_height}, 位置: ({x_pos}, {y_pos})")
            return final_clip
        except Exception as e:
            self.logger.error(f"处理素材视频失败: {e}", exc_info=True)
            raise
    
    def create_segments(self, total_duration: float) -> List[Dict]:
        """创建视频片段分割方案"""
        segments = []
        current_time = 0.0
        is_digital_turn = True

        while current_time < total_duration:
            remaining_time = total_duration - current_time

            if remaining_time < self.min_segment_duration * 1.5 and len(segments) > 0:
                segments[-1]['end'] = total_duration
                current_time = total_duration
                continue
            
            duration = random.uniform(
                self.min_segment_duration, 
                min(self.max_segment_duration, remaining_time)
            )
            end_time = current_time + duration

            if end_time >= total_duration:
                end_time = total_duration

            segments.append({
                "start": current_time,
                "end": end_time,
                "type": "digital" if is_digital_turn else "material"
            })

            is_digital_turn = not is_digital_turn
            current_time = end_time

        digital_duration = sum(s['end'] - s['start'] for s in segments if s['type'] == 'digital')
        material_duration = total_duration - digital_duration
        target_material_duration = total_duration * self.material_percent

        # 调整片段类型以达到目标素材占比
        while material_duration < target_material_duration:
            digital_segments = [s for s in segments if s['type'] == 'digital']
            if not digital_segments:
                break
            longest_digital_seg = max(digital_segments, key=lambda s: s['end'] - s['start'])
            longest_digital_seg['type'] = 'material'
            material_duration += (longest_digital_seg['end'] - longest_digital_seg['start'])

        while material_duration > target_material_duration:
            material_segments = [s for s in segments if s['type'] == 'material']
            if not material_segments:
                break
            shortest_material_seg = min(material_segments, key=lambda s: s['end'] - s['start'])
            shortest_material_seg['type'] = 'digital'
            material_duration -= (shortest_material_seg['end'] - shortest_material_seg['start'])

        self.logger.info(f"创建了 {len(segments)} 个视频片段。")
        if total_duration > 0:
            self.logger.info(f"目标素材占比: {self.material_percent*100:.1f}%, 实际素材占比: {material_duration/total_duration*100:.1f}%")
        return segments
    
    def parse_srt(self) -> List[Dict]:
        """解析SRT字幕文件"""
        if not self.subtitle_path or not os.path.exists(self.subtitle_path):
            self.logger.warning("无有效字幕文件，跳过字幕处理")
            return []
            
        subtitles = []
        try:
            self.logger.info(f"解析字幕文件: {self.subtitle_path}")
            with open(self.subtitle_path, 'r', encoding='utf-8-sig') as f:
                content = f.read()
            pattern = r'(\d+)\s*\n(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})\s*\n(.*?)(?=\n\n|\Z)'
            matches = re.findall(pattern, content, re.DOTALL)
            
            for match in matches:
                _, start_str, end_str, text = match
                start = self.convert_time(start_str)
                end = self.convert_time(end_str)
                text = text.strip().replace('\n', ' ')
                subtitles.append({'start': start, 'end': end, 'text': text})

            self.logger.info(f"找到 {len(subtitles)} 条字幕")
            return subtitles
        except Exception as e:
            self.logger.error(f"解析SRT文件失败: {e}", exc_info=True)
            return []
    
    @staticmethod
    def convert_time(time_str: str) -> float:
        """转换时间格式 HH:MM:SS,mmm -> 秒"""
        parts = time_str.replace(',', ':').split(':')
        h, m, s, ms = map(int, parts)
        return h * 3600 + m * 60 + s + ms / 1000.0
    
    def generate_highlighted_segments(self, text: str) -> List[Dict]:
        """生成带部分突出样式的文本片段列表"""
        # 短文本直接返回
        if len(text) < 2:
            return [{
                'text': text,
                'fontsize': self.font_size,
                'color': self.font_color
            }]

        # 随机决定是否突出
        if random.random() < self.highlight_prob:
            # 随机选择1~2次突出
            num_highlights = random.choice([1, 2])
            highlight_ranges = []

            # 生成不重叠的高亮区域
            for _ in range(num_highlights):
                # 确定突出长度（严格限制为2或4个字符）
                length = random.choice([2, 4]) if len(text) >= 4 else 2

                # 寻找可用的起始位置（避免与已有区域重叠）
                available_positions = []
                for start_pos in range(len(text) - length + 1):
                    end_pos = start_pos + length
                    # 检查是否与现有区域重叠
                    overlap = False
                    for existing_start, existing_end in highlight_ranges:
                        if not (end_pos <= existing_start or start_pos >= existing_end):
                            overlap = True
                            break
                    if not overlap:
                        available_positions.append(start_pos)

                # 如果有可用位置，随机选择一个
                if available_positions:
                    start = random.choice(available_positions)
                    highlight_ranges.append((start, start + length))

            # 创建高亮标记数组
            highlight_flags = [False] * len(text)
            for start, end in highlight_ranges:
                for i in range(start, end):
                    highlight_flags[i] = True

            # 拆分连续片段
            segments = []
            current_segment = ''
            current_is_highlight = None
            for i, char in enumerate(text):
                is_highlight = highlight_flags[i]
                if current_is_highlight is None:
                    current_is_highlight = is_highlight
                    current_segment = char
                elif current_is_highlight == is_highlight:
                    current_segment += char
                else:
                    segments.append({
                        'text': current_segment,
                        'is_highlight': current_is_highlight
                    })
                    current_segment = char
                    current_is_highlight = is_highlight
            if current_segment:
                segments.append({
                    'text': current_segment,
                    'is_highlight': current_is_highlight
                })

            # 为每个片段设置样式，并确保高亮片段不超过4个字符
            result = []
            for seg in segments:
                if seg['is_highlight']:
                    # 额外检查：如果高亮片段超过4个字符，截断为4个字符
                    text_segment = seg['text']
                    if len(text_segment) > 4:
                        text_segment = text_segment[:4]

                    fontsize = self.font_size + self.highlight_font_size_increase
                    color = random.choice(self.highlight_colors)
                    result.append({
                        'text': text_segment,
                        'fontsize': fontsize,
                        'color': color
                    })

                    # 如果原文本被截断，将剩余部分作为普通文本添加
                    if len(seg['text']) > 4:
                        result.append({
                            'text': seg['text'][4:],
                            'fontsize': self.font_size,
                            'color': self.font_color
                        })
                else:
                    fontsize = self.font_size
                    color = self.font_color
                    result.append({
                        'text': seg['text'],
                        'fontsize': fontsize,
                        'color': color
                    })
            return result
        else:
            # 不突出则整行统一样式
            return [{
                'text': text,
                'fontsize': self.font_size,
                'color': self.font_color
            }]
    
    def create_subtitle_clips(self, subtitles: List[Dict]) -> List[VideoClip]:
        """创建带特效的字幕剪辑"""
        subtitle_clips = []
        if not subtitles:
            return subtitle_clips
            
        for sub_info in subtitles:
            text = sub_info['text'].strip()
            if not text:  # 跳过空字幕
                continue
                
            try:
                # 生成带高亮的字幕片段
                segments = self.generate_highlighted_segments(text)
                
                # 创建字幕行各片段
                segment_clips = []
                for seg in segments:
                    clip = TextClip(
                        seg['text'],
                        font=self.font_path,
                        fontsize=seg['fontsize'],
                        color=seg['color'],
                        stroke_color=self.stroke_color,
                        stroke_width=self.stroke_width,
                        method='caption',
                        size=(None, None),  # 不限制宽度
                        align='center'
                    )
                    segment_clips.append(clip)
                
                # 计算字幕行布局
                total_width = sum(clip.w for clip in segment_clips)
                max_height = max(clip.h for clip in segment_clips)
                
                # 组合字幕行（水平排列+垂直居中）
                line_clips = []
                x_pos = 0
                for clip in segment_clips:
                    y_pos = (max_height - clip.h) / 2  # 垂直居中
                    line_clips.append(clip.set_position((x_pos, y_pos)))
                    x_pos += clip.w
                
                # 创建字幕行clip
                line_clip = CompositeVideoClip(
                    line_clips, 
                    size=(total_width, max_height)
                )
                
                # 超宽处理（保持原宽度限制逻辑）
                if total_width > self.target_resolution[0] * 0.9:
                    scale = (self.target_resolution[0] * 0.9) / total_width
                    line_clip = line_clip.resize(scale)
                
                # 设置字幕位置和时序
                line_clip = line_clip.set_position(('center', 0.85), relative=True)
                line_clip = line_clip.set_start(sub_info['start']).set_duration(
                    sub_info['end'] - sub_info['start']
                )
                subtitle_clips.append(line_clip)
                
            except Exception as e:
                self.logger.error(f"创建字幕 '{text}' 失败: {e}", exc_info=False)
        
        return subtitle_clips
    
    def process(self):
        """执行视频融合处理"""
        self.logger.info("=" * 50)
        self.logger.info("开始视频动态融合处理 (竖屏)")
        clips_to_concatenate = []
        subtitle_clips = []

        try:
            # 预处理视频
            self.digital_clip = self.preprocess_digital_video()
            self.material_clip = self.preprocess_material_video()
            
            # 获取视频总时长
            video_duration = self.digital_clip.duration
            
            # 创建片段分割方案
            segments = self.create_segments(video_duration)
            self.logger.info("根据方案拼接视频片段...")
            material_time_cursor = 0.0

            for seg in segments:
                start, end, seg_type = seg['start'], seg['end'], seg['type']
                duration = end - start
                if duration <= 0: 
                    continue

                if seg_type == "digital":
                    clip = self.digital_clip.subclip(start, end)
                    clips_to_concatenate.append(clip)
                else:
                    if self.material_clip:
                        material_start = material_time_cursor
                        material_end = material_start + duration

                        # 处理素材视频循环
                        if material_end > self.material_clip.duration:
                            remaining = duration
                            temp_clips = []

                            if self.material_clip.duration > material_start:
                                first_part_duration = self.material_clip.duration - material_start
                                sub_material_clip = self.material_clip.subclip(material_start, self.material_clip.duration)
                                temp_clips.append(sub_material_clip)
                                remaining -= first_part_duration

                            while remaining > 0:
                                segment_duration = min(remaining, self.material_clip.duration)
                                sub_material_clip = self.material_clip.subclip(0, segment_duration)
                                temp_clips.append(sub_material_clip)
                                remaining -= segment_duration

                            if len(temp_clips) > 1:
                                clip = concatenate_videoclips(temp_clips)
                            elif temp_clips:
                                clip = temp_clips[0]
                            else:
                                continue
                            material_time_cursor = (material_time_cursor + duration) % self.material_clip.duration
                        else:
                            clip = self.material_clip.subclip(material_start, material_end)
                            material_time_cursor = material_end

                        clips_to_concatenate.append(clip)
                    else:
                        self.logger.warning(f"素材视频不可用，使用数字人视频替代 {start:.2f}s-{end:.2f}s")
                        clip = self.digital_clip.subclip(start, end)
                        clips_to_concatenate.append(clip)

            if not clips_to_concatenate:
                raise ValueError("未能生成任何视频片段，程序终止。")
            
            self.logger.info(f"拼接 {len(clips_to_concatenate)} 个视频片段...")
            base_video = concatenate_videoclips(clips_to_concatenate, method="compose")

            # 处理字幕
            subtitles = self.parse_srt()
            if subtitles:
                subtitle_clips = self.create_subtitle_clips(subtitles)

            self.logger.info("组合视频轨道和字幕轨道...")
            final_video = CompositeVideoClip([base_video] + subtitle_clips)

            if self.audio:
                self.logger.info("设置最终音频...")
                final_video = final_video.set_audio(self.audio.subclip(0, final_video.duration))

            self.logger.info(f"开始写入最终文件: {self.output_path}")
            final_video.write_videofile(
                self.output_path,
                codec='libx264',
                audio_codec='aac',
                fps=self.target_fps,
                threads=os.cpu_count(),
                preset='fast',
                bitrate='4000k',
                logger='bar'
            )
            self.logger.info(f"视频输出成功: {self.output_path}")
        except Exception as e:
            self.logger.error(f"处理过程中发生严重错误: {e}", exc_info=True)
            raise
        finally:
            self.logger.info("清理所有视频剪辑资源...")
            self._close_clips(clips_to_concatenate)
            self._close_clips(subtitle_clips)
            if self.digital_clip: 
                self.digital_clip.close()
            if self.material_clip: 
                self.material_clip.close()
            self.logger.info("=" * 50)
            self.logger.info("处理流程结束。")
            self.logger.info("=" * 50)
    
    def _close_clips(self, clips: List[VideoClip]):
        """关闭一组视频剪辑"""
        for clip in clips:
            if clip:
                try:
                    clip.close()
                except Exception:
                    pass

# 简化调用接口
def merge_digital_with_material(
    digital_video: str,
    material_video: str,
    output_video: str,
    subtitles: Optional[str] = None,
    highlight_color: Union[str, List[str]] = None,
    material_percent: Optional[float] = None,
    **kwargs
):
    """
    数字人与素材视频融合处理
    
    :param digital_video: 数字人视频路径
    :param material_video: 素材视频路径
    :param output_video: 输出视频路径
    :param subtitles: 字幕文件路径 (可选)
    :param highlight_color: 高亮颜色 (字符串或列表)
    :param material_percent: 素材视频占比 (0.0-1.0)
    :param kwargs: 其他传递给VideoMerger的参数
    """
    # 处理高亮颜色参数
    if highlight_color:
        if isinstance(highlight_color, str):
            highlight_colors = [highlight_color]
        else:
            highlight_colors = highlight_color
    else:
        highlight_colors = None
    
    # 创建并配置视频合并器
    merger = VideoMerger(
        digital_video_path=digital_video,
        material_video_path=material_video,
        output_path=output_video,
        subtitle_path=subtitles,
        material_percent=material_percent,
        highlight_colors=highlight_colors,
        **kwargs
    )
    
    # 执行处理
    merger.process()