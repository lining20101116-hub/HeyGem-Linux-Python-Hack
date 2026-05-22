import os
import random
import tempfile
import shutil
import cv2
from moviepy.editor import *
from moviepy.config import change_settings
import re
from y_utils.logger import logger as log
from typing import List, Dict, Union, Optional, Tuple

# 可选导入转场引擎
try:
    from video_effects_system.core import TransitionEngine, TransitionConfig, TransitionType, ClipSegment
    TRANSITION_ENGINE_AVAILABLE = True
except ImportError:
    TRANSITION_ENGINE_AVAILABLE = False

class VideoMerger:
    """视频融合处理工具，将数字人视频与素材视频融合为竖屏格式"""
    
    def __init__(self, 
                 digital_video_path: str,
                 material_video_path: str,
                 output_path: str,
                 subtitle_path: Optional[str] = None,
                 font_path: str = "font/wqy-zenhei.ttc",
                 target_resolution: Optional[Tuple[int, int]] = None,  # 修改：默认为 None
                 target_fps: int = 25,
                 material_percent: Optional[float] = None,
                 min_segment_duration: float = 5.0,
                 max_segment_duration: float = 12.0,
                 material_crop_top: float = 0.05,
                 material_crop_bottom: float = 0.15,
                 highlight_colors: List[str] = None,
                 highlight_prob: Optional[float] = None,
                 font_size: int = 102,
                 highlight_font_size_increase: int = 0,
                 font_color: str = "white",
                 stroke_color: str = "white",
                 stroke_width: float = 1.5,
                 log_level: str = "INFO",
                 # 转场配置
                 transition_enabled: bool = False,
                 transition_type: str = "fade",
                 transition_duration: float = 0.5,
                 dm_transition: bool = True,
                 mm_transition: bool = True,
                 output_bitrate: str = '8000k',
                 output_preset: str = 'medium',
                 material_scale_quality: str = 'high',
                 material_max_upscale_ratio: float = 2.0):
        """
        初始化视频融合器
        
        :param digital_video_path: 数字人视频路径
        :param material_video_path: 素材视频路径
        :param output_path: 输出视频路径
        :param subtitle_path: 字幕文件路径 (可选)
        :param font_path: 字体文件路径
        :param target_resolution: 目标分辨率 (宽, 高)，若为 None 则使用数字人视频原始尺寸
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
        :param transition_enabled: 是否启用转场效果
        :param transition_type: 转场类型 (fade/dissolve/wipe/slide/zoom等)
        :param transition_duration: 转场时长(秒)
        :param dm_transition: 数字人↔素材边界是否启用转场
        :param mm_transition: 素材↔素材边界是否启用转场
        """
        # 配置日志
        self.logger = log
        
        # 基本参数
        self.digital_video_path = digital_video_path
        self.material_video_path = material_video_path
        self.output_path = output_path
        self.subtitle_path = subtitle_path
        self.font_path = font_path
        
        # 视频参数
        self.target_resolution = target_resolution  # 可能为 None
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

        # 转场参数
        self.transition_enabled = transition_enabled and TRANSITION_ENGINE_AVAILABLE
        self.transition_type = transition_type
        self.transition_duration = transition_duration
        self.dm_transition = dm_transition
        self.mm_transition = mm_transition

        # 编码质量参数
        self.output_bitrate = output_bitrate
        self.output_preset = output_preset
        self.material_scale_quality = material_scale_quality
        self.material_max_upscale_ratio = material_max_upscale_ratio

        if transition_enabled and not TRANSITION_ENGINE_AVAILABLE:
            self.logger.warning("转场引擎不可用，将使用硬切模式")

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
        """预处理数字人视频：保留原始尺寸作为目标分辨率"""
        try:
            self.logger.info(f"预处理数字人视频: {self.digital_video_path}")
            clip = VideoFileClip(self.digital_video_path)
            self.logger.info(f"原始尺寸: {clip.size}, 时长: {clip.duration:.2f}s, FPS: {clip.fps}")

            # 提取音频
            self.audio = clip.audio

            # 统一帧率
            if clip.fps != self.target_fps:
                self.logger.info(f"调整帧率: {clip.fps} -> {self.target_fps}")
                clip = clip.set_fps(self.target_fps)

            # ✅ 设置目标分辨率为原始尺寸（如果未指定）
            if self.target_resolution is None:
                self.target_resolution = clip.size
                self.logger.info(f"使用数字人视频原始尺寸作为目标分辨率: {self.target_resolution}")
            else:
                # 目标分辨率已指定且与原始不同 → 用 LANCZOS4 高质量缩放
                native_w, native_h = clip.size
                target_w, target_h = self.target_resolution
                if (native_w, native_h) != (target_w, target_h):
                    self.logger.info(
                        f"数字人视频高质量缩放: {native_w}x{native_h} -> {target_w}x{target_h} (LANCZOS4)")
                    def lanczos_resize(frame):
                        return cv2.resize(frame, (target_w, target_h),
                                          interpolation=cv2.INTER_LANCZOS4)
                    clip = clip.fl_image(lanczos_resize)

            # ✅ 自适应字体大小（读取字幕模板配置）
            adaptive_h = self.target_resolution[1]
            try:
                from config_manager import get_caption_style_config
                from video_effects_system.subtitle.subtitle_effects import get_caption_template
                _cap_cfg = get_caption_style_config()
                _template = get_caption_template(_cap_cfg.get('template', 'default'))
                _ratio = _template.font_size_ratio
            except Exception:
                _ratio = 0.040  # default 模板比例
            self.font_size = max(36, int(adaptive_h * _ratio))
            self.highlight_font_size_increase = 0
            self.logger.info(f"自适应字幕字号: {self.font_size}px (高度{adaptive_h}px, 比例{_ratio})")

            return clip
        except Exception as e:
            self.logger.error(f"处理数字人视频失败: {e}", exc_info=True)
            raise
    
    def preprocess_material_video(self) -> VideoClip:
        """预处理素材视频，缩放并居中，添加黑边以适配目标分辨率"""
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

            # 统一帧率
            if clip.fps != self.target_fps:
                self.logger.info(f"调整帧率: {clip.fps} -> {self.target_fps}")
                clip = clip.set_fps(self.target_fps)

            # 保持素材原始播放速度，不对素材做时间拉伸。
            # 后续的片段选择逻辑会在素材不足时自动循环使用素材内容。
            digital_duration = self.digital_clip.duration
            if abs(clip.duration - digital_duration) > 0.01:
                self.logger.info(
                    f"保持素材原速: 素材时长 {clip.duration:.2f}s, 数字人时长 {digital_duration:.2f}s"
                )

            # ✅ 缩放并居中放置于目标分辨率中
            target_w, target_h = self.target_resolution
            clip_ratio = clip.w / clip.h
            target_ratio = target_w / target_h

            # 计算缩放后尺寸（保持宽高比）
            if clip_ratio > target_ratio:
                new_w = target_w
                new_h = int(target_w / clip_ratio)
            else:
                new_h = target_h
                new_w = int(target_h * clip_ratio)

            # 放大倍率上限保护
            src_w, src_h = clip.w, clip.h
            linear_ratio = max(new_w / src_w, new_h / src_h) if src_w > 0 and src_h > 0 else 1.0
            max_ratio = self.material_max_upscale_ratio
            if linear_ratio > max_ratio:
                clamped_w = int(src_w * max_ratio)
                clamped_h = int(src_h * max_ratio)
                # 保持宽高比，取较小值
                if clamped_w / clip_ratio > clamped_h:
                    clamped_w = int(clamped_h * clip_ratio)
                else:
                    clamped_h = int(clamped_w / clip_ratio)
                self.logger.warning(
                    f"素材放大倍率 {linear_ratio:.1f}x 超过上限 {max_ratio:.1f}x，"
                    f"限制缩放: {src_w}x{src_h} -> {clamped_w}x{clamped_h}（原计划 {new_w}x{new_h}）")
                new_w, new_h = clamped_w, clamped_h

            # 智能缩放：根据缩放方向选择最优插值算法
            if (src_w, src_h) == (new_w, new_h):
                self.logger.info(f"素材尺寸匹配，跳过缩放: {src_w}x{src_h}")
                resized_clip = clip
            elif self.material_scale_quality == 'high':
                is_upscale = (new_w * new_h) > (src_w * src_h)
                if is_upscale:
                    interp = cv2.INTER_LANCZOS4
                    method = 'LANCZOS4'
                else:
                    interp = cv2.INTER_AREA
                    method = 'AREA'
                self.logger.info(
                    f"素材智能缩放: {src_w}x{src_h} -> {new_w}x{new_h} ({method}, "
                    f"{'放大' if is_upscale else '缩小'} {abs(new_w*new_h - src_w*src_h)/(src_w*src_h)*100:.0f}%)")
                _new_w, _new_h = new_w, new_h
                _interp = interp
                def material_smart_resize(frame):
                    return cv2.resize(frame, (_new_w, _new_h), interpolation=_interp)
                resized_clip = clip.fl_image(material_smart_resize)
            else:
                self.logger.info(f"素材缩放(legacy): {src_w}x{src_h} -> {new_w}x{new_h}")
                resized_clip = clip.resize(width=new_w, height=new_h)

            background = ColorClip(size=self.target_resolution, color=(0, 0, 0), duration=clip.duration)

            x_pos = (target_w - new_w) // 2
            y_pos = (target_h - new_h) // 2

            final_clip = CompositeVideoClip([
                background.set_duration(resized_clip.duration),
                resized_clip.set_position((x_pos, y_pos))
            ])
            self.logger.info(f"素材视频处理完成 -> 放置尺寸: {new_w}x{new_h}, 位置: ({x_pos}, {y_pos})")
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
        # 注意：跳过第一个片段(segments[0])，确保开头始终是数字人
        while material_duration < target_material_duration:
            # 从第二个片段开始选择，保护第一个数字人片段
            digital_segments = [s for s in segments[1:] if s['type'] == 'digital']
            if not digital_segments:
                break
            longest_digital_seg = max(digital_segments, key=lambda s: s['end'] - s['start'])
            longest_digital_seg['type'] = 'material'
            material_duration += (longest_digital_seg['end'] - longest_digital_seg['start'])

        while material_duration > target_material_duration:
            # 从第二个片段开始选择，保护第一个数字人片段
            material_segments = [s for s in segments[1:] if s['type'] == 'material']
            if not material_segments:
                break
            shortest_material_seg = min(material_segments, key=lambda s: s['end'] - s['start'])
            shortest_material_seg['type'] = 'digital'
            material_duration -= (shortest_material_seg['end'] - shortest_material_seg['start'])

        self.logger.info(f"创建了 {len(segments)} 个视频片段。")
        if total_duration > 0:
            self.logger.info(f"目标素材占比: {self.material_percent*100:.1f}%, 实际素材占比: {material_duration/total_duration*100:.1f}%")
        return segments
    
    def _extract_material_segment(self, duration: float, material_time_cursor: float) -> Tuple[Optional[VideoClip], float]:
        """Extract a material clip segment, looping source content when needed."""
        source_clip = self.material_clip
        if not source_clip or duration <= 0:
            return None, material_time_cursor

        material_start = material_time_cursor
        material_end = material_start + duration

        if material_end > source_clip.duration:
            remaining = duration
            temp_clips = []

            if source_clip.duration > material_start:
                first_part_duration = source_clip.duration - material_start
                temp_clips.append(source_clip.subclip(material_start, source_clip.duration))
                remaining -= first_part_duration

            while remaining > 0:
                segment_duration = min(remaining, source_clip.duration)
                temp_clips.append(source_clip.subclip(0, segment_duration))
                remaining -= segment_duration

            if len(temp_clips) > 1:
                clip = concatenate_videoclips(temp_clips, method="compose")
            elif temp_clips:
                clip = temp_clips[0]
            else:
                return None, material_time_cursor

            material_time_cursor = (material_time_cursor + duration) % source_clip.duration
            return clip, material_time_cursor

        clip = source_clip.subclip(material_start, material_end)
        material_time_cursor = (material_time_cursor + duration) % source_clip.duration
        return clip, material_time_cursor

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
        """始终返回单一段落，无高亮、无分段"""
        return [{
            'text': text,
            'fontsize': self.font_size,
            'color': self.font_color
        }]
    
    def create_subtitle_clips(self, subtitles: List[Dict]) -> List[VideoClip]:
        """创建字幕clip，分辨率自适应字号+自动换行+安全底部边距"""
        subtitle_clips = []
        if not subtitles:
            return subtitle_clips

        # 去重叠处理
        sorted_subtitles = sorted(subtitles, key=lambda x: x['start'])
        processed_subtitles = []
        for sub in sorted_subtitles:
            start, end = sub['start'], sub['end']
            if not processed_subtitles:
                processed_subtitles.append(sub)
                continue
            last = processed_subtitles[-1]
            if start >= last['end']:
                processed_subtitles.append(sub)
            else:
                adjusted_start = max(start, last['end'])
                if adjusted_start < end:
                    adjusted_sub = sub.copy()
                    adjusted_sub['start'] = adjusted_start
                    processed_subtitles.append(adjusted_sub)

        self.logger.info(f"原始字幕 {len(subtitles)} 条，去重叠后保留 {len(processed_subtitles)} 条")

        # 安全边距：左右各留 5%，底部留 8%
        vid_w, vid_h = self.target_resolution
        text_max_width = int(vid_w * 0.90)
        bottom_margin = int(vid_h * 0.08)

        for sub_info in processed_subtitles:
            text = sub_info['text'].strip()
            if not text:
                continue

            try:
                # method='caption' 允许 ImageMagick 自动换行
                clip = TextClip(
                    text,
                    font=self.font_path,
                    fontsize=self.font_size,
                    color=self.font_color,
                    stroke_color=self.stroke_color,
                    stroke_width=self.stroke_width,
                    method='caption',
                    size=(text_max_width, None),
                    align='center'
                )

                # 底部居中，不贴边
                y_pos = vid_h - bottom_margin - clip.h
                clip = clip.set_position(('center', y_pos))
                clip = clip.set_start(sub_info['start']).set_duration(sub_info['end'] - sub_info['start'])

                subtitle_clips.append(clip)

            except Exception as e:
                self.logger.error(f"创建字幕失败: '{text}' | {e}", exc_info=False)

        return subtitle_clips
    
    def process(self):
        """执行视频融合处理"""
        self.logger.info("=" * 50)
        self.logger.info("开始视频动态融合处理 (使用数字人原始尺寸)")
        clips_to_concatenate = []
        subtitle_clips = []

        try:
            # 预处理视频
            self.digital_clip = self.preprocess_digital_video()
            self.material_clip = self.preprocess_material_video()
            
            # 获取视频总时长
            video_duration = self.audio.duration if self.audio else self.digital_clip.duration
            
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
                    safe_end = min(end, self.digital_clip.duration)
                    if start >= safe_end:
                        continue
                    clip = self.digital_clip.subclip(start, safe_end)
                    clips_to_concatenate.append(clip)
                else:
                    if self.material_clip:
                        clip, material_time_cursor = self._extract_material_segment(duration, material_time_cursor)
                        if clip:
                            clips_to_concatenate.append(clip)
                    else:
                        self.logger.warning(f"素材视频不可用，使用数字人视频替代 {start:.2f}s-{end:.2f}s")
                        clip = self.digital_clip.subclip(start, end)
                        clips_to_concatenate.append(clip)

            if not clips_to_concatenate:
                raise ValueError("未能生成任何视频片段，程序终止。")

            self.logger.info(f"拼接 {len(clips_to_concatenate)} 个视频片段...")

            # 转场处理分支
            if self.transition_enabled and len(clips_to_concatenate) > 1:
                base_video = self._merge_with_transitions(clips_to_concatenate, segments)
            else:
                base_video = concatenate_videoclips(clips_to_concatenate, method="compose")

            # 处理字幕
            subtitles = self.parse_srt()
            if subtitles:
                subtitle_clips = self.create_subtitle_clips(subtitles)

            self.logger.info("组合视频轨道和字幕轨道...")
            final_video = CompositeVideoClip([base_video] + subtitle_clips)
            #final_video = final_video.set_audio(self.audio)

            if self.audio:
                self.logger.info("设置最终音频...")
                final_video = final_video.set_audio(self.audio.subclip(0, final_video.duration))
            # ✅ 额外防护：强制视频时长匹配音频
            if self.audio and final_video.duration > self.audio.duration:
                self.logger.warning(f"视频超长 {self.audio.duration}s → 裁剪至音频长度")
                final_video = final_video.subclip(0, self.audio.duration)
            self.logger.info(f"开始写入最终文件: {self.output_path}")
            final_video.write_videofile(
                self.output_path,
                codec='libx264',
                audio_codec='aac',
                fps=self.target_fps,
                threads=4,
                preset=self.output_preset,
                bitrate=self.output_bitrate,
                logger=None
            )
            self.logger.info(f"视频输出成功: {self.output_path}")
        except Exception as e:
            self.logger.error(f"处理过程中发生严重错误: {e}", exc_info=True)
            raise
        finally:
            self.logger.info("清理所有视频剪辑资源...")
            self._close_clips(clips_to_concatenate)
            self._close_clips(subtitle_clips)
            if 'final_video' in locals():
                try:
                    final_video.close()
                except Exception:
                    pass
            if 'base_video' in locals():
                try:
                    base_video.close()
                except Exception:
                    pass
            if self.digital_clip:
                try:
                    self.digital_clip.close()
                except Exception:
                    pass
            if self.material_clip:
                try:
                    self.material_clip.close()
                except Exception:
                    pass
            # 清理转场临时目录
            if 'base_video' in locals() and hasattr(base_video, '_temp_transition_dir'):
                try:
                    shutil.rmtree(base_video._temp_transition_dir)
                    self.logger.debug("已清理转场临时目录")
                except Exception:
                    pass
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

    def _merge_with_transitions(
        self,
        clips: List[VideoClip],
        segments: List[Dict]
    ) -> VideoClip:
        """
        使用转场效果合并视频片段

        Args:
            clips: MoviePy视频片段列表
            segments: 片段信息列表 [{"start": 0, "end": 5, "type": "digital"}, ...]

        Returns:
            合并后的VideoClip
        """
        self.logger.info(f"启用转场效果: {self.transition_type}, 时长: {self.transition_duration}s")

        # 创建临时目录
        temp_dir = tempfile.mkdtemp(prefix="video_transition_")
        temp_files = []

        try:
            # 导出每个片段到临时文件
            self.logger.info(f"导出 {len(clips)} 个片段到临时文件...")
            for i, clip in enumerate(clips):
                temp_path = os.path.join(temp_dir, f"segment_{i:03d}.mp4")
                clip.write_videofile(
                    temp_path,
                    codec='libx264',
                    audio_codec='aac',
                    fps=self.target_fps,
                    threads=4,
                    preset=self.output_preset,
                    bitrate=self.output_bitrate,
                    logger=None,
                    verbose=False
                )
                temp_files.append(temp_path)
                self.logger.debug(f"导出片段 {i+1}/{len(clips)}: {temp_path}")

            # 构建ClipSegment列表
            clip_segments = []
            for i, (temp_path, seg_info) in enumerate(zip(temp_files, segments)):
                clip_seg = ClipSegment(
                    path=temp_path,
                    start=seg_info['start'],
                    end=seg_info['end'],
                    segment_type=seg_info['type']
                )
                clip_segments.append(clip_seg)

            # 生成转场配置列表
            transitions = []
            for i in range(len(clip_segments) - 1):
                seg_a = clip_segments[i]
                seg_b = clip_segments[i + 1]

                type_a = seg_a.segment_type
                type_b = seg_b.segment_type

                # 判断边界类型并决定是否应用转场
                is_dm_boundary = type_a != type_b
                is_mm_boundary = type_a == 'material' and type_b == 'material'

                should_apply = False
                if is_dm_boundary and self.dm_transition:
                    should_apply = True
                elif is_mm_boundary and self.mm_transition:
                    should_apply = True

                if should_apply:
                    try:
                        trans_type = TransitionType(self.transition_type)
                    except ValueError:
                        trans_type = TransitionType.FADE

                    trans_config = TransitionConfig(
                        transition_type=trans_type,
                        duration=self.transition_duration
                    )
                else:
                    # 不应用转场，使用0时长fade（硬切）
                    trans_config = TransitionConfig(
                        transition_type=TransitionType.FADE,
                        duration=0.0
                    )

                transitions.append(trans_config)

            # 使用TransitionEngine合并
            self.logger.info("使用转场引擎合并片段...")
            engine = TransitionEngine()
            merged_path = os.path.join(temp_dir, "merged_with_transitions.mp4")

            success = engine.merge_clips_with_transitions(
                clips=clip_segments,
                transitions=transitions,
                output_path=merged_path
            )

            if not success or not os.path.exists(merged_path):
                self.logger.warning("转场合并失败，回退到硬切模式")
                return concatenate_videoclips(clips, method="compose")

            # 加载合并结果
            self.logger.info("加载转场合并结果...")
            merged_clip = VideoFileClip(merged_path)

            # 保留临时目录引用以便后续清理
            merged_clip._temp_transition_dir = temp_dir

            return merged_clip

        except Exception as e:
            self.logger.error(f"转场处理失败: {e}", exc_info=True)
            self.logger.warning("回退到硬切模式")
            # 清理临时文件
            try:
                shutil.rmtree(temp_dir)
            except Exception:
                pass
            return concatenate_videoclips(clips, method="compose")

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
    :param kwargs: 其他传递给VideoMerger的参数，包括:
        - transition_enabled: 是否启用转场效果 (默认False)
        - transition_type: 转场类型 (fade/dissolve/wipe等，默认fade)
        - transition_duration: 转场时长秒数 (默认0.5)
        - dm_transition: 数字人↔素材边界是否转场 (默认True)
        - mm_transition: 素材↔素材边界是否转场 (默认True)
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
        **kwargs  # 包括 target_resolution, output_bitrate, output_preset 等
    )
    
    # 执行处理
    merger.process()


# 在你的 VideoMerger 类代码文件末尾添加以下内容：

def main():
    """简单测试函数"""
    print("开始测试视频融合处理...")
    
    # 测试文件路径
    digital_video = "83e01c305ff42997caae050dee8a5ada.mp4"
    material_video = "e07ef1889ccb1e615ada88b2f253c284.mp4"
    output_video = "test_output.mp4"
    
    # 检查文件是否存在
    import os
    if not os.path.exists(digital_video):
        print(f"错误: 数字人视频文件不存在: {digital_video}")
        return
    if not os.path.exists(material_video):
        print(f"错误: 素材视频文件不存在: {material_video}")
        return
    
    try:
        # 执行视频融合处理
        merge_digital_with_material(
            digital_video=digital_video,
            material_video=material_video,
            output_video=output_video,
            material_percent=0.75,  # 素材占比35%
            target_fps=25,
            min_segment_duration=5.0,
            max_segment_duration=12.0,
            material_crop_top=0.05,
            material_crop_bottom=0.15
        )
        print(f"测试完成! 输出文件: {output_video}")
        
    except Exception as e:
        print(f"测试过程中发生错误: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
