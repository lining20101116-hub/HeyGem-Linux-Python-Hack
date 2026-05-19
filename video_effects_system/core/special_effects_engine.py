"""
特效引擎 (Special Effects Engine)
==================================

支持两种特效实现方式:
1. 代码生成特效 - 使用FFmpeg滤镜生成
2. 素材叠加特效 - 使用预制透明视频素材

代码生成特效:
- shake: 画面震动
- flash: 闪光效果
- zoom_pulse: 缩放脉冲
- chromatic_aberration: 色差/RGB分离
- glitch_lines: 故障条纹
- blur_focus: 模糊聚焦
- vignette_pulse: 暗角脉冲
- color_shift: 色相偏移

素材叠加特效:
- glass_shatter: 玻璃破碎
- confetti: 纸屑飘落
- sparkles: 闪耀光点
- fire_burst: 火焰爆发
- lightning: 闪电
- smoke: 烟雾
"""

import os
import subprocess
import shutil
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum

try:
    from y_utils.logger import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("special_effects_engine")


class EffectType(Enum):
    """特效类型枚举"""
    # 代码生成特效 - 基础特效
    SHAKE = "shake"
    FLASH = "flash"
    ZOOM_PULSE = "zoom_pulse"
    CHROMATIC_ABERRATION = "chromatic_aberration"
    GLITCH_LINES = "glitch_lines"
    BLUR_FOCUS = "blur_focus"
    VIGNETTE_PULSE = "vignette_pulse"
    COLOR_SHIFT = "color_shift"
    NEGATIVE = "negative"
    PIXELATE = "pixelate"

    # 镜头冲击特效（代码生成）
    CAMERA_HIT = "camera_hit"              # 镜头冲击（组合效果）
    GLASS_CRACK = "glass_crack"            # 玻璃裂纹（代码绘制）
    GLASS_SHATTER_INTENSE = "glass_shatter_intense"  # 强烈炸裂（全屏碎裂+剧烈震动）

    # 【新增】节奏类特效
    FLASH_BLACK = "flash_black"            # 卡点闪黑
    ENERGY_WAVE = "energy_wave"            # 能量波冲击
    MOTION_BLUR = "motion_blur"            # 运动模糊

    # 【新增】氛围滤镜
    TEAL_ORANGE = "teal_orange"            # 电影级Teal-Orange色调
    CYBERPUNK = "cyberpunk"                # 赛博朋克色调
    SOFT_GLOW = "soft_glow"                # 柔光Glow效果
    HDR_SHARPEN = "hdr_sharpen"            # HDR锐化
    WARM_TONE = "warm_tone"                # 暖色调滤镜
    COOL_TONE = "cool_tone"                # 冷色调滤镜

    # 【新增】高级动效
    SPEED_LINES = "speed_lines"            # 速度线背景
    MOTION_TRAIL = "motion_trail"          # 运动拖尾效果

    # 素材叠加特效
    GLASS_SHATTER = "glass_shatter"
    CONFETTI = "confetti"
    SPARKLES = "sparkles"
    FIRE_BURST = "fire_burst"
    LIGHTNING = "lightning"
    SMOKE = "smoke"
    CUSTOM = "custom"


# 代码生成特效列表
CODE_GENERATED_EFFECTS = [
    # 基础特效
    'shake', 'flash', 'zoom_pulse', 'chromatic_aberration',
    'glitch_lines', 'blur_focus', 'vignette_pulse', 'color_shift',
    'negative', 'pixelate',
    # 镜头冲击特效
    'camera_hit', 'glass_crack', 'glass_shatter_intense',
    # 节奏类特效
    'flash_black', 'energy_wave', 'motion_blur',
    # 氛围滤镜
    'teal_orange', 'cyberpunk', 'soft_glow', 'hdr_sharpen', 'warm_tone', 'cool_tone',
    # 高级动效
    'speed_lines', 'motion_trail'
]


@dataclass
class EffectTrigger:
    """特效触发配置"""
    effect_type: EffectType
    start_time: float  # 开始时间（秒）
    duration: float  # 持续时间（秒）
    intensity: float = 1.0  # 强度 (0.0 - 1.0)
    params: Dict[str, Any] = field(default_factory=dict)  # 额外参数
    asset_path: Optional[str] = None  # 素材路径（用于素材叠加特效）


class SpecialEffectsEngine:
    """
    特效引擎

    支持:
    1. 代码生成特效（FFmpeg滤镜）
    2. 素材叠加特效（透明视频叠加）
    3. 多特效组合
    """

    def __init__(self, ffmpeg_path: str = 'ffmpeg', temp_dir: str = 'temp/effects'):
        """
        初始化特效引擎

        Args:
            ffmpeg_path: FFmpeg可执行文件路径
            temp_dir: 临时文件目录
        """
        self.ffmpeg_path = ffmpeg_path
        self.temp_dir = temp_dir
        os.makedirs(temp_dir, exist_ok=True)

    def _run_ffmpeg_encode(
        self,
        input_args: List[str],
        output_path: str,
        video_filter: Optional[str] = None,
        filter_complex: Optional[str] = None,
        quality: str = "high",
        copy_audio: bool = True,
        extra_output_args: Optional[List[str]] = None,
        timeout: int = 600
    ) -> Tuple[bool, str]:
        """
        通用FFmpeg视频编码函数 - 确保输出兼容所有播放器

        强制使用:
        - pix_fmt: yuv420p (最广泛兼容)
        - profile: high (H.264 High Profile)
        - level: 4.1 (支持1080p 30fps)

        Args:
            input_args: 输入参数列表 ['-i', 'input.mp4', ...]
            output_path: 输出文件路径
            video_filter: -vf 滤镜链 (与 filter_complex 二选一)
            filter_complex: -filter_complex 复杂滤镜 (与 video_filter 二选一)
            quality: 渲染质量 (fast/balanced/high/ultra)
            copy_audio: 是否复制音频流
            extra_output_args: 额外输出参数
            timeout: 超时时间（秒）

        Returns:
            (success, message)
        """
        preset, crf = self._get_quality_params(quality)

        # 构建命令
        cmd = [self.ffmpeg_path, '-y']

        # 添加输入参数
        cmd.extend(input_args)

        # 添加滤镜
        if filter_complex:
            # 复杂滤镜：在滤镜链末尾添加格式转换
            # 确保输出为 yuv420p 格式
            if '[outv]' in filter_complex:
                # 已有输出标签，在其前添加格式转换
                filter_complex = filter_complex.replace(
                    '[outv]',
                    ',format=yuv420p[outv]'
                )
            cmd.extend(['-filter_complex', filter_complex])
        elif video_filter:
            # 简单滤镜：在末尾添加格式转换
            if not video_filter.endswith('format=yuv420p'):
                video_filter = f"{video_filter},format=yuv420p"
            cmd.extend(['-vf', video_filter])

        # 视频编码参数 - 确保兼容性
        cmd.extend([
            '-c:v', 'libx264',
            '-preset', preset,
            '-crf', str(crf),
            '-pix_fmt', 'yuv420p',      # 强制 YUV 4:2:0
            '-profile:v', 'high',        # H.264 High Profile
            '-level', '4.1',             # Level 4.1 (1080p@30fps)
        ])

        # 音频参数
        if copy_audio:
            cmd.extend(['-c:a', 'copy'])

        # 额外参数
        if extra_output_args:
            cmd.extend(extra_output_args)

        # 优化参数
        cmd.extend(['-movflags', '+faststart'])

        # 输出路径
        cmd.append(output_path)

        # 执行命令
        try:
            logger.info(f"[FFmpeg] 执行编码: {' '.join(cmd[:10])}...")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout
            )

            if result.returncode == 0:
                return True, "编码成功"
            else:
                error_msg = result.stderr[-500:] if result.stderr else "未知错误"
                logger.error(f"[FFmpeg] 编码失败: {error_msg}")
                return False, f"FFmpeg错误: {error_msg[-200:]}"

        except subprocess.TimeoutExpired:
            return False, f"FFmpeg超时 ({timeout}s)"
        except Exception as e:
            return False, f"FFmpeg异常: {str(e)}"

    def apply_effect(
        self,
        video_path: str,
        trigger: EffectTrigger,
        output_path: str,
        quality: str = "high"
    ) -> Tuple[bool, str]:
        """
        应用单个特效

        Args:
            video_path: 输入视频路径
            trigger: 特效触发配置
            output_path: 输出路径
            quality: 渲染质量 (fast/balanced/high/ultra)

        Returns:
            (success, message)
        """
        if trigger.effect_type.value in CODE_GENERATED_EFFECTS:
            return self._apply_code_effect(video_path, trigger, output_path, quality)
        else:
            return self._apply_overlay_effect(video_path, trigger, output_path, quality)

    def _apply_code_effect(
        self,
        video_path: str,
        trigger: EffectTrigger,
        output_path: str,
        quality: str
    ) -> Tuple[bool, str]:
        """应用代码生成特效"""

        effect_name = trigger.effect_type.value
        start = trigger.start_time
        end = trigger.start_time + trigger.duration
        intensity = trigger.intensity

        # 获取视频尺寸
        w, h = self._get_video_dimensions(video_path)

        # 构建FFmpeg滤镜
        video_filter = self._build_effect_filter(
            effect_name, start, end, intensity, w, h, trigger.params
        )

        if not video_filter:
            return False, f"未知特效类型: {effect_name}"

        # 获取编码参数
        preset, crf = self._get_quality_params(quality)

        cmd = [
            self.ffmpeg_path, '-y',
            '-i', video_path,
            '-vf', video_filter,
            '-c:v', 'libx264',
            '-preset', preset,
            '-crf', str(crf),
            '-c:a', 'copy',
            '-movflags', '+faststart',
            output_path
        ]

        logger.info(f"[特效] 🎯 应用 {effect_name} 特效, 时间: {start:.2f}s - {end:.2f}s, 强度: {intensity:.2f}")
        logger.info(f"[特效] FFmpeg滤镜: {video_filter[:200]}...")

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600
            )

            if result.returncode == 0:
                logger.info(f"[特效] ✅ {effect_name} 特效应用成功")
                return True, f"特效应用成功: {effect_name}"
            else:
                logger.error(f"[特效] ❌ FFmpeg错误: {result.stderr[:500]}")
                return False, f"FFmpeg错误: {result.stderr[:200]}"

        except subprocess.TimeoutExpired:
            return False, "特效处理超时"
        except Exception as e:
            return False, str(e)

    def _build_effect_filter(
        self,
        effect_name: str,
        start: float,
        end: float,
        intensity: float,
        width: int,
        height: int,
        params: Dict
    ) -> Optional[str]:
        """构建FFmpeg滤镜字符串"""

        enable_expr = f"enable='between(t,{start},{end})'"

        if effect_name == "shake":
            # 画面震动 - FFmpeg 4.2.7兼容版本
            # 使用 noise + eq 模拟震动视觉效果（crop不支持enable）
            noise_str = min(int(40 * intensity), 100)  # 0-100
            freq = params.get('freq', 20)
            return (
                f"noise=alls={noise_str}:allf=t:{enable_expr},"
                f"eq=brightness=0.1*sin({freq}*t):{enable_expr}"
            )

        elif effect_name == "flash":
            # 闪光效果
            bright = 0.5 * intensity
            return f"eq=brightness={bright}:{enable_expr}"

        elif effect_name == "zoom_pulse":
            # 缩放脉冲
            zoom_amount = 0.1 * intensity
            period = params.get('period', 0.3)
            # 使用zoompan实现脉冲缩放
            return (
                f"zoompan=z='if(between(t,{start},{end}),"
                f"1+{zoom_amount}*sin(2*PI*(t-{start})/{period}),1)':"
                f"d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"s={width}x{height}"
            )

        elif effect_name == "chromatic_aberration":
            # 色差/RGB分离
            shift = int(8 * intensity)
            return f"rgbashift=rh=-{shift}:bh={shift}:{enable_expr}"

        elif effect_name == "glitch_lines":
            # 故障条纹/噪点
            strength = int(80 * intensity)
            return f"noise=alls={strength}:allf=t:{enable_expr}"

        elif effect_name == "blur_focus":
            # 模糊效果
            radius = int(10 * intensity)
            return f"boxblur={radius}:{radius}:{enable_expr}"

        elif effect_name == "vignette_pulse":
            # 暗角脉冲
            angle = f"PI/4+PI/4*sin(2*PI*(t-{start})/0.5)"
            return f"vignette={angle}:{enable_expr}"

        elif effect_name == "color_shift":
            # 色相偏移
            hue = int(60 * intensity)
            return f"hue=h={hue}:{enable_expr}"

        elif effect_name == "negative":
            # 负片效果
            return f"negate={enable_expr}"

        elif effect_name == "pixelate":
            # 像素化
            pixel_size = max(2, int(20 * intensity))
            return (
                f"scale=iw/{pixel_size}:ih/{pixel_size}:flags=neighbor,"
                f"scale={width}:{height}:flags=neighbor"
                f":{enable_expr.replace('enable=', '')}"
            )

        elif effect_name == "camera_hit":
            # 镜头冲击效果 - FFmpeg 4.2.7兼容版本
            # 使用 noise + rgbashift + eq + vignette 模拟冲击效果
            # 注意: crop 不支持 enable，改用其他滤镜组合
            rgb_shift = int(15 * intensity)  # 色差偏移
            flash_bright = 0.5 * intensity  # 闪光亮度
            noise_str = min(int(60 * intensity), 100)  # 噪点强度(0-100)

            # 组合滤镜链：噪点 -> 色差 -> 闪光 -> 暗角
            return (
                # 1. 噪点模拟冲击抖动
                f"noise=alls={noise_str}:allf=t:{enable_expr},"
                # 2. RGB色差分离
                f"rgbashift=rh=-{rgb_shift}:bh={rgb_shift}:{enable_expr},"
                # 3. 闪光效果
                f"eq=brightness={flash_bright}:{enable_expr},"
                # 4. 暗角收缩
                f"vignette=PI/2.5:{enable_expr}"
            )

        elif effect_name == "glass_crack":
            # 玻璃裂纹效果 - 使用噪点+线条模拟
            noise_strength = min(int(80 * intensity), 100)  # 0-100
            line_opacity = 0.7 * intensity

            # 组合：噪点纹理 + 径向线条暗影
            return (
                # 1. 添加噪点模拟裂纹纹理
                f"noise=alls={noise_strength}:allf=t:{enable_expr},"
                # 2. 暗角模拟裂纹从边缘扩散
                f"vignette=PI/3+PI/6*sin(20*(t-{start})):{enable_expr},"
                # 3. 轻微色差
                f"rgbashift=rh=-5:bh=5:{enable_expr}"
            )

        elif effect_name == "glass_shatter_intense":
            # 强烈玻璃炸裂效果 - FFmpeg 4.2.7兼容版本
            # 使用 noise + rgbashift + vignette + eq 模拟炸裂效果
            # 注意: crop 不支持 enable，改用其他滤镜组合
            rgb_shift = int(20 * intensity)  # 强色差
            noise_str = min(int(90 * intensity), 100)  # 强噪点(0-100)
            flash_bright = 0.6 * intensity  # 强闪光

            return (
                # 1. 强烈噪点模拟碎裂效果
                f"noise=alls={noise_str}:allf=t:{enable_expr},"
                # 2. RGB色差分离
                f"rgbashift=rh=-{rgb_shift}:bh={rgb_shift}:{enable_expr},"
                # 3. 暗角收缩模拟碎片
                f"vignette=PI/2:{enable_expr},"
                # 4. 闪光效果
                f"eq=brightness={flash_bright}:{enable_expr}"
            )

        # ==================== 节奏类特效 ====================

        elif effect_name == "flash_black":
            # 卡点闪黑效果 - 画面瞬间变黑
            # 使用亮度降到最低来实现闪黑
            black_level = -1.0 * intensity  # 完全变黑
            return f"eq=brightness={black_level}:{enable_expr}"

        elif effect_name == "energy_wave":
            # 能量波冲击效果 - 从中心扩散的波纹
            # 使用 geq 创建圆形波纹扭曲效果
            cx, cy = width // 2, height // 2
            wave_speed = 300 * intensity  # 波纹扩散速度
            wave_amplitude = 0.02 * intensity  # 波纹振幅

            # 计算波纹相位
            # 使用正弦波创建从中心扩散的涟漪效果
            return (
                f"geq="
                f"lum='lum(X,Y)*(1+{wave_amplitude}*sin((sqrt(pow(X-{cx},2)+pow(Y-{cy},2))-{wave_speed}*(t-{start}))*0.1))':"
                f"cb='cb(X,Y)':"
                f"cr='cr(X,Y)':"
                f"{enable_expr}"
            )

        elif effect_name == "motion_blur":
            # 运动模糊效果 - 方向性模糊
            # 使用 tblend 混合相邻帧实现运动残影
            blur_opacity = 0.5 * intensity  # 混合透明度
            return f"tblend=all_mode=average:c0_opacity={blur_opacity}:{enable_expr}"

        # ==================== 氛围滤镜 ====================

        elif effect_name == "teal_orange":
            # Teal-Orange电影色调 - 好莱坞经典冷暖对比
            # 阴影偏青色，高光偏橙色
            return (
                f"colorbalance="
                f"rs=0.15:gs=-0.05:bs=-0.15:"  # 阴影：减红绿，减蓝（偏青）
                f"rm=-0.1:gm=0.0:bm=0.1:"      # 中间调
                f"rh=0.1:gh=0.05:bh=-0.1"      # 高光：加红，减蓝（偏橙）
                f":{enable_expr}"
            )

        elif effect_name == "cyberpunk":
            # 赛博朋克色调 - 高饱和霓虹风格
            # 增强紫色和青色，提高对比度
            return (
                f"colorchannelmixer="
                f"rr=1.2:rg=0.0:rb=0.1:"  # 红通道增强
                f"gr=0.0:gg=0.9:gb=0.1:"  # 绿通道
                f"br=0.1:bg=0.0:bb=1.3"   # 蓝通道增强
                f":{enable_expr},"
                f"eq=saturation=1.3:contrast=1.15:{enable_expr}"
            )

        elif effect_name == "soft_glow":
            # 柔光Glow效果 - 梦幻柔和发光
            # 注意：split滤镜不支持enable，需要特殊处理
            # 使用 gblur + blend 的组合方式模拟柔光
            glow_sigma = int(15 * intensity)  # 模糊程度
            glow_opacity = 0.25 * intensity   # 叠加透明度
            return (
                f"gblur=sigma={glow_sigma}:{enable_expr},"
                f"eq=brightness=0.1:{enable_expr}"
            )

        elif effect_name == "hdr_sharpen":
            # HDR锐化效果 - 高动态范围锐化
            # 增强细节和对比度
            sharpen_amount = 1.5 * intensity  # 锐化强度
            contrast_boost = 1 + 0.15 * intensity  # 对比度提升
            return (
                f"unsharp=5:5:{sharpen_amount}:5:5:0.5:{enable_expr},"
                f"eq=contrast={contrast_boost}:{enable_expr}"
            )

        elif effect_name == "warm_tone":
            # 暖色调滤镜 - 温暖舒适感
            # 增加红黄色调，降低蓝色
            warmth = 0.15 * intensity
            return (
                f"colorbalance="
                f"rs={warmth}:gs={warmth*0.5}:bs=-{warmth}:"
                f"rm={warmth*0.5}:gm={warmth*0.3}:bm=-{warmth*0.5}:"
                f"rh={warmth*0.3}:gh={warmth*0.2}:bh=-{warmth*0.3}"
                f":{enable_expr}"
            )

        elif effect_name == "cool_tone":
            # 冷色调滤镜 - 清冷高级感
            # 增加蓝色调，降低红黄
            coolness = 0.15 * intensity
            return (
                f"colorbalance="
                f"rs=-{coolness}:gs=-{coolness*0.3}:bs={coolness}:"
                f"rm=-{coolness*0.5}:gm=0.0:bm={coolness*0.5}:"
                f"rh=-{coolness*0.3}:gh={coolness*0.1}:bh={coolness*0.3}"
                f":{enable_expr}"
            )

        # ==================== 高级动效 ====================

        elif effect_name == "speed_lines":
            # 速度线效果 - 动感背景线条
            # 使用 drawbox 绘制多条水平速度线
            # 注意：FFmpeg 4.2.7的drawbox支持enable
            line_alpha = 0.3 * intensity
            line_h = max(2, int(8 * intensity))
            # 绘制多条速度线
            return (
                f"drawbox=x=0:y=ih*0.2:w=iw:h={line_h}:color=white@{line_alpha}:t=fill:{enable_expr},"
                f"drawbox=x=0:y=ih*0.4:w=iw:h={line_h}:color=white@{line_alpha}:t=fill:{enable_expr},"
                f"drawbox=x=0:y=ih*0.6:w=iw:h={line_h}:color=white@{line_alpha}:t=fill:{enable_expr},"
                f"drawbox=x=0:y=ih*0.8:w=iw:h={line_h}:color=white@{line_alpha}:t=fill:{enable_expr}"
            )

        elif effect_name == "motion_trail":
            # 运动拖尾效果 - 动态残影
            # 使用 tblend 的 lighten 模式混合多帧
            trail_opacity = 0.7 * intensity
            return f"tblend=all_mode=lighten:c0_opacity={trail_opacity}:{enable_expr}"

        return None

    def _apply_overlay_effect(
        self,
        video_path: str,
        trigger: EffectTrigger,
        output_path: str,
        quality: str
    ) -> Tuple[bool, str]:
        """应用素材叠加特效"""

        if not trigger.asset_path or not os.path.exists(trigger.asset_path):
            logger.warning(f"[特效] 特效素材不存在: {trigger.asset_path}")
            return False, f"特效素材不存在: {trigger.asset_path}"

        try:
            # 获取视频尺寸
            w, h = self._get_video_dimensions(video_path)
            start = trigger.start_time
            end = trigger.start_time + trigger.duration

            # 构建叠加滤镜
            # 缩放素材到视频尺寸，设置时间，叠加到视频上
            filter_complex = (
                f"[1:v]scale={w}:{h},format=rgba,"
                f"setpts=PTS-STARTPTS+{start}/TB[effect];"
                f"[0:v][effect]overlay=0:0:"
                f"enable='between(t,{start},{end})':format=auto[outv]"
            )

            logger.info(f"[特效] 应用素材叠加特效: {trigger.effect_type.value}")

            # 使用通用编码函数确保输出兼容性
            success, msg = self._run_ffmpeg_encode(
                input_args=['-i', video_path, '-i', trigger.asset_path],
                output_path=output_path,
                filter_complex=filter_complex,
                quality=quality,
                copy_audio=True,
                extra_output_args=['-map', '[outv]', '-map', '0:a?']
            )

            if success:
                return True, f"素材特效应用成功: {trigger.effect_type.value}"
            else:
                return False, msg

        except Exception as e:
            logger.error(f"[特效] 素材特效异常: {e}")
            return False, str(e)

    def apply_multiple_effects(
        self,
        video_path: str,
        triggers: List[EffectTrigger],
        output_path: str,
        quality: str = "high"
    ) -> Tuple[bool, str]:
        """
        应用多个特效

        Args:
            video_path: 输入视频路径
            triggers: 特效触发列表
            output_path: 输出路径
            quality: 渲染质量

        Returns:
            (success, message)
        """
        if not triggers:
            # 无特效，直接复制
            shutil.copy(video_path, output_path)
            return True, "无特效需要应用"

        # 按开始时间排序
        sorted_triggers = sorted(triggers, key=lambda t: t.start_time)

        logger.info(f"[特效] 开始应用 {len(sorted_triggers)} 个特效")

        # 分离代码生成特效和素材叠加特效
        code_effects = [t for t in sorted_triggers if t.effect_type.value in CODE_GENERATED_EFFECTS]
        overlay_effects = [t for t in sorted_triggers if t.effect_type.value not in CODE_GENERATED_EFFECTS]

        current_video = video_path
        temp_files = []

        try:
            # 先应用所有代码生成特效（可以合并到一个滤镜链）
            if code_effects:
                code_output = os.path.join(self.temp_dir, "code_effects.mp4")
                temp_files.append(code_output)

                success, msg = self._apply_multiple_code_effects(
                    current_video, code_effects, code_output, quality
                )

                if success:
                    current_video = code_output
                else:
                    logger.warning(f"[特效] 代码特效应用失败: {msg}，继续处理")

            # 逐个应用素材叠加特效
            for i, trigger in enumerate(overlay_effects):
                temp_output = os.path.join(self.temp_dir, f"overlay_effect_{i}.mp4")
                temp_files.append(temp_output)

                success, msg = self._apply_overlay_effect(
                    current_video, trigger, temp_output, quality
                )

                if success:
                    current_video = temp_output
                else:
                    logger.warning(f"[特效] 素材特效 {i+1} 应用失败: {msg}")

            # 复制最终结果
            if current_video != video_path:
                shutil.copy(current_video, output_path)
            else:
                shutil.copy(video_path, output_path)

            # 清理临时文件
            self._cleanup_temp_files(temp_files)

            applied_count = len(code_effects) + len([t for t in overlay_effects if t.asset_path])
            return True, f"成功应用 {applied_count} 个特效"

        except Exception as e:
            self._cleanup_temp_files(temp_files)
            return False, str(e)

    def _apply_multiple_code_effects(
        self,
        video_path: str,
        triggers: List[EffectTrigger],
        output_path: str,
        quality: str
    ) -> Tuple[bool, str]:
        """合并应用多个代码生成特效（重构版：解决zoompan滤镜冲突）"""

        if not triggers:
            return True, "无代码特效"

        # 获取视频尺寸
        w, h = self._get_video_dimensions(video_path)

        # 分离zoom_pulse特效和其他特效
        zoom_triggers = [t for t in triggers if t.effect_type.value == 'zoom_pulse']
        other_triggers = [t for t in triggers if t.effect_type.value != 'zoom_pulse']

        # 构建非zoompan滤镜
        other_filters = []
        for trigger in other_triggers:
            effect_filter = self._build_effect_filter(
                trigger.effect_type.value,
                trigger.start_time,
                trigger.start_time + trigger.duration,
                trigger.intensity,
                w, h,
                trigger.params
            )
            if effect_filter:
                other_filters.append(effect_filter)

        # 构建合并的zoompan滤镜（关键修复：多个zoom_pulse合并为一个zoompan）
        merged_zoompan = None
        if zoom_triggers:
            merged_zoompan = self._build_merged_zoompan_filter(zoom_triggers, w, h)
            logger.info(f"[特效] 合并 {len(zoom_triggers)} 个zoom_pulse特效为单个zoompan滤镜")

        # 组合滤镜链：zoompan必须放在最前面（因为它会改变分辨率）
        filters = []
        if merged_zoompan:
            filters.append(merged_zoompan)
        filters.extend(other_filters)

        if not filters:
            return True, "无有效滤镜"

        # 合并滤镜
        filter_chain = ','.join(filters)

        # 使用通用编码函数确保输出兼容性
        success, msg = self._run_ffmpeg_encode(
            input_args=['-i', video_path],
            output_path=output_path,
            video_filter=filter_chain,
            quality=quality,
            copy_audio=True
        )

        if success:
            return True, f"应用了 {len(filters)} 个代码特效"
        else:
            return False, msg

    def _build_merged_zoompan_filter(
        self,
        zoom_triggers: List['EffectTrigger'],
        width: int,
        height: int
    ) -> str:
        """
        合并多个zoom_pulse特效为单个zoompan滤镜

        解决问题：FFmpeg不允许在同一滤镜链中使用多个zoompan滤镜，
        因为zoompan会改变输出pad。此方法将多个zoom特效的时间条件
        合并到一个zoompan滤镜的z表达式中。

        Args:
            zoom_triggers: zoom_pulse特效触发列表
            width: 视频宽度
            height: 视频高度

        Returns:
            合并后的zoompan滤镜字符串
        """
        if not zoom_triggers:
            return ""

        # 收集所有zoom条件
        zoom_conditions = []
        for trigger in zoom_triggers:
            start = trigger.start_time
            end = trigger.start_time + trigger.duration
            intensity = trigger.intensity
            period = trigger.params.get('period', 0.3) if trigger.params else 0.3
            zoom_amount = 0.1 * intensity

            # 单个zoom条件：if(between(t,start,end), zoom_expression, 0)
            condition = (
                f"if(between(t,{start},{end}),"
                f"{zoom_amount}*sin(2*PI*(t-{start})/{period}),"
                f"0)"
            )
            zoom_conditions.append(condition)

        # 合并所有条件：z = 1 + condition1 + condition2 + ...
        # 这样多个zoom效果可以叠加，但不会同时激活（因为时间段不重叠）
        combined_z = "1+" + "+".join(zoom_conditions)

        # 构建最终的zoompan滤镜
        zoompan_filter = (
            f"zoompan=z='{combined_z}':"
            f"d=1:"
            f"x='iw/2-(iw/zoom/2)':"
            f"y='ih/2-(ih/zoom/2)':"
            f"s={width}x{height}"
        )

        return zoompan_filter

    def _get_video_dimensions(self, video_path: str) -> Tuple[int, int]:
        """获取视频尺寸"""
        try:
            cmd = [
                'ffprobe', '-v', 'error',
                '-select_streams', 'v:0',
                '-show_entries', 'stream=width,height',
                '-of', 'csv=p=0',
                video_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            parts = result.stdout.strip().split(',')
            return int(parts[0]), int(parts[1])
        except:
            return 1080, 1920  # 默认竖屏尺寸

    def _get_quality_params(self, quality: str) -> Tuple[str, int]:
        """获取编码质量参数"""
        quality_map = {
            'fast': ('ultrafast', 23),
            'balanced': ('fast', 20),
            'high': ('slow', 18),
            'ultra': ('veryslow', 15)
        }
        return quality_map.get(quality, ('fast', 18))

    def _cleanup_temp_files(self, files: List[str]):
        """清理临时文件"""
        for f in files:
            if f and os.path.exists(f):
                try:
                    os.remove(f)
                except:
                    pass


# 便捷函数
def apply_effect(
    video_path: str,
    output_path: str,
    effect_type: str,
    start_time: float,
    duration: float,
    intensity: float = 1.0
) -> Tuple[bool, str]:
    """
    便捷函数：应用单个特效

    Args:
        video_path: 输入视频路径
        output_path: 输出路径
        effect_type: 特效类型
        start_time: 开始时间（秒）
        duration: 持续时间（秒）
        intensity: 强度 (0.0-1.0)

    Returns:
        (success, message)
    """
    engine = SpecialEffectsEngine()

    try:
        eff_type = EffectType(effect_type)
    except ValueError:
        eff_type = EffectType.SHAKE

    trigger = EffectTrigger(
        effect_type=eff_type,
        start_time=start_time,
        duration=duration,
        intensity=intensity
    )

    return engine.apply_effect(video_path, trigger, output_path)
