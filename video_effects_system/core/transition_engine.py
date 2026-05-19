"""
转场引擎 (Transition Engine)
=============================

支持两种转场实现方式:
1. FFmpeg xfade 滤镜 - 内置转场效果
2. 素材叠加 - 预制转场视频素材

支持的FFmpeg内置转场:
- fade: 淡入淡出
- dissolve: 溶解
- wipeleft/wiperight: 左右擦除
- wipeup/wipedown: 上下擦除
- slideleft/slideright: 左右滑动
- slideup/slidedown: 上下滑动
- circlecrop: 圆形裁剪
- radial: 径向
- pixelize: 像素化
- fadeblack/fadewhite: 淡至黑/白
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
    logger = logging.getLogger("transition_engine")


class TransitionType(Enum):
    """转场类型枚举"""
    # FFmpeg xfade 内置转场
    FADE = "fade"
    DISSOLVE = "dissolve"
    WIPE_LEFT = "wipeleft"
    WIPE_RIGHT = "wiperight"
    WIPE_UP = "wipeup"
    WIPE_DOWN = "wipedown"
    SLIDE_LEFT = "slideleft"
    SLIDE_RIGHT = "slideright"
    SLIDE_UP = "slideup"
    SLIDE_DOWN = "slidedown"
    ZOOM_IN = "smoothdown"
    ZOOM_OUT = "smoothup"
    CIRCLE_CROP = "circlecrop"
    RADIAL = "radial"
    PIXELIZE = "pixelize"
    HBLUR = "hblur"
    FADE_BLACK = "fadeblack"
    FADE_WHITE = "fadewhite"
    DISTANCE = "distance"
    HRSLICE = "hrslice"
    VUSLICE = "vuslice"

    # 【新增】高级转场效果
    SPIN = "spin"                  # 旋转转场
    IRIS_ZOOM = "iris_zoom"        # 光圈缩放转场
    WAVE = "wave"                  # 能量波转场

    # 素材叠加转场
    GLITCH = "glitch"
    INK_SPLASH = "ink_splash"
    GLASS_SHATTER = "glass_shatter"
    FIRE_WIPE = "fire_wipe"
    CUSTOM = "custom"


# FFmpeg xfade 支持的转场类型
FFMPEG_XFADE_TRANSITIONS = [
    'fade', 'dissolve', 'wipeleft', 'wiperight', 'wipeup', 'wipedown',
    'slideleft', 'slideright', 'slideup', 'slidedown',
    'smoothdown', 'smoothup', 'circlecrop', 'radial', 'pixelize',
    'hblur', 'fadeblack', 'fadewhite', 'distance', 'hrslice', 'vuslice'
]

# 【新增】自定义高级转场（需要特殊filter_complex实现）
CUSTOM_ADVANCED_TRANSITIONS = [
    'spin', 'iris_zoom', 'wave'
]


@dataclass
class TransitionConfig:
    """转场效果配置"""
    transition_type: TransitionType = TransitionType.FADE
    duration: float = 0.5  # 转场时长（秒）
    asset_path: Optional[str] = None  # 素材路径（用于素材叠加转场）
    params: Dict[str, Any] = field(default_factory=dict)  # 额外参数


@dataclass
class ClipSegment:
    """视频片段信息"""
    path: str  # 视频文件路径
    start_time: float  # 开始时间
    end_time: float  # 结束时间
    segment_type: str  # 片段类型: 'digital' 或 'material'
    index: int  # 片段索引


class TransitionEngine:
    """
    转场引擎

    支持:
    1. FFmpeg xfade 滤镜实现内置转场
    2. 预制素材叠加实现复杂转场
    3. 混合方式
    """

    def __init__(self, ffmpeg_path: str = 'ffmpeg', temp_dir: str = 'temp/transitions'):
        """
        初始化转场引擎

        Args:
            ffmpeg_path: FFmpeg可执行文件路径
            temp_dir: 临时文件目录
        """
        self.ffmpeg_path = ffmpeg_path
        self.temp_dir = temp_dir
        os.makedirs(temp_dir, exist_ok=True)

    def apply_transition_between_clips(
        self,
        clip_a_path: str,
        clip_b_path: str,
        config: TransitionConfig,
        output_path: str
    ) -> Tuple[bool, str]:
        """
        在两个视频片段之间应用转场效果

        Args:
            clip_a_path: 第一个片段路径
            clip_b_path: 第二个片段路径
            config: 转场配置
            output_path: 输出路径

        Returns:
            (success, message)
        """
        if config.transition_type.value in FFMPEG_XFADE_TRANSITIONS:
            return self._apply_ffmpeg_xfade(clip_a_path, clip_b_path, config, output_path)
        elif config.transition_type.value in CUSTOM_ADVANCED_TRANSITIONS:
            return self._apply_custom_advanced_transition(clip_a_path, clip_b_path, config, output_path)
        else:
            return self._apply_asset_transition(clip_a_path, clip_b_path, config, output_path)

    def _apply_ffmpeg_xfade(
        self,
        clip_a_path: str,
        clip_b_path: str,
        config: TransitionConfig,
        output_path: str
    ) -> Tuple[bool, str]:
        """使用FFmpeg xfade滤镜应用转场"""

        try:
            # 获取第一个片段的时长
            clip_a_duration = self._get_video_duration(clip_a_path)
            if clip_a_duration <= 0:
                return False, f"无法获取视频时长: {clip_a_path}"

            # 计算转场开始位置（在clip_a结束前duration秒开始）
            offset = max(0, clip_a_duration - config.duration)

            transition_name = config.transition_type.value

            # 构建视频滤镜
            video_filter = (
                f"[0:v][1:v]xfade=transition={transition_name}:"
                f"duration={config.duration}:offset={offset}[outv]"
            )

            # 构建音频滤镜（交叉淡化）
            audio_filter = f"[0:a][1:a]acrossfade=d={config.duration}[outa]"

            # 完整滤镜链
            filter_complex = f"{video_filter};{audio_filter}"

            cmd = [
                self.ffmpeg_path, '-y',
                '-i', clip_a_path,
                '-i', clip_b_path,
                '-filter_complex', filter_complex,
                '-map', '[outv]',
                '-map', '[outa]',
                '-c:v', 'libx264',
                '-preset', 'fast',
                '-crf', '18',
                '-c:a', 'aac',
                '-b:a', '192k',
                '-movflags', '+faststart',
                output_path
            ]

            logger.info(f"[转场] 应用 {transition_name} 转场, 时长: {config.duration}s")
            logger.debug(f"[转场] FFmpeg命令: {' '.join(cmd)}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300
            )

            if result.returncode == 0:
                return True, f"xfade转场应用成功: {transition_name}"
            else:
                # 尝试不带音频的版本（处理无音频情况）
                return self._apply_ffmpeg_xfade_video_only(
                    clip_a_path, clip_b_path, config, output_path, offset
                )

        except subprocess.TimeoutExpired:
            return False, "转场处理超时"
        except Exception as e:
            logger.error(f"[转场] xfade转场失败: {e}")
            return False, str(e)

    def _apply_ffmpeg_xfade_video_only(
        self,
        clip_a_path: str,
        clip_b_path: str,
        config: TransitionConfig,
        output_path: str,
        offset: float
    ) -> Tuple[bool, str]:
        """仅视频的xfade转场（用于无音频情况）"""

        try:
            transition_name = config.transition_type.value

            video_filter = (
                f"[0:v][1:v]xfade=transition={transition_name}:"
                f"duration={config.duration}:offset={offset}[outv]"
            )

            cmd = [
                self.ffmpeg_path, '-y',
                '-i', clip_a_path,
                '-i', clip_b_path,
                '-filter_complex', video_filter,
                '-map', '[outv]',
                '-c:v', 'libx264',
                '-preset', 'fast',
                '-crf', '18',
                '-movflags', '+faststart',
                output_path
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300
            )

            if result.returncode == 0:
                return True, f"xfade转场应用成功(无音频): {transition_name}"
            else:
                logger.error(f"[转场] FFmpeg错误: {result.stderr[:500]}")
                return False, f"FFmpeg错误: {result.stderr[:200]}"

        except Exception as e:
            return False, str(e)

    def _apply_custom_advanced_transition(
        self,
        clip_a_path: str,
        clip_b_path: str,
        config: TransitionConfig,
        output_path: str
    ) -> Tuple[bool, str]:
        """
        应用自定义高级转场效果（旋转、光圈缩放、能量波）

        这些转场需要使用复杂的filter_complex实现
        """
        try:
            clip_a_duration = self._get_video_duration(clip_a_path)
            if clip_a_duration <= 0:
                return False, f"无法获取视频时长: {clip_a_path}"

            offset = max(0, clip_a_duration - config.duration)
            transition_name = config.transition_type.value
            duration = config.duration

            # 根据转场类型构建不同的滤镜
            if transition_name == "spin":
                # 旋转转场：clip_a旋转消失，clip_b旋转出现
                # 使用rotate滤镜配合xfade
                filter_complex = (
                    # clip_a末端加旋转效果
                    f"[0:v]split=2[a1][a2];"
                    f"[a1]trim=0:{offset},setpts=PTS-STARTPTS[a_before];"
                    f"[a2]trim={offset}:{clip_a_duration},setpts=PTS-STARTPTS,"
                    f"rotate=PI*t/{duration}:fillcolor=black[a_rot];"
                    # clip_b开头加旋转效果
                    f"[1:v]split=2[b1][b2];"
                    f"[b1]trim=0:{duration},setpts=PTS-STARTPTS,"
                    f"rotate=PI-PI*t/{duration}:fillcolor=black[b_rot];"
                    f"[b2]trim={duration},setpts=PTS-STARTPTS[b_after];"
                    # 混合旋转部分
                    f"[a_rot][b_rot]blend=all_expr='A*(1-T/{duration})+B*(T/{duration})'[blend];"
                    # 拼接
                    f"[a_before][blend][b_after]concat=n=3:v=1:a=0[outv]"
                )

            elif transition_name == "iris_zoom":
                # 光圈缩放转场：圆形遮罩从中心扩散
                # 使用geq创建圆形遮罩效果配合xfade
                filter_complex = (
                    f"[0:v][1:v]xfade=transition=circlecrop:"
                    f"duration={duration}:offset={offset}[outv]"
                )

            elif transition_name == "wave":
                # 能量波转场：波纹扩散效果
                # 使用简单的dissolve + 模糊效果模拟波纹
                filter_complex = (
                    f"[0:v]split=2[a1][a2];"
                    f"[a1]trim=0:{offset},setpts=PTS-STARTPTS[a_before];"
                    f"[a2]trim={offset}:{clip_a_duration},setpts=PTS-STARTPTS,"
                    f"gblur=sigma=5+10*t/{duration}[a_blur];"
                    f"[1:v]split=2[b1][b2];"
                    f"[b1]trim=0:{duration},setpts=PTS-STARTPTS,"
                    f"gblur=sigma=15-10*t/{duration}[b_blur];"
                    f"[b2]trim={duration},setpts=PTS-STARTPTS[b_after];"
                    # 交叉淡化模糊部分
                    f"[a_blur][b_blur]blend=all_expr='A*(1-T/{duration})+B*(T/{duration})'[blend];"
                    # 拼接
                    f"[a_before][blend][b_after]concat=n=3:v=1:a=0[outv]"
                )

            else:
                # 未知转场，降级到fade
                logger.warning(f"[转场] 未知高级转场类型: {transition_name}，降级到fade")
                fallback_config = TransitionConfig(
                    transition_type=TransitionType.FADE,
                    duration=config.duration
                )
                return self._apply_ffmpeg_xfade(clip_a_path, clip_b_path, fallback_config, output_path)

            cmd = [
                self.ffmpeg_path, '-y',
                '-i', clip_a_path,
                '-i', clip_b_path,
                '-filter_complex', filter_complex,
                '-map', '[outv]',
                '-c:v', 'libx264',
                '-preset', 'fast',
                '-crf', '18',
                '-pix_fmt', 'yuv420p',
                '-movflags', '+faststart',
                output_path
            ]

            logger.info(f"[转场] 应用高级转场: {transition_name}, 时长: {duration}s")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600
            )

            if result.returncode == 0:
                return True, f"高级转场应用成功: {transition_name}"
            else:
                logger.error(f"[转场] FFmpeg错误: {result.stderr[:500]}")
                # 降级到fade转场
                logger.warning(f"[转场] 高级转场失败，降级到fade转场")
                fallback_config = TransitionConfig(
                    transition_type=TransitionType.FADE,
                    duration=config.duration
                )
                return self._apply_ffmpeg_xfade(clip_a_path, clip_b_path, fallback_config, output_path)

        except subprocess.TimeoutExpired:
            return False, "高级转场处理超时"
        except Exception as e:
            logger.error(f"[转场] 高级转场异常: {e}")
            return False, str(e)

    def _apply_asset_transition(
        self,
        clip_a_path: str,
        clip_b_path: str,
        config: TransitionConfig,
        output_path: str
    ) -> Tuple[bool, str]:
        """使用预制素材叠加实现转场"""

        if not config.asset_path or not os.path.exists(config.asset_path):
            logger.warning(f"[转场] 转场素材不存在: {config.asset_path}, 降级到fade转场")
            # 降级到fade转场
            fallback_config = TransitionConfig(
                transition_type=TransitionType.FADE,
                duration=config.duration
            )
            return self._apply_ffmpeg_xfade(clip_a_path, clip_b_path, fallback_config, output_path)

        try:
            # 获取视频尺寸
            w, h = self._get_video_dimensions(clip_a_path)
            clip_a_duration = self._get_video_duration(clip_a_path)
            offset = max(0, clip_a_duration - config.duration)

            # 复杂滤镜：叠加转场素材
            # 1. 从clip_a提取转场前的部分
            # 2. 在转场点混合两个视频
            # 3. 叠加转场素材
            # 4. 拼接clip_b剩余部分

            filter_complex = (
                # 准备clip_a的非转场部分
                f"[0:v]trim=0:{offset},setpts=PTS-STARTPTS[a_before];"
                # 准备clip_a的转场部分
                f"[0:v]trim={offset}:{clip_a_duration},setpts=PTS-STARTPTS[a_trans];"
                # 准备clip_b的转场部分
                f"[1:v]trim=0:{config.duration},setpts=PTS-STARTPTS[b_trans];"
                # 准备clip_b的非转场部分
                f"[1:v]trim={config.duration},setpts=PTS-STARTPTS[b_after];"
                # 缩放转场素材
                f"[2:v]scale={w}:{h},format=rgba[trans_asset];"
                # 混合转场：交叉淡化
                f"[a_trans][b_trans]blend=all_expr='A*(1-T/{config.duration})+B*(T/{config.duration})'[blend];"
                # 叠加转场素材
                f"[blend][trans_asset]overlay=0:0:format=auto[trans_out];"
                # 拼接所有部分
                f"[a_before][trans_out][b_after]concat=n=3:v=1:a=0[outv]"
            )

            cmd = [
                self.ffmpeg_path, '-y',
                '-i', clip_a_path,
                '-i', clip_b_path,
                '-i', config.asset_path,
                '-filter_complex', filter_complex,
                '-map', '[outv]',
                '-c:v', 'libx264',
                '-preset', 'fast',
                '-crf', '18',
                '-movflags', '+faststart',
                output_path
            ]

            logger.info(f"[转场] 应用素材叠加转场: {config.transition_type.value}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600
            )

            if result.returncode == 0:
                return True, f"素材叠加转场应用成功: {config.transition_type.value}"
            else:
                logger.error(f"[转场] FFmpeg错误: {result.stderr[:500]}")
                # 降级到fade转场
                logger.warning("[转场] 素材转场失败，降级到fade转场")
                fallback_config = TransitionConfig(
                    transition_type=TransitionType.FADE,
                    duration=config.duration
                )
                return self._apply_ffmpeg_xfade(clip_a_path, clip_b_path, fallback_config, output_path)

        except Exception as e:
            logger.error(f"[转场] 素材转场异常: {e}")
            return False, str(e)

    def merge_clips_with_transitions(
        self,
        clips: List[ClipSegment],
        transitions: List[TransitionConfig],
        output_path: str
    ) -> Tuple[bool, str]:
        """
        合并多个视频片段并在之间添加转场效果

        Args:
            clips: 视频片段列表
            transitions: 转场配置列表（数量应为 len(clips) - 1）
            output_path: 输出路径

        Returns:
            (success, message)
        """
        if len(clips) < 1:
            return False, "至少需要一个视频片段"

        if len(clips) == 1:
            # 单个片段，直接复制
            shutil.copy(clips[0].path, output_path)
            return True, "单个片段，已复制"

        if len(transitions) != len(clips) - 1:
            return False, f"转场数量({len(transitions)})必须等于片段数量({len(clips)})-1"

        logger.info(f"[转场] 开始合并 {len(clips)} 个片段，{len(transitions)} 个转场")

        temp_files = []

        try:
            # 逐对处理片段
            current_video = clips[0].path

            for i, (clip_b, trans_config) in enumerate(zip(clips[1:], transitions)):
                temp_output = os.path.join(self.temp_dir, f"merged_{i}.mp4")
                temp_files.append(temp_output)

                # 如果转场时长为0，使用简单拼接
                if trans_config.duration <= 0:
                    success, msg = self._concat_clips(current_video, clip_b.path, temp_output)
                else:
                    success, msg = self.apply_transition_between_clips(
                        current_video, clip_b.path, trans_config, temp_output
                    )

                if not success:
                    self._cleanup_temp_files(temp_files)
                    return False, f"第 {i+1} 个转场处理失败: {msg}"

                current_video = temp_output
                logger.info(f"[转场] 完成转场 {i+1}/{len(transitions)}")

            # 移动最终结果到输出路径
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            shutil.move(current_video, output_path)

            # 清理中间文件（除了最后一个，已经移动了）
            self._cleanup_temp_files(temp_files[:-1])

            return True, f"成功合并 {len(clips)} 个片段，应用了 {len(transitions)} 个转场"

        except Exception as e:
            self._cleanup_temp_files(temp_files)
            return False, str(e)

    def _concat_clips(
        self,
        clip_a_path: str,
        clip_b_path: str,
        output_path: str
    ) -> Tuple[bool, str]:
        """简单拼接两个视频（无转场）"""

        try:
            # 创建拼接列表文件
            concat_list = os.path.join(self.temp_dir, "concat_list.txt")
            with open(concat_list, 'w') as f:
                f.write(f"file '{os.path.abspath(clip_a_path)}'\n")
                f.write(f"file '{os.path.abspath(clip_b_path)}'\n")

            cmd = [
                self.ffmpeg_path, '-y',
                '-f', 'concat',
                '-safe', '0',
                '-i', concat_list,
                '-c', 'copy',
                output_path
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120
            )

            # 清理列表文件
            if os.path.exists(concat_list):
                os.remove(concat_list)

            if result.returncode == 0:
                return True, "简单拼接成功"
            else:
                return False, f"拼接失败: {result.stderr[:200]}"

        except Exception as e:
            return False, str(e)

    def _get_video_duration(self, video_path: str) -> float:
        """获取视频时长"""
        try:
            cmd = [
                'ffprobe', '-v', 'quiet',
                '-show_entries', 'format=duration',
                '-of', 'default=noprint_wrappers=1:nokey=1',
                video_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            return float(result.stdout.strip())
        except:
            return 0.0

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

    def _cleanup_temp_files(self, files: List[str]):
        """清理临时文件"""
        for f in files:
            if f and os.path.exists(f):
                try:
                    os.remove(f)
                except:
                    pass


# 便捷函数
def apply_transition(
    clip_a: str,
    clip_b: str,
    output: str,
    transition_type: str = "fade",
    duration: float = 0.5
) -> Tuple[bool, str]:
    """
    便捷函数：在两个视频之间应用转场

    Args:
        clip_a: 第一个视频路径
        clip_b: 第二个视频路径
        output: 输出路径
        transition_type: 转场类型
        duration: 转场时长

    Returns:
        (success, message)
    """
    engine = TransitionEngine()

    # 解析转场类型
    try:
        trans_type = TransitionType(transition_type)
    except ValueError:
        trans_type = TransitionType.FADE

    config = TransitionConfig(
        transition_type=trans_type,
        duration=duration
    )

    return engine.apply_transition_between_clips(clip_a, clip_b, config, output)
