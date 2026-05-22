"""
视频特效系统 (Video Effects System)
=====================================

为分组混剪提供转场效果和随机特效功能。

主要组件:
- TransitionEngine: 转场引擎（FFmpeg xfade + 素材叠加）
- SpecialEffectsEngine: 特效引擎（代码生成 + 素材叠加）
- EffectScheduler: 随机触发调度器
- AssetManager: 预制素材管理器

使用示例:
    from video_effects_system import process_video_with_effects_and_transitions

    success, msg = process_video_with_effects_and_transitions(
        video_path="input.mp4",
        output_path="output.mp4",
        transition_enabled=True,
        transition_type="fade",
        effects_enabled=True,
        effects_density="medium"
    )
"""

import os
import subprocess
from typing import Optional, Tuple, List, Dict, Any

# 模块版本
__version__ = "1.0.0"

# 获取模块根目录
MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(MODULE_DIR, "assets")

# 延迟导入，避免循环依赖
def _get_logger():
    try:
        from y_utils.logger import logger
        return logger
    except ImportError:
        import logging
        logging.basicConfig(level=logging.INFO)
        return logging.getLogger("video_effects_system")


# 氛围滤镜FFmpeg定义
ATMOSPHERE_FILTERS = {
    "teal_orange": "colorbalance=rs=0.15:gs=-0.05:bs=-0.15:rm=-0.1:gm=0.0:bm=0.1:rh=-0.1:gh=0.05:bh=0.15",
    "cyberpunk": "colorchannelmixer=rr=1.2:gg=0.8:bb=1.3,eq=saturation=1.3:contrast=1.1",
    "warm_tone": "colortemperature=temperature=6500,eq=saturation=1.1",
    "cool_tone": "colortemperature=temperature=4500,eq=saturation=0.9",
    "soft_glow": "split[a][b];[b]gblur=sigma=30[blur];[a][blur]blend=all_mode=screen:all_opacity=0.3",
    "hdr_sharpen": "unsharp=5:5:1.5:5:5:0.5,eq=contrast=1.1",
}


def process_video_with_effects_and_transitions(
    video_path: str,
    output_path: str,
    # 转场配置
    transition_enabled: bool = False,
    transition_type: str = "fade",
    transition_duration: float = 0.5,
    dm_transition: bool = True,
    mm_transition: bool = True,
    transition_asset_path: Optional[str] = None,
    # 特效配置
    effects_enabled: bool = False,
    effects_config: Optional[str] = None,
    effects_density: str = "medium",
    random_seed: Optional[str] = None,
    # 镜头裂纹特效配置
    camera_hit_enabled: bool = False,
    camera_hit_intensity: str = "high",
    # 片段信息（用于精确控制转场位置）
    segment_info: Optional[List[Dict]] = None,
    # 渲染质量
    render_quality: str = "high",
    # 【新增】智能触发模式
    trigger_mode: str = "random",
    # 【新增】氛围滤镜
    atmosphere_filter: Optional[str] = None,
    # 【新增】字幕特效
    subtitle_effect_enabled: bool = False,
    subtitle_effect_type: str = "outline"
) -> Tuple[bool, str]:
    """
    处理视频转场和特效的统一入口

    Args:
        video_path: 输入视频路径
        output_path: 输出视频路径
        transition_enabled: 是否启用转场
        transition_type: 转场类型 (fade/dissolve/wipe/slide/glitch/glass_shatter等)
        transition_duration: 转场时长（秒）
        dm_transition: 数字人↔素材切换时是否添加转场
        mm_transition: 素材片段之间是否添加转场
        transition_asset_path: 自定义转场素材路径
        effects_enabled: 是否启用特效
        effects_config: JSON格式的特效配置
        effects_density: 特效密度 (low/medium/high)
        random_seed: 随机种子（用于可重现的效果）
        camera_hit_enabled: 是否启用镜头裂纹特效
        camera_hit_intensity: 镜头裂纹强度 (low/medium/high)
        segment_info: 片段信息列表 [{"start": 0, "end": 5, "type": "digital"}, ...]
        render_quality: 渲染质量 (fast/balanced/high/ultra)
        trigger_mode: 特效触发模式 (random/smart)
        atmosphere_filter: 氛围滤镜类型 (teal_orange/cyberpunk/warm_tone/cool_tone/soft_glow/hdr_sharpen)
        subtitle_effect_enabled: 是否启用字幕特效
        subtitle_effect_type: 字幕特效类型 (static/outline/pop_in/shake/energy/fade/stretch/typewriter/slide_in/karaoke/wave/rainbow/energy_pulse)

    Returns:
        (success, message)
    """
    logger = _get_logger()

    logger.info("=" * 60)
    logger.info("视频特效系统处理开始")
    logger.info(f"  输入: {video_path}")
    logger.info(f"  输出: {output_path}")
    logger.info(f"  转场启用: {transition_enabled}, 类型: {transition_type}")
    logger.info(f"  特效启用: {effects_enabled}, 密度: {effects_density}")
    logger.info(f"  镜头裂纹: {camera_hit_enabled}, 强度: {camera_hit_intensity}")
    logger.info(f"  渲染质量: {render_quality}")
    logger.info(f"  随机种子: {random_seed or '随机'}")
    logger.info(f"  触发模式: {trigger_mode}")
    logger.info(f"  氛围滤镜: {atmosphere_filter or '无'}")
    logger.info(f"  字幕特效: {subtitle_effect_enabled}, 类型: {subtitle_effect_type}")
    logger.info("=" * 60)

    # 验证输入文件大小
    import os
    if os.path.exists(video_path):
        input_size = os.path.getsize(video_path) / (1024*1024)
        logger.info(f"  输入文件大小: {input_size:.2f}MB")

    import time
    import shutil
    start_time = time.time()

    try:
        # 验证输入文件
        if not os.path.exists(video_path):
            return False, f"输入视频不存在: {video_path}"

        current_video = video_path
        temp_files = []

        # 创建临时目录
        temp_dir = os.path.join(os.path.dirname(output_path), "effects_temp")
        os.makedirs(temp_dir, exist_ok=True)

        # 处理特效（在转场之前，因为特效是叠加到整个视频上）
        if effects_enabled or camera_hit_enabled:
            logger.info("[特效] 开始应用随机特效...")

            from .core.special_effects_engine import SpecialEffectsEngine, EffectType
            from .core.effect_scheduler import EffectScheduler, SchedulerConfig, EffectDensity

            # 获取视频时长
            video_duration = _get_video_duration(current_video)

            # 配置调度器
            density_map = {
                "low": EffectDensity.LOW,
                "medium": EffectDensity.MEDIUM,
                "high": EffectDensity.HIGH
            }

            # 配置镜头裂纹特效的权重和优先级
            preferred_effects = None
            effect_weights = {}

            if camera_hit_enabled:
                logger.info(f"[特效] 启用镜头裂纹特效，强度: {camera_hit_intensity}")
                # 根据强度配置镜头裂纹特效
                intensity_weights = {
                    "low": {EffectType.GLASS_CRACK: 5.0, EffectType.CAMERA_HIT: 3.0},
                    "medium": {EffectType.CAMERA_HIT: 5.0, EffectType.GLASS_CRACK: 4.0, EffectType.GLASS_SHATTER_INTENSE: 3.0},
                    "high": {EffectType.GLASS_SHATTER_INTENSE: 6.0, EffectType.CAMERA_HIT: 5.0, EffectType.GLASS_CRACK: 4.0}
                }
                effect_weights = intensity_weights.get(camera_hit_intensity, intensity_weights["high"])

                # 设置优先特效列表（只使用镜头裂纹相关特效）
                preferred_effects = [
                    EffectType.GLASS_SHATTER_INTENSE,
                    EffectType.CAMERA_HIT,
                    EffectType.GLASS_CRACK,
                ]

            scheduler_config = SchedulerConfig(
                density=density_map.get(effects_density, EffectDensity.MEDIUM),
                random_seed=int(random_seed) if random_seed else None,
                preferred_effects=preferred_effects if camera_hit_enabled else None,
                effect_weights=effect_weights
            )

            scheduler = EffectScheduler(scheduler_config)

            # 根据触发模式生成特效时间表
            if trigger_mode == "smart":
                logger.info("[特效] 使用智能触发模式（抖音黄金结构）")
                triggers = scheduler.schedule_smart_effects(video_duration=video_duration)
            else:
                # 生成特效触发时间表
                triggers = scheduler.schedule_effects_for_video(
                    video_duration=video_duration,
                    segment_info=segment_info
                )

            if triggers:
                logger.info(f"[特效] 生成了 {len(triggers)} 个特效触发点")

                effects_engine = SpecialEffectsEngine(temp_dir=temp_dir)
                effects_output = os.path.join(temp_dir, "with_effects.mp4")

                success, msg = effects_engine.apply_multiple_effects(
                    current_video, triggers, effects_output,
                    quality=render_quality
                )

                if success and os.path.exists(effects_output):
                    temp_files.append(effects_output)
                    current_video = effects_output
                    logger.info(f"[特效] 特效应用成功: {msg}")
                else:
                    logger.warning(f"[特效] 特效应用失败: {msg}，继续使用原视频")
            else:
                logger.info("[特效] 视频太短，未生成特效触发点")

        # 【新增】应用氛围滤镜
        if atmosphere_filter and atmosphere_filter in ATMOSPHERE_FILTERS:
            logger.info(f"[滤镜] 开始应用氛围滤镜: {atmosphere_filter}")
            filter_output = os.path.join(temp_dir, "with_filter.mp4")
            filter_success = _apply_atmosphere_filter(
                current_video, filter_output, atmosphere_filter, logger
            )
            if filter_success and os.path.exists(filter_output):
                temp_files.append(filter_output)
                current_video = filter_output
                logger.info(f"[滤镜] 氛围滤镜应用成功: {atmosphere_filter}")
            else:
                logger.warning(f"[滤镜] 氛围滤镜应用失败，继续使用原视频")

        # 【新增】应用字幕特效（Phase 3.1.1: 使用 CaptionTemplate 自适应渲染）
        if subtitle_effect_enabled:
            logger.info(f"[字幕] 开始应用字幕特效: {subtitle_effect_type}")
            try:
                from .subtitle import (
                    SubtitleRenderer, SubtitleConfig,
                    transcribe_video_to_subtitles,
                    get_caption_template
                )

                # 读取字幕样式配置
                try:
                    from config_manager import get_caption_style_config
                    caption_cfg = get_caption_style_config()
                except ImportError:
                    caption_cfg = {
                        'template': 'default',
                        'highlight_keywords': [],
                        'highlight_color': (255, 230, 0),
                        'max_chars_per_line': 16,
                        'margin_bottom_ratio': 0.08,
                    }

                # 获取视频尺寸
                vid_w, vid_h = _get_video_dimensions(current_video)
                logger.info(f"[字幕] 视频尺寸: {vid_w}x{vid_h}")

                # 加载模板并应用配置覆盖
                template = get_caption_template(caption_cfg['template'])
                if caption_cfg['highlight_keywords']:
                    template.highlight_keywords = caption_cfg['highlight_keywords']
                if caption_cfg.get('highlight_color'):
                    template.highlight_color = caption_cfg['highlight_color']
                if caption_cfg.get('max_chars_per_line'):
                    template.max_chars_per_line = caption_cfg['max_chars_per_line']
                if caption_cfg.get('margin_bottom_ratio'):
                    template.margin_bottom_ratio = caption_cfg['margin_bottom_ratio']

                resolved = template.resolve(vid_w, vid_h)
                logger.info(f"[字幕] 模板: {template.name}, 字号: {resolved['font_size']}px, "
                            f"底部边距: {resolved['margin_bottom']}px, "
                            f"高亮词: {len(template.highlight_keywords)}个")

                # 1. 从视频中提取字幕（调用 srt_server 进行语音识别）
                logger.info("[字幕] 正在进行语音识别...")
                success, segments = transcribe_video_to_subtitles(
                    current_video,
                    effect_type=subtitle_effect_type
                )

                if success and segments:
                    logger.info(f"[字幕] 识别到 {len(segments)} 个字幕段")

                    # 2. 使用自适应模板渲染字幕到视频
                    subtitle_output = os.path.join(temp_dir, "with_subtitle.mp4")
                    sub_config = SubtitleConfig(
                        width=vid_w, height=vid_h,
                        margin_bottom=resolved['margin_bottom']
                    )
                    renderer = SubtitleRenderer(sub_config)

                    render_success, msg = renderer.render_adaptive_subtitle_overlay(
                        current_video,
                        segments,
                        subtitle_output,
                        template=template
                    )

                    if render_success and os.path.exists(subtitle_output):
                        temp_files.append(subtitle_output)
                        current_video = subtitle_output
                        logger.info(f"[字幕] 字幕特效应用成功: {msg}")
                    else:
                        logger.warning(f"[字幕] 字幕渲染失败: {msg}，继续使用原视频")
                else:
                    logger.warning("[字幕] 未识别到字幕内容或识别失败，跳过字幕特效")

            except ImportError as ie:
                logger.warning(f"[字幕] 字幕模块导入失败: {ie}，跳过字幕特效")
            except Exception as sub_e:
                logger.error(f"[字幕] 字幕特效处理异常: {sub_e}")
                import traceback
                traceback.print_exc()
                logger.warning("[字幕] 字幕特效处理失败，继续使用原视频")

        # 复制最终结果到输出路径
        if current_video != output_path:
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            shutil.copy(current_video, output_path)

        # 清理临时文件
        for temp_file in temp_files:
            if os.path.exists(temp_file) and temp_file != output_path:
                try:
                    os.remove(temp_file)
                except:
                    pass

        # 清理临时目录
        try:
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)
        except:
            pass

        elapsed = time.time() - start_time

        logger.info("=" * 60)
        logger.info(f"视频特效系统处理完成")
        logger.info(f"  耗时: {elapsed:.2f}秒")
        logger.info(f"  输出: {output_path}")
        logger.info("=" * 60)

        return True, f"处理完成，耗时 {elapsed:.2f}秒"

    except Exception as e:
        logger.error(f"视频特效系统处理失败: {e}")
        import traceback
        traceback.print_exc()
        return False, str(e)


def _apply_atmosphere_filter(input_path: str, output_path: str, filter_name: str, logger) -> bool:
    """应用氛围滤镜到视频"""
    filter_expr = ATMOSPHERE_FILTERS.get(filter_name)
    if not filter_expr:
        logger.warning(f"未知的滤镜类型: {filter_name}")
        return False

    try:
        cmd = [
            'ffmpeg', '-y',
            '-i', input_path,
            '-vf', filter_expr,
            '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
            '-c:a', 'copy',
            output_path
        ]
        logger.info(f"[滤镜] FFmpeg命令: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode == 0:
            return True
        else:
            logger.error(f"[滤镜] FFmpeg错误: {result.stderr}")
            return False
    except subprocess.TimeoutExpired:
        logger.error("[滤镜] FFmpeg处理超时")
        return False
    except Exception as e:
        logger.error(f"[滤镜] 处理异常: {e}")
        return False


def _get_video_duration(video_path: str) -> float:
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


def _get_video_dimensions(video_path: str) -> Tuple[int, int]:
    """获取视频宽高，失败时返回 (1080, 1920)"""
    try:
        cmd = [
            'ffprobe', '-v', 'quiet',
            '-select_streams', 'v:0',
            '-show_entries', 'stream=width,height',
            '-of', 'csv=p=0:s=x',
            video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        parts = result.stdout.strip().split('x')
        return int(parts[0]), int(parts[1])
    except Exception:
        return 1080, 1920


# 导出主要接口
__all__ = [
    'process_video_with_effects_and_transitions',
    '__version__',
    'MODULE_DIR',
    'ASSETS_DIR'
]
