"""
字幕渲染器 (Subtitle Renderer)
==============================

基于Pillow的字幕帧渲染器，支持多种动画效果
"""

import os
import random
import subprocess
import math
from dataclasses import dataclass, field
from typing import List, Tuple, Optional
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from .subtitle_effects import (
    SubtitleEffectType, SubtitlePosition, SubtitleStyle,
    SubtitleSegment, PRESET_STYLES,
    CaptionTemplate, CAPTION_TEMPLATES, get_caption_template
)

try:
    from y_utils.logger import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("subtitle_renderer")


@dataclass
class SubtitleConfig:
    """字幕渲染配置"""
    width: int = 1080                # 视频宽度
    height: int = 1920               # 视频高度
    fps: int = 30                    # 帧率
    margin_bottom: int = 200         # 底部边距
    margin_top: int = 150            # 顶部边距
    default_style: str = "douyin_white"  # 默认样式


class FontManager:
    """字体管理器"""

    # 字体搜索路径（含 WSL 和项目本地目录）
    FONT_PATHS = [
        "C:/Windows/Fonts/",
        "/mnt/c/Windows/Fonts/",
        "/usr/share/fonts/",
        "/usr/share/fonts/truetype/wqy/",
        "/usr/share/fonts/truetype/droid/",
        "/System/Library/Fonts/",
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "font"),
        os.path.dirname(__file__),
    ]

    # 常用中文字体（按优先级排列）
    CHINESE_FONTS = [
        "wqy-zenhei.ttc",          # 文泉驿正黑（WSL/Linux 常见）
        "msyh.ttc",                 # 微软雅黑
        "simhei.ttf",               # 黑体
        "simsun.ttc",               # 宋体
        "DroidSansFallbackFull.ttf",# Droid Sans CJK
        "NotoSansCJK-Regular.ttc",
        "PingFang.ttc",
        "STHeiti-Light.ttc",
    ]

    _font_cache: dict = {}

    @classmethod
    def find_font(cls, font_name: str) -> Optional[str]:
        """查找字体文件路径"""
        # 如果是完整路径且存在
        if os.path.exists(font_name):
            return font_name

        # 在搜索路径中查找
        for base_path in cls.FONT_PATHS:
            font_path = os.path.join(base_path, font_name)
            if os.path.exists(font_path):
                return font_path

        return None

    @classmethod
    def get_font(cls, font_name: str, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
        """获取字体对象（带缓存）"""
        cache_key = f"{font_name}_{size}_{bold}"
        if cache_key in cls._font_cache:
            return cls._font_cache[cache_key]

        # 查找字体
        font_path = cls.find_font(font_name)
        if not font_path:
            # 尝试其他中文字体
            for alt_font in cls.CHINESE_FONTS:
                font_path = cls.find_font(alt_font)
                if font_path:
                    break

        try:
            if font_path:
                font = ImageFont.truetype(font_path, size)
            else:
                logger.warning(f"未找到字体 {font_name}，使用默认字体")
                font = ImageFont.load_default()
        except Exception as e:
            logger.warning(f"加载字体失败: {e}，使用默认字体")
            font = ImageFont.load_default()

        cls._font_cache[cache_key] = font
        return font


class SubtitleRenderer:
    """
    字幕渲染器

    功能:
    1. 使用Pillow渲染字幕帧
    2. 支持多种动画效果
    3. 输出PNG序列或直接与视频合成
    """

    def __init__(self, config: SubtitleConfig = None):
        """初始化渲染器"""
        self.config = config or SubtitleConfig()
        self.font_manager = FontManager()

    def render_subtitle_overlay(
        self,
        video_path: str,
        segments: List[SubtitleSegment],
        output_path: str,
        ffmpeg_path: str = 'ffmpeg'
    ) -> Tuple[bool, str]:
        """
        将字幕叠加到视频上

        Args:
            video_path: 输入视频路径
            segments: 字幕片段列表
            output_path: 输出视频路径
            ffmpeg_path: FFmpeg路径

        Returns:
            (success, message)
        """
        if not segments:
            logger.info("[字幕] 无字幕片段，直接复制视频")
            import shutil
            shutil.copy(video_path, output_path)
            return True, "无字幕需要渲染"

        try:
            # 创建临时目录存放字幕帧
            temp_dir = os.path.join(os.path.dirname(output_path), "subtitle_frames")
            os.makedirs(temp_dir, exist_ok=True)

            # 渲染所有字幕帧
            frame_info = self._render_all_subtitle_frames(segments, temp_dir)

            if not frame_info:
                logger.warning("[字幕] 未生成字幕帧")
                import shutil
                shutil.copy(video_path, output_path)
                return True, "字幕帧为空"

            # 使用FFmpeg叠加字幕帧到视频
            success, msg = self._overlay_frames_to_video(
                video_path, frame_info, output_path, ffmpeg_path
            )

            # 清理临时文件
            self._cleanup_temp_dir(temp_dir)

            return success, msg

        except Exception as e:
            logger.error(f"[字幕] 渲染失败: {e}")
            return False, str(e)

    def _render_all_subtitle_frames(
        self,
        segments: List[SubtitleSegment],
        temp_dir: str
    ) -> List[dict]:
        """
        渲染所有字幕帧

        Returns:
            帧信息列表 [{"path": ..., "start": ..., "end": ...}, ...]
        """
        frame_info = []

        for seg_idx, segment in enumerate(segments):
            logger.info(f"[字幕] 渲染片段 {seg_idx+1}/{len(segments)}: {segment.text[:20]}...")

            # 根据特效类型渲染
            if segment.effect_type == SubtitleEffectType.STATIC:
                # 静态字幕 - 生成单帧
                frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}.png")
                self._render_static_frame(segment, frame_path)
                frame_info.append({
                    "path": frame_path,
                    "start": segment.start_time,
                    "end": segment.end_time,
                    "type": "static"
                })

            elif segment.effect_type == SubtitleEffectType.OUTLINE:
                # 描边字幕 - 单帧
                frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}.png")
                self._render_outline_frame(segment, frame_path)
                frame_info.append({
                    "path": frame_path,
                    "start": segment.start_time,
                    "end": segment.end_time,
                    "type": "static"
                })

            elif segment.effect_type == SubtitleEffectType.POP_IN:
                # 弹出效果 - 多帧序列
                frames = self._render_pop_in_sequence(segment, temp_dir, seg_idx)
                frame_info.extend(frames)

            elif segment.effect_type == SubtitleEffectType.SHAKE:
                # 震动效果 - 多帧序列
                frames = self._render_shake_sequence(segment, temp_dir, seg_idx)
                frame_info.extend(frames)

            elif segment.effect_type == SubtitleEffectType.ENERGY:
                # 能量字效果 - 单帧（带发光）
                frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}.png")
                self._render_energy_frame(segment, frame_path)
                frame_info.append({
                    "path": frame_path,
                    "start": segment.start_time,
                    "end": segment.end_time,
                    "type": "static"
                })

            elif segment.effect_type == SubtitleEffectType.FADE:
                # 渐显渐隐 - 多帧序列
                frames = self._render_fade_sequence(segment, temp_dir, seg_idx)
                frame_info.extend(frames)

            elif segment.effect_type == SubtitleEffectType.STRETCH:
                # 拉伸效果 - 多帧序列
                frames = self._render_stretch_sequence(segment, temp_dir, seg_idx)
                frame_info.extend(frames)

            elif segment.effect_type == SubtitleEffectType.TYPEWRITER:
                # 打字机效果 - 多帧序列
                frames = self._render_typewriter_sequence(segment, temp_dir, seg_idx)
                frame_info.extend(frames)

            elif segment.effect_type == SubtitleEffectType.SLIDE_IN:
                # 滑入效果 - 多帧序列
                frames = self._render_slide_in_sequence(segment, temp_dir, seg_idx)
                frame_info.extend(frames)

            elif segment.effect_type == SubtitleEffectType.KARAOKE:
                # 卡拉OK效果 - 多帧序列
                frames = self._render_karaoke_sequence(segment, temp_dir, seg_idx)
                frame_info.extend(frames)

            elif segment.effect_type == SubtitleEffectType.WAVE:
                # 波浪效果 - 多帧序列
                frames = self._render_wave_sequence(segment, temp_dir, seg_idx)
                frame_info.extend(frames)

            elif segment.effect_type == SubtitleEffectType.RAINBOW:
                # 彩虹效果 - 多帧序列
                frames = self._render_rainbow_sequence(segment, temp_dir, seg_idx)
                frame_info.extend(frames)

            elif segment.effect_type == SubtitleEffectType.ENERGY_PULSE:
                # 能量波动效果 - 多帧序列
                frames = self._render_energy_pulse_sequence(segment, temp_dir, seg_idx)
                frame_info.extend(frames)

            else:
                # 默认使用描边
                frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}.png")
                self._render_outline_frame(segment, frame_path)
                frame_info.append({
                    "path": frame_path,
                    "start": segment.start_time,
                    "end": segment.end_time,
                    "type": "static"
                })

        return frame_info

    def _render_static_frame(self, segment: SubtitleSegment, output_path: str):
        """渲染静态字幕帧"""
        frame = self._create_transparent_frame()
        draw = ImageDraw.Draw(frame)

        style = segment.style
        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)

        # 计算文字位置
        x, y = self._calculate_text_position(segment, font)

        # 绘制文字
        draw.text((x, y), segment.text, font=font, fill=(*style.font_color, 255))

        frame.save(output_path, "PNG")

    def _render_outline_frame(self, segment: SubtitleSegment, output_path: str):
        """渲染描边字幕帧"""
        frame = self._create_transparent_frame()
        draw = ImageDraw.Draw(frame)

        style = segment.style
        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)

        # 计算文字位置
        x, y = self._calculate_text_position(segment, font)

        # 绘制描边（8方向）
        stroke_w = style.stroke_width
        stroke_color = (*style.stroke_color, 255)
        for dx in range(-stroke_w, stroke_w + 1):
            for dy in range(-stroke_w, stroke_w + 1):
                if dx != 0 or dy != 0:
                    draw.text((x + dx, y + dy), segment.text, font=font, fill=stroke_color)

        # 绘制主文字
        draw.text((x, y), segment.text, font=font, fill=(*style.font_color, 255))

        frame.save(output_path, "PNG")

    def _render_energy_frame(self, segment: SubtitleSegment, output_path: str):
        """渲染能量字帧（带发光效果）"""
        style = segment.style
        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)

        # 计算文字位置
        x, y = self._calculate_text_position(segment, font)

        # 创建发光层
        glow_frame = self._create_transparent_frame()
        glow_draw = ImageDraw.Draw(glow_frame)

        glow_color = style.glow_color or style.font_color
        glow_radius = style.glow_radius

        # 绘制多层发光
        for i in range(3, 0, -1):
            alpha = int(80 / i)
            glow_draw.text(
                (x, y), segment.text, font=font,
                fill=(*glow_color, alpha)
            )

        # 模糊发光层
        glow_frame = glow_frame.filter(ImageFilter.GaussianBlur(glow_radius))

        # 创建主帧
        main_frame = self._create_transparent_frame()
        main_draw = ImageDraw.Draw(main_frame)

        # 绘制描边
        stroke_w = style.stroke_width
        stroke_color = (*style.stroke_color, 255)
        for dx in range(-stroke_w, stroke_w + 1):
            for dy in range(-stroke_w, stroke_w + 1):
                if dx != 0 or dy != 0:
                    main_draw.text((x + dx, y + dy), segment.text, font=font, fill=stroke_color)

        # 绘制主文字
        main_draw.text((x, y), segment.text, font=font, fill=(*style.font_color, 255))

        # 合并发光层和主帧
        result = Image.alpha_composite(glow_frame, main_frame)
        result.save(output_path, "PNG")

    def _render_pop_in_sequence(
        self,
        segment: SubtitleSegment,
        temp_dir: str,
        seg_idx: int
    ) -> List[dict]:
        """渲染弹出效果序列"""
        frames = []
        style = segment.style
        duration = segment.duration
        fps = self.config.fps

        # 弹出动画持续0.3秒
        pop_duration = min(0.3, duration * 0.3)
        pop_frames = int(pop_duration * fps)
        hold_frames = int((duration - pop_duration) * fps)

        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)
        base_x, base_y = self._calculate_text_position(segment, font)

        # 弹出阶段
        for i in range(pop_frames):
            progress = i / pop_frames
            # 弹性缓动
            scale = 0.5 + 0.5 * self._ease_out_back(progress)
            current_size = int(style.font_size * scale)

            frame = self._create_transparent_frame()
            draw = ImageDraw.Draw(frame)

            scaled_font = self.font_manager.get_font(style.font_name, current_size, style.bold)

            # 调整位置使文字居中放大
            bbox = draw.textbbox((0, 0), segment.text, font=scaled_font)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]

            orig_bbox = draw.textbbox((0, 0), segment.text, font=font)
            orig_w = orig_bbox[2] - orig_bbox[0]
            orig_h = orig_bbox[3] - orig_bbox[1]

            x = base_x + (orig_w - text_w) // 2
            y = base_y + (orig_h - text_h) // 2

            # 绘制描边和文字
            stroke_w = max(1, int(style.stroke_width * scale))
            for dx in range(-stroke_w, stroke_w + 1):
                for dy in range(-stroke_w, stroke_w + 1):
                    if dx != 0 or dy != 0:
                        draw.text((x + dx, y + dy), segment.text, font=scaled_font,
                                  fill=(*style.stroke_color, 255))
            draw.text((x, y), segment.text, font=scaled_font, fill=(*style.font_color, 255))

            frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_pop_{i:04d}.png")
            frame.save(frame_path, "PNG")

            frame_time = segment.start_time + i / fps
            frames.append({
                "path": frame_path,
                "start": frame_time,
                "end": frame_time + 1.0 / fps,
                "type": "animated"
            })

        # 保持阶段 - 使用静态帧
        if hold_frames > 0:
            static_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_hold.png")
            self._render_outline_frame(segment, static_path)
            frames.append({
                "path": static_path,
                "start": segment.start_time + pop_duration,
                "end": segment.end_time,
                "type": "static"
            })

        return frames

    def _render_shake_sequence(
        self,
        segment: SubtitleSegment,
        temp_dir: str,
        seg_idx: int
    ) -> List[dict]:
        """渲染震动效果序列"""
        frames = []
        style = segment.style
        duration = segment.duration
        fps = self.config.fps
        total_frames = int(duration * fps)

        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)
        base_x, base_y = self._calculate_text_position(segment, font)

        # 震动幅度
        shake_amplitude = segment.params.get('shake_amplitude', 5)

        for i in range(min(total_frames, 90)):  # 最多渲染90帧（3秒）
            frame = self._create_transparent_frame()
            draw = ImageDraw.Draw(frame)

            # 随机偏移
            offset_x = random.randint(-shake_amplitude, shake_amplitude)
            offset_y = random.randint(-shake_amplitude // 2, shake_amplitude // 2)

            x = base_x + offset_x
            y = base_y + offset_y

            # 绘制描边和文字
            stroke_w = style.stroke_width
            for dx in range(-stroke_w, stroke_w + 1):
                for dy in range(-stroke_w, stroke_w + 1):
                    if dx != 0 or dy != 0:
                        draw.text((x + dx, y + dy), segment.text, font=font,
                                  fill=(*style.stroke_color, 255))
            draw.text((x, y), segment.text, font=font, fill=(*style.font_color, 255))

            frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_shake_{i:04d}.png")
            frame.save(frame_path, "PNG")

            frame_time = segment.start_time + i / fps
            frames.append({
                "path": frame_path,
                "start": frame_time,
                "end": frame_time + 1.0 / fps,
                "type": "animated"
            })

        return frames

    def _render_fade_sequence(
        self,
        segment: SubtitleSegment,
        temp_dir: str,
        seg_idx: int
    ) -> List[dict]:
        """渲染渐显渐隐效果序列"""
        frames = []
        style = segment.style
        duration = segment.duration
        fps = self.config.fps

        # 淡入淡出各占10%时间
        fade_duration = min(0.3, duration * 0.1)
        fade_frames = int(fade_duration * fps)

        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)
        x, y = self._calculate_text_position(segment, font)

        # 淡入阶段
        for i in range(fade_frames):
            alpha = int(255 * (i / fade_frames))

            frame = self._create_transparent_frame()
            draw = ImageDraw.Draw(frame)

            # 绘制带透明度的文字
            stroke_w = style.stroke_width
            for dx in range(-stroke_w, stroke_w + 1):
                for dy in range(-stroke_w, stroke_w + 1):
                    if dx != 0 or dy != 0:
                        draw.text((x + dx, y + dy), segment.text, font=font,
                                  fill=(*style.stroke_color, alpha))
            draw.text((x, y), segment.text, font=font, fill=(*style.font_color, alpha))

            frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_fadein_{i:04d}.png")
            frame.save(frame_path, "PNG")

            frame_time = segment.start_time + i / fps
            frames.append({
                "path": frame_path,
                "start": frame_time,
                "end": frame_time + 1.0 / fps,
                "type": "animated"
            })

        # 保持阶段
        hold_start = segment.start_time + fade_duration
        hold_end = segment.end_time - fade_duration
        if hold_end > hold_start:
            static_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_hold.png")
            self._render_outline_frame(segment, static_path)
            frames.append({
                "path": static_path,
                "start": hold_start,
                "end": hold_end,
                "type": "static"
            })

        # 淡出阶段
        for i in range(fade_frames):
            alpha = int(255 * (1 - i / fade_frames))

            frame = self._create_transparent_frame()
            draw = ImageDraw.Draw(frame)

            stroke_w = style.stroke_width
            for dx in range(-stroke_w, stroke_w + 1):
                for dy in range(-stroke_w, stroke_w + 1):
                    if dx != 0 or dy != 0:
                        draw.text((x + dx, y + dy), segment.text, font=font,
                                  fill=(*style.stroke_color, alpha))
            draw.text((x, y), segment.text, font=font, fill=(*style.font_color, alpha))

            frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_fadeout_{i:04d}.png")
            frame.save(frame_path, "PNG")

            frame_time = hold_end + i / fps
            frames.append({
                "path": frame_path,
                "start": frame_time,
                "end": frame_time + 1.0 / fps,
                "type": "animated"
            })

        return frames

    def _overlay_frames_to_video(
        self,
        video_path: str,
        frame_info: List[dict],
        output_path: str,
        ffmpeg_path: str
    ) -> Tuple[bool, str]:
        """使用FFmpeg将字幕帧叠加到视频（支持多个字幕）"""

        try:
            if not frame_info:
                logger.warning("[字幕] 无字幕帧")
                import shutil
                shutil.copy(video_path, output_path)
                return True, "无字幕帧"

            # 限制同时处理的字幕数量（避免FFmpeg命令过长）
            MAX_OVERLAYS = 50
            frames_to_use = frame_info[:MAX_OVERLAYS]

            if len(frame_info) > MAX_OVERLAYS:
                logger.warning(f"[字幕] 字幕帧过多（{len(frame_info)}），只使用前{MAX_OVERLAYS}个")

            # 构建FFmpeg命令
            cmd = [ffmpeg_path, '-y', '-i', video_path]

            # 添加所有字幕图片作为输入
            for frame in frames_to_use:
                cmd.extend(['-i', frame["path"]])

            # 构建filter_complex
            # 格式: [0:v][1:v]overlay=...[tmp1];[tmp1][2:v]overlay=...[tmp2];...
            filter_parts = []
            input_label = "[0:v]"

            for i, frame in enumerate(frames_to_use):
                start = frame["start"]
                end = frame["end"]
                input_idx = i + 1  # 字幕图片从输入1开始

                if i == len(frames_to_use) - 1:
                    # 最后一个输出为 [outv]
                    output_label = "[outv]"
                else:
                    output_label = f"[tmp{i}]"

                overlay_filter = (
                    f"{input_label}[{input_idx}:v]"
                    f"overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'"
                    f"{output_label}"
                )
                filter_parts.append(overlay_filter)
                input_label = output_label

            filter_complex = ";".join(filter_parts)

            cmd.extend([
                '-filter_complex', filter_complex,
                '-map', '[outv]',
                '-map', '0:a?',
                '-c:v', 'libx264',
                '-preset', 'fast',
                '-crf', '18',
                '-c:a', 'copy',
                '-pix_fmt', 'yuv420p',
                '-movflags', '+faststart',
                output_path
            ])

            logger.info(f"[字幕] 开始叠加 {len(frames_to_use)} 个字幕帧...")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600
            )

            if result.returncode == 0:
                return True, f"成功叠加 {len(frames_to_use)} 个字幕"
            else:
                logger.error(f"[字幕] FFmpeg错误: {result.stderr[:500]}")
                return False, f"FFmpeg错误: {result.stderr[:200]}"

        except subprocess.TimeoutExpired:
            return False, "字幕叠加超时"
        except Exception as e:
            logger.error(f"[字幕] 叠加异常: {e}")
            return False, str(e)

    def _create_transparent_frame(self) -> Image.Image:
        """创建透明背景帧"""
        return Image.new('RGBA', (self.config.width, self.config.height), (0, 0, 0, 0))

    def _calculate_text_position(
        self,
        segment: SubtitleSegment,
        font: ImageFont.FreeTypeFont
    ) -> Tuple[int, int]:
        """计算文字位置"""
        # 创建临时draw对象计算文字尺寸
        temp_img = Image.new('RGBA', (1, 1))
        temp_draw = ImageDraw.Draw(temp_img)
        bbox = temp_draw.textbbox((0, 0), segment.text, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]

        if segment.position == SubtitlePosition.CUSTOM and segment.custom_position:
            return segment.custom_position

        # 水平居中
        x = (self.config.width - text_w) // 2

        # 垂直位置
        if segment.position == SubtitlePosition.TOP:
            y = self.config.margin_top
        elif segment.position == SubtitlePosition.CENTER:
            y = (self.config.height - text_h) // 2
        else:  # BOTTOM
            y = self.config.height - self.config.margin_bottom - text_h

        return x, y

    def _ease_out_back(self, t: float) -> float:
        """弹性缓动函数"""
        c1 = 1.70158
        c3 = c1 + 1
        return 1 + c3 * pow(t - 1, 3) + c1 * pow(t - 1, 2)

    def _ease_out_cubic(self, t: float) -> float:
        """立方缓出函数"""
        return 1 - pow(1 - t, 3)

    def _ease_in_out_quad(self, t: float) -> float:
        """二次缓入缓出函数"""
        if t < 0.5:
            return 2 * t * t
        return 1 - pow(-2 * t + 2, 2) / 2

    def _render_stretch_sequence(
        self,
        segment: SubtitleSegment,
        temp_dir: str,
        seg_idx: int
    ) -> List[dict]:
        """
        渲染拉伸效果序列
        - 前20%：垂直压缩恢复 (scale_y: 0.3 -> 1.0)
        - 中间60%：正常显示
        - 后20%：水平拉伸消失 (scale_x: 1.0 -> 2.0, alpha: 255 -> 0)
        """
        frames = []
        style = segment.style
        duration = segment.duration
        fps = self.config.fps

        # 时间分配
        stretch_in_duration = duration * 0.2
        hold_duration = duration * 0.6
        stretch_out_duration = duration * 0.2

        stretch_in_frames = max(1, int(stretch_in_duration * fps))
        stretch_out_frames = max(1, int(stretch_out_duration * fps))

        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)
        base_x, base_y = self._calculate_text_position(segment, font)

        # 获取原始文字尺寸
        temp_img = Image.new('RGBA', (1, 1))
        temp_draw = ImageDraw.Draw(temp_img)
        bbox = temp_draw.textbbox((0, 0), segment.text, font=font)
        orig_w = bbox[2] - bbox[0]
        orig_h = bbox[3] - bbox[1]

        # 阶段1：垂直压缩恢复（从扁平到正常）
        for i in range(stretch_in_frames):
            progress = i / stretch_in_frames
            eased = self._ease_out_cubic(progress)

            # 垂直缩放：0.3 -> 1.0
            scale_y = 0.3 + 0.7 * eased
            scale_x = 1.0 + 0.3 * (1 - eased)  # 水平略微压缩补偿

            # 创建临时帧用于变形
            text_frame = self._create_transparent_frame()
            text_draw = ImageDraw.Draw(text_frame)

            # 绘制描边和文字
            stroke_w = style.stroke_width
            for dx in range(-stroke_w, stroke_w + 1):
                for dy in range(-stroke_w, stroke_w + 1):
                    if dx != 0 or dy != 0:
                        text_draw.text((base_x + dx, base_y + dy), segment.text,
                                       font=font, fill=(*style.stroke_color, 255))
            text_draw.text((base_x, base_y), segment.text, font=font,
                           fill=(*style.font_color, 255))

            # 计算变形后尺寸
            new_w = int(orig_w * scale_x)
            new_h = int(orig_h * scale_y)

            # 裁剪文字区域并缩放
            text_area = text_frame.crop((
                base_x - 10, base_y - 10,
                base_x + orig_w + 10, base_y + orig_h + 10
            ))
            scaled = text_area.resize((new_w + 20, new_h + 20), Image.Resampling.LANCZOS)

            # 创建最终帧并粘贴
            frame = self._create_transparent_frame()
            paste_x = base_x + (orig_w - new_w) // 2 - 10
            paste_y = base_y + (orig_h - new_h) // 2 - 10
            frame.paste(scaled, (paste_x, paste_y), scaled)

            frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_stretch_in_{i:04d}.png")
            frame.save(frame_path, "PNG")

            frame_time = segment.start_time + i / fps
            frames.append({
                "path": frame_path,
                "start": frame_time,
                "end": frame_time + 1.0 / fps,
                "type": "animated"
            })

        # 阶段2：正常保持
        hold_start = segment.start_time + stretch_in_duration
        hold_end = segment.end_time - stretch_out_duration
        if hold_end > hold_start:
            static_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_stretch_hold.png")
            self._render_outline_frame(segment, static_path)
            frames.append({
                "path": static_path,
                "start": hold_start,
                "end": hold_end,
                "type": "static"
            })

        # 阶段3：水平拉伸消失
        for i in range(stretch_out_frames):
            progress = i / stretch_out_frames
            eased = self._ease_in_out_quad(progress)

            # 水平拉伸：1.0 -> 2.0
            scale_x = 1.0 + 1.0 * eased
            scale_y = 1.0 - 0.5 * eased  # 垂直压缩
            alpha = int(255 * (1 - eased))

            # 创建临时帧
            text_frame = self._create_transparent_frame()
            text_draw = ImageDraw.Draw(text_frame)

            # 绘制带透明度的文字
            stroke_w = style.stroke_width
            for dx in range(-stroke_w, stroke_w + 1):
                for dy in range(-stroke_w, stroke_w + 1):
                    if dx != 0 or dy != 0:
                        text_draw.text((base_x + dx, base_y + dy), segment.text,
                                       font=font, fill=(*style.stroke_color, alpha))
            text_draw.text((base_x, base_y), segment.text, font=font,
                           fill=(*style.font_color, alpha))

            # 变形
            new_w = int(orig_w * scale_x)
            new_h = max(1, int(orig_h * scale_y))

            text_area = text_frame.crop((
                base_x - 10, base_y - 10,
                base_x + orig_w + 10, base_y + orig_h + 10
            ))
            scaled = text_area.resize((new_w + 20, new_h + 20), Image.Resampling.LANCZOS)

            frame = self._create_transparent_frame()
            paste_x = base_x + (orig_w - new_w) // 2 - 10
            paste_y = base_y + (orig_h - new_h) // 2 - 10
            frame.paste(scaled, (paste_x, paste_y), scaled)

            frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_stretch_out_{i:04d}.png")
            frame.save(frame_path, "PNG")

            frame_time = hold_end + i / fps
            frames.append({
                "path": frame_path,
                "start": frame_time,
                "end": frame_time + 1.0 / fps,
                "type": "animated"
            })

        return frames

    def _render_typewriter_sequence(
        self,
        segment: SubtitleSegment,
        temp_dir: str,
        seg_idx: int
    ) -> List[dict]:
        """
        渲染打字机效果序列
        - 逐字显现，每个字符按时间均匀出现
        - 可选：显示闪烁光标
        """
        frames = []
        style = segment.style
        duration = segment.duration
        fps = self.config.fps

        text = segment.text
        char_count = len(text)

        if char_count == 0:
            return frames

        # 打字时间占80%，剩余20%保持完整显示
        type_duration = duration * 0.8
        hold_duration = duration * 0.2

        char_interval = type_duration / char_count
        frames_per_char = max(1, int(char_interval * fps))

        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)
        base_x, base_y = self._calculate_text_position(segment, font)

        # 是否显示光标
        show_cursor = segment.params.get('show_cursor', True)
        cursor_char = segment.params.get('cursor_char', '|')

        frame_idx = 0
        current_time = segment.start_time

        # 逐字显现阶段
        for char_idx in range(char_count):
            visible_text = text[:char_idx + 1]

            # 每个字符生成若干帧（光标闪烁效果）
            for f in range(frames_per_char):
                frame = self._create_transparent_frame()
                draw = ImageDraw.Draw(frame)

                # 计算当前可见文字的位置（保持左对齐或居中）
                display_text = visible_text
                if show_cursor and f % 10 < 5:  # 光标闪烁
                    display_text += cursor_char

                # 绘制描边
                stroke_w = style.stroke_width
                for dx in range(-stroke_w, stroke_w + 1):
                    for dy in range(-stroke_w, stroke_w + 1):
                        if dx != 0 or dy != 0:
                            draw.text((base_x + dx, base_y + dy), display_text,
                                       font=font, fill=(*style.stroke_color, 255))

                # 绘制主文字
                draw.text((base_x, base_y), display_text, font=font,
                          fill=(*style.font_color, 255))

                frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_type_{frame_idx:04d}.png")
                frame.save(frame_path, "PNG")

                frames.append({
                    "path": frame_path,
                    "start": current_time,
                    "end": current_time + 1.0 / fps,
                    "type": "animated"
                })

                current_time += 1.0 / fps
                frame_idx += 1

        # 保持阶段（完整文字，无光标）
        if hold_duration > 0:
            static_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_type_hold.png")
            self._render_outline_frame(segment, static_path)
            frames.append({
                "path": static_path,
                "start": segment.start_time + type_duration,
                "end": segment.end_time,
                "type": "static"
            })

        return frames

    def _render_slide_in_sequence(
        self,
        segment: SubtitleSegment,
        temp_dir: str,
        seg_idx: int
    ) -> List[dict]:
        """
        渲染滑入效果序列
        - 前30%：从屏幕左侧滑入到目标位置
        - 后70%：正常显示
        """
        frames = []
        style = segment.style
        duration = segment.duration
        fps = self.config.fps

        # 滑入时间占30%
        slide_duration = min(0.5, duration * 0.3)
        slide_frames = max(1, int(slide_duration * fps))

        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)
        target_x, target_y = self._calculate_text_position(segment, font)

        # 获取文字宽度
        temp_img = Image.new('RGBA', (1, 1))
        temp_draw = ImageDraw.Draw(temp_img)
        bbox = temp_draw.textbbox((0, 0), segment.text, font=font)
        text_w = bbox[2] - bbox[0]

        # 起始位置（屏幕左侧外）
        start_x = -text_w - 50

        # 滑入方向（可配置）
        slide_direction = segment.params.get('slide_direction', 'left')
        if slide_direction == 'right':
            start_x = self.config.width + 50
        elif slide_direction == 'top':
            start_y = -100
            target_y_anim = target_y
        elif slide_direction == 'bottom':
            start_y = self.config.height + 100
            target_y_anim = target_y

        # 滑入阶段
        for i in range(slide_frames):
            progress = i / slide_frames
            eased = self._ease_out_cubic(progress)

            if slide_direction in ['left', 'right']:
                current_x = int(start_x + (target_x - start_x) * eased)
                current_y = target_y
            else:
                current_x = target_x
                current_y = int(start_y + (target_y_anim - start_y) * eased)

            frame = self._create_transparent_frame()
            draw = ImageDraw.Draw(frame)

            # 绘制描边和文字
            stroke_w = style.stroke_width
            for dx in range(-stroke_w, stroke_w + 1):
                for dy in range(-stroke_w, stroke_w + 1):
                    if dx != 0 or dy != 0:
                        draw.text((current_x + dx, current_y + dy), segment.text,
                                   font=font, fill=(*style.stroke_color, 255))
            draw.text((current_x, current_y), segment.text, font=font,
                      fill=(*style.font_color, 255))

            frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_slide_{i:04d}.png")
            frame.save(frame_path, "PNG")

            frame_time = segment.start_time + i / fps
            frames.append({
                "path": frame_path,
                "start": frame_time,
                "end": frame_time + 1.0 / fps,
                "type": "animated"
            })

        # 保持阶段
        hold_start = segment.start_time + slide_duration
        if segment.end_time > hold_start:
            static_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_slide_hold.png")
            self._render_outline_frame(segment, static_path)
            frames.append({
                "path": static_path,
                "start": hold_start,
                "end": segment.end_time,
                "type": "static"
            })

        return frames

    def _render_karaoke_sequence(
        self,
        segment: SubtitleSegment,
        temp_dir: str,
        seg_idx: int
    ) -> List[dict]:
        """
        渲染卡拉OK效果序列
        - 逐字变色高亮，模拟唱词效果
        - 需要word_timestamps数据支持精确同步
        """
        frames = []
        style = segment.style
        duration = segment.duration
        fps = self.config.fps

        text = segment.text
        char_count = len(text)

        if char_count == 0:
            return frames

        # 使用word_timestamps（如果有），否则均匀分配
        word_timestamps = segment.params.get('word_timestamps', None)

        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)
        base_x, base_y = self._calculate_text_position(segment, font)

        # 高亮颜色（已唱部分）
        highlight_color = segment.params.get('highlight_color', (255, 230, 0))  # 黄色
        normal_color = style.font_color

        total_frames = int(duration * fps)

        for frame_idx in range(min(total_frames, 300)):  # 限制最大帧数
            current_time = segment.start_time + frame_idx / fps
            progress = frame_idx / total_frames

            frame = self._create_transparent_frame()
            draw = ImageDraw.Draw(frame)

            # 计算当前高亮到第几个字符
            if word_timestamps:
                # 使用精确时间戳
                highlighted_chars = 0
                for wt in word_timestamps:
                    if current_time >= wt.get('start', 0):
                        highlighted_chars += len(wt.get('word', ''))
            else:
                # 均匀分配
                highlighted_chars = int(char_count * progress)

            # 逐字符绘制
            current_x = base_x
            for char_idx, char in enumerate(text):
                # 计算字符宽度
                char_bbox = draw.textbbox((0, 0), char, font=font)
                char_w = char_bbox[2] - char_bbox[0]

                # 选择颜色
                if char_idx < highlighted_chars:
                    color = highlight_color
                else:
                    color = normal_color

                # 绘制描边
                stroke_w = style.stroke_width
                for dx in range(-stroke_w, stroke_w + 1):
                    for dy in range(-stroke_w, stroke_w + 1):
                        if dx != 0 or dy != 0:
                            draw.text((current_x + dx, base_y + dy), char,
                                       font=font, fill=(*style.stroke_color, 255))

                # 绘制字符
                draw.text((current_x, base_y), char, font=font, fill=(*color, 255))
                current_x += char_w

            frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_karaoke_{frame_idx:04d}.png")
            frame.save(frame_path, "PNG")

            frame_time = segment.start_time + frame_idx / fps
            frames.append({
                "path": frame_path,
                "start": frame_time,
                "end": frame_time + 1.0 / fps,
                "type": "animated"
            })

        return frames

    def _render_wave_sequence(
        self,
        segment: SubtitleSegment,
        temp_dir: str,
        seg_idx: int
    ) -> List[dict]:
        """
        渲染波浪效果序列
        - 文字上下波动，形成波浪动画
        """
        frames = []
        style = segment.style
        duration = segment.duration
        fps = self.config.fps

        text = segment.text
        if not text:
            return frames

        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)
        base_x, base_y = self._calculate_text_position(segment, font)

        # 波浪参数
        amplitude = segment.params.get('wave_amplitude', 15)  # 波动幅度
        frequency = segment.params.get('wave_frequency', 0.3)  # 波动频率
        speed = segment.params.get('wave_speed', 0.5)  # 波动速度

        total_frames = int(duration * fps)

        for frame_idx in range(min(total_frames, 300)):
            frame = self._create_transparent_frame()
            draw = ImageDraw.Draw(frame)

            current_x = base_x
            for char_idx, char in enumerate(text):
                # 计算字符宽度
                char_bbox = draw.textbbox((0, 0), char, font=font)
                char_w = char_bbox[2] - char_bbox[0]

                # 计算波浪偏移
                phase = frame_idx * speed + char_idx * frequency
                y_offset = int(amplitude * math.sin(phase))

                char_y = base_y + y_offset

                # 绘制描边
                stroke_w = style.stroke_width
                for dx in range(-stroke_w, stroke_w + 1):
                    for dy in range(-stroke_w, stroke_w + 1):
                        if dx != 0 or dy != 0:
                            draw.text((current_x + dx, char_y + dy), char,
                                       font=font, fill=(*style.stroke_color, 255))

                # 绘制字符
                draw.text((current_x, char_y), char, font=font,
                          fill=(*style.font_color, 255))

                current_x += char_w

            frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_wave_{frame_idx:04d}.png")
            frame.save(frame_path, "PNG")

            frame_time = segment.start_time + frame_idx / fps
            frames.append({
                "path": frame_path,
                "start": frame_time,
                "end": frame_time + 1.0 / fps,
                "type": "animated"
            })

        return frames

    def _render_rainbow_sequence(
        self,
        segment: SubtitleSegment,
        temp_dir: str,
        seg_idx: int
    ) -> List[dict]:
        """
        渲染彩虹效果序列
        - 每个字符颜色循环变化，形成彩虹流动效果
        """
        import colorsys

        frames = []
        style = segment.style
        duration = segment.duration
        fps = self.config.fps

        text = segment.text
        if not text:
            return frames

        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)
        base_x, base_y = self._calculate_text_position(segment, font)

        # 彩虹参数
        hue_speed = segment.params.get('hue_speed', 5)  # 色相变化速度
        hue_offset = segment.params.get('hue_offset', 30)  # 字符间色相偏移

        total_frames = int(duration * fps)

        for frame_idx in range(min(total_frames, 300)):
            frame = self._create_transparent_frame()
            draw = ImageDraw.Draw(frame)

            current_x = base_x
            for char_idx, char in enumerate(text):
                # 计算字符宽度
                char_bbox = draw.textbbox((0, 0), char, font=font)
                char_w = char_bbox[2] - char_bbox[0]

                # 计算HSV颜色
                hue = (frame_idx * hue_speed + char_idx * hue_offset) % 360
                h = hue / 360.0
                r, g, b = colorsys.hsv_to_rgb(h, 1.0, 1.0)
                color = (int(r * 255), int(g * 255), int(b * 255))

                # 绘制描边（使用深色版本）
                stroke_w = style.stroke_width
                dark_color = (int(r * 80), int(g * 80), int(b * 80))
                for dx in range(-stroke_w, stroke_w + 1):
                    for dy in range(-stroke_w, stroke_w + 1):
                        if dx != 0 or dy != 0:
                            draw.text((current_x + dx, base_y + dy), char,
                                       font=font, fill=(*dark_color, 255))

                # 绘制字符
                draw.text((current_x, base_y), char, font=font, fill=(*color, 255))

                current_x += char_w

            frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_rainbow_{frame_idx:04d}.png")
            frame.save(frame_path, "PNG")

            frame_time = segment.start_time + frame_idx / fps
            frames.append({
                "path": frame_path,
                "start": frame_time,
                "end": frame_time + 1.0 / fps,
                "type": "animated"
            })

        return frames

    def _render_energy_pulse_sequence(
        self,
        segment: SubtitleSegment,
        temp_dir: str,
        seg_idx: int
    ) -> List[dict]:
        """
        渲染能量波动效果序列
        - 发光效果呼吸式变化，产生能量波动感
        """
        frames = []
        style = segment.style
        duration = segment.duration
        fps = self.config.fps

        font = self.font_manager.get_font(style.font_name, style.font_size, style.bold)
        x, y = self._calculate_text_position(segment, font)

        # 能量波动参数
        pulse_speed = segment.params.get('pulse_speed', 0.15)  # 呼吸速度
        min_glow = segment.params.get('min_glow', 5)  # 最小发光半径
        max_glow = segment.params.get('max_glow', 25)  # 最大发光半径

        glow_color = style.glow_color or style.font_color

        total_frames = int(duration * fps)

        for frame_idx in range(min(total_frames, 300)):
            # 计算呼吸效果
            pulse = (math.sin(frame_idx * pulse_speed) + 1) / 2  # 0 -> 1 -> 0
            current_glow_radius = int(min_glow + (max_glow - min_glow) * pulse)
            glow_alpha = int(60 + 80 * pulse)

            # 创建发光层
            glow_frame = self._create_transparent_frame()
            glow_draw = ImageDraw.Draw(glow_frame)

            # 绘制多层发光
            for i in range(3, 0, -1):
                alpha = int(glow_alpha / i)
                glow_draw.text((x, y), segment.text, font=font,
                               fill=(*glow_color, alpha))

            # 模糊发光层
            glow_frame = glow_frame.filter(ImageFilter.GaussianBlur(current_glow_radius))

            # 创建主帧
            main_frame = self._create_transparent_frame()
            main_draw = ImageDraw.Draw(main_frame)

            # 绘制描边
            stroke_w = style.stroke_width
            for dx in range(-stroke_w, stroke_w + 1):
                for dy in range(-stroke_w, stroke_w + 1):
                    if dx != 0 or dy != 0:
                        main_draw.text((x + dx, y + dy), segment.text,
                                        font=font, fill=(*style.stroke_color, 255))

            # 绘制主文字
            main_draw.text((x, y), segment.text, font=font,
                           fill=(*style.font_color, 255))

            # 合并发光层和主帧
            result = Image.alpha_composite(glow_frame, main_frame)

            frame_path = os.path.join(temp_dir, f"subtitle_{seg_idx:04d}_pulse_{frame_idx:04d}.png")
            result.save(frame_path, "PNG")

            frame_time = segment.start_time + frame_idx / fps
            frames.append({
                "path": frame_path,
                "start": frame_time,
                "end": frame_time + 1.0 / fps,
                "type": "animated"
            })

        return frames

    def _cleanup_temp_dir(self, temp_dir: str):
        """清理临时目录"""
        try:
            import shutil
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)
        except Exception as e:
            logger.warning(f"[字幕] 清理临时文件失败: {e}")


    # ========== 自适应字幕模板渲染 (Phase 3.1) ==========

    def render_adaptive_subtitle_overlay(
        self,
        video_path: str,
        segments: List[SubtitleSegment],
        output_path: str,
        template: CaptionTemplate = None,
        ffmpeg_path: str = 'ffmpeg'
    ) -> Tuple[bool, str]:
        """
        使用自适应模板渲染字幕到视频

        Args:
            video_path: 输入视频路径
            segments: 字幕片段列表
            output_path: 输出视频路径
            template: 字幕模板（None 则使用 default）
            ffmpeg_path: FFmpeg 路径
        """
        if not segments:
            logger.info("[字幕] 无字幕片段，直接复制视频")
            import shutil
            shutil.copy(video_path, output_path)
            return True, "无字幕需要渲染"

        if template is None:
            template = get_caption_template("default")

        try:
            temp_dir = os.path.join(os.path.dirname(output_path), "subtitle_frames_adaptive")
            os.makedirs(temp_dir, exist_ok=True)

            resolved = template.resolve(self.config.width, self.config.height)
            frame_info = []

            for seg_idx, segment in enumerate(segments):
                logger.info(f"[自适应字幕] 渲染 {seg_idx+1}/{len(segments)}: {segment.text[:20]}...")
                frame_path = os.path.join(temp_dir, f"adaptive_{seg_idx:04d}.png")
                self._render_adaptive_frame(segment, frame_path, template, resolved)
                frame_info.append({
                    "path": frame_path,
                    "start": segment.start_time,
                    "end": segment.end_time,
                    "type": "static"
                })

            if not frame_info:
                import shutil
                shutil.copy(video_path, output_path)
                return True, "字幕帧为空"

            success, msg = self._overlay_frames_to_video(
                video_path, frame_info, output_path, ffmpeg_path
            )
            self._cleanup_temp_dir(temp_dir)
            return success, msg

        except Exception as e:
            logger.error(f"[自适应字幕] 渲染失败: {e}")
            return False, str(e)

    def _render_adaptive_frame(
        self,
        segment: SubtitleSegment,
        output_path: str,
        template: CaptionTemplate,
        resolved: dict
    ):
        """渲染单帧自适应字幕（支持换行+关键词高亮）"""
        frame = self._create_transparent_frame()
        draw = ImageDraw.Draw(frame)

        font_size = resolved['font_size']
        stroke_width = resolved['stroke_width']
        max_text_width = resolved['max_text_width']
        margin_bottom = resolved['margin_bottom']

        font = self.font_manager.get_font(template.font_name, font_size, template.bold)

        # 自动换行
        lines = self._wrap_text(segment.text, font, max_text_width)
        line_height = int(font_size * template.line_spacing)
        total_text_height = line_height * len(lines)

        # 垂直位置：底部安全区
        if segment.position == SubtitlePosition.TOP:
            base_y = int(self.config.height * 0.05)
        elif segment.position == SubtitlePosition.CENTER:
            base_y = (self.config.height - total_text_height) // 2
        else:  # BOTTOM
            base_y = self.config.height - margin_bottom - total_text_height

        # 逐行渲染
        for i, line in enumerate(lines):
            y = base_y + i * line_height
            self._draw_highlighted_line(
                draw, line, y, font, template, resolved, stroke_width
            )

        frame.save(output_path, "PNG")

    def _wrap_text(
        self,
        text: str,
        font: ImageFont.FreeTypeFont,
        max_width: int
    ) -> List[str]:
        """按像素宽度自动换行（中文逐字，英文按空格）"""
        if not text:
            return []

        temp_img = Image.new('RGBA', (1, 1))
        temp_draw = ImageDraw.Draw(temp_img)

        # 先检查整行是否放得下
        bbox = temp_draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return [text]

        lines = []
        current_line = ""
        for char in text:
            test_line = current_line + char
            bbox = temp_draw.textbbox((0, 0), test_line, font=font)
            if (bbox[2] - bbox[0]) > max_width and current_line:
                lines.append(current_line)
                current_line = char
            else:
                current_line = test_line
        if current_line:
            lines.append(current_line)

        return lines

    def _draw_highlighted_line(
        self,
        draw: ImageDraw.Draw,
        line: str,
        y: int,
        font: ImageFont.FreeTypeFont,
        template: CaptionTemplate,
        resolved: dict,
        stroke_width: int
    ):
        """绘制一行字幕，支持关键词高亮"""
        temp_img = Image.new('RGBA', (1, 1))
        temp_draw = ImageDraw.Draw(temp_img)
        bbox = temp_draw.textbbox((0, 0), line, font=font)
        line_width = bbox[2] - bbox[0]
        x = (self.config.width - line_width) // 2

        if not template.highlight_keywords:
            # 无高亮：整行绘制（描边 + 主文字）
            stroke_color = (*template.stroke_color, 255)
            for dx in range(-stroke_width, stroke_width + 1):
                for dy in range(-stroke_width, stroke_width + 1):
                    if dx != 0 or dy != 0:
                        draw.text((x + dx, y + dy), line, font=font, fill=stroke_color)
            draw.text((x, y), line, font=font, fill=(*template.font_color, 255))
            return

        # 有高亮：将文本分段为 (text, is_highlight) 列表
        spans = self._split_by_keywords(line, template.highlight_keywords)
        cursor_x = x
        for span_text, is_highlight in spans:
            color = template.highlight_color if is_highlight else template.font_color
            # 描边
            stroke_color = (*template.stroke_color, 255)
            for dx in range(-stroke_width, stroke_width + 1):
                for dy in range(-stroke_width, stroke_width + 1):
                    if dx != 0 or dy != 0:
                        draw.text((cursor_x + dx, y + dy), span_text, font=font, fill=stroke_color)
            # 主文字
            draw.text((cursor_x, y), span_text, font=font, fill=(*color, 255))
            # 推进光标
            span_bbox = temp_draw.textbbox((0, 0), span_text, font=font)
            cursor_x += span_bbox[2] - span_bbox[0]

    @staticmethod
    def _split_by_keywords(text: str, keywords: List[str]) -> List[Tuple[str, bool]]:
        """将文本按关键词切分为 [(片段, 是否高亮), ...]"""
        if not keywords or not text:
            return [(text, False)]

        # 按长度降序排列，优先匹配长关键词
        sorted_kw = sorted(keywords, key=len, reverse=True)
        # 标记每个字符是否属于关键词
        highlights = [False] * len(text)
        for kw in sorted_kw:
            start = 0
            while True:
                idx = text.find(kw, start)
                if idx == -1:
                    break
                for j in range(idx, idx + len(kw)):
                    highlights[j] = True
                start = idx + len(kw)

        # 合并连续相同状态的字符
        spans = []
        i = 0
        while i < len(text):
            is_hl = highlights[i]
            j = i
            while j < len(text) and highlights[j] == is_hl:
                j += 1
            spans.append((text[i:j], is_hl))
            i = j

        return spans


# 便捷函数
def render_subtitles_to_video(
    video_path: str,
    output_path: str,
    subtitles: List[dict],
    video_width: int = 1080,
    video_height: int = 1920
) -> Tuple[bool, str]:
    """
    便捷函数：将字幕渲染到视频

    Args:
        video_path: 输入视频路径
        output_path: 输出视频路径
        subtitles: 字幕列表 [{"text": "...", "start": 0, "end": 3, "effect": "pop_in"}, ...]
        video_width: 视频宽度
        video_height: 视频高度

    Returns:
        (success, message)
    """
    config = SubtitleConfig(width=video_width, height=video_height)
    renderer = SubtitleRenderer(config)

    # 转换字幕格式
    segments = []
    for sub in subtitles:
        effect_type = SubtitleEffectType(sub.get("effect", "outline"))
        style = PRESET_STYLES.get(sub.get("style", "douyin_white"), SubtitleStyle())

        segment = SubtitleSegment(
            text=sub["text"],
            start_time=sub["start"],
            end_time=sub["end"],
            effect_type=effect_type,
            style=style
        )
        segments.append(segment)

    return renderer.render_subtitle_overlay(video_path, segments, output_path)
