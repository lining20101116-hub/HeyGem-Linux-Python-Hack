"""
特效调度器 (Effect Scheduler)
==============================

负责:
1. 根据密度设置确定特效触发时机
2. 选择合适的特效类型
3. 管理特效时间避免冲突
4. 生成片段边界的转场配置
5. 【新增】智能结构模式调度（抖音爆款黄金视觉结构）

触发模式:
- RANDOM: 随机触发（默认模式）
- SMART_STRUCTURE: 智能结构模式（0-3秒钩子、3-7秒节奏、7-15秒氛围、最后3秒CTA）
"""

import random
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum

from .special_effects_engine import EffectType, EffectTrigger
from .transition_engine import TransitionType, TransitionConfig

try:
    from y_utils.logger import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("effect_scheduler")


class EffectDensity(Enum):
    """特效密度级别"""
    LOW = "low"       # 每分钟1-2个特效
    MEDIUM = "medium" # 每分钟3-5个特效
    HIGH = "high"     # 每分钟6-10个特效


class TriggerMode(Enum):
    """特效触发模式"""
    RANDOM = "random"           # 随机触发（现有模式）
    SMART_STRUCTURE = "smart"   # 智能结构模式（抖音爆款黄金结构）


@dataclass
class SchedulerConfig:
    """调度器配置"""
    density: EffectDensity = EffectDensity.MEDIUM
    trigger_mode: TriggerMode = TriggerMode.RANDOM  # 【新增】触发模式
    random_seed: Optional[int] = None
    min_effect_interval: float = 3.0  # 特效之间的最小间隔（秒）
    excluded_zones: List[Tuple[float, float]] = field(default_factory=list)  # 排除区域
    preferred_effects: List[EffectType] = field(default_factory=list)  # 优先使用的特效
    effect_weights: Dict[EffectType, float] = field(default_factory=dict)  # 特效权重
    avoid_segment_boundaries: bool = True  # 避免在片段边界触发特效
    boundary_buffer: float = 0.5  # 边界缓冲区（秒）


class EffectScheduler:
    """
    特效调度器

    负责:
    1. 根据视频时长和密度设置计算特效数量
    2. 随机选择特效触发时间点
    3. 避免特效时间冲突
    4. 生成转场配置
    """

    # 密度对应的每分钟特效数量范围
    DENSITY_EFFECTS_PER_MINUTE = {
        EffectDensity.LOW: (1, 2),
        EffectDensity.MEDIUM: (3, 5),
        EffectDensity.HIGH: (6, 10)
    }

    # 默认特效权重（数值越高越容易被选中）
    DEFAULT_WEIGHTS = {
        # 基础特效
        EffectType.SHAKE: 3.0,
        EffectType.FLASH: 2.5,
        EffectType.ZOOM_PULSE: 2.5,
        EffectType.CHROMATIC_ABERRATION: 2.0,
        EffectType.GLITCH_LINES: 3.0,
        EffectType.BLUR_FOCUS: 1.5,
        EffectType.COLOR_SHIFT: 1.5,
        EffectType.NEGATIVE: 1.0,
        EffectType.PIXELATE: 1.5,
        # 镜头冲击特效（代码生成，高权重）
        EffectType.CAMERA_HIT: 4.0,            # 镜头冲击 - 较高权重
        EffectType.GLASS_CRACK: 3.5,           # 玻璃裂纹 - 较高权重
        EffectType.GLASS_SHATTER_INTENSE: 3.0, # 强烈炸裂 - 中等权重（视觉冲击强）
        # 【新增】节奏类特效（高权重 - 抖音爆款核心）
        EffectType.FLASH_BLACK: 3.5,           # 卡点闪黑 - 高权重
        EffectType.ENERGY_WAVE: 3.0,           # 能量波冲击 - 高权重
        EffectType.MOTION_BLUR: 2.5,           # 运动模糊 - 中等权重
        # 【新增】氛围滤镜（中等权重 - 持续时间较长）
        EffectType.TEAL_ORANGE: 2.0,           # Teal-Orange电影色调
        EffectType.CYBERPUNK: 2.0,             # 赛博朋克
        EffectType.SOFT_GLOW: 1.8,             # 柔光
        EffectType.HDR_SHARPEN: 1.5,           # HDR锐化
        EffectType.WARM_TONE: 1.5,             # 暖色调
        EffectType.COOL_TONE: 1.5,             # 冷色调
        # 【新增】高级动效（中等权重）
        EffectType.SPEED_LINES: 2.5,           # 速度线
        EffectType.MOTION_TRAIL: 2.5,          # 拖尾效果
        # 素材叠加特效权重较低（需要素材支持）
        EffectType.GLASS_SHATTER: 0.5,
        EffectType.CONFETTI: 0.5,
        EffectType.SPARKLES: 0.5,
    }

    # 特效时长范围
    EFFECT_DURATIONS = {
        # 基础特效
        EffectType.SHAKE: (0.3, 0.8),
        EffectType.FLASH: (0.1, 0.3),
        EffectType.ZOOM_PULSE: (0.5, 1.5),
        EffectType.CHROMATIC_ABERRATION: (0.2, 0.5),
        EffectType.GLITCH_LINES: (0.2, 0.6),
        EffectType.BLUR_FOCUS: (0.3, 0.8),
        EffectType.COLOR_SHIFT: (0.5, 1.0),
        EffectType.NEGATIVE: (0.2, 0.5),
        EffectType.PIXELATE: (0.3, 0.6),
        # 镜头冲击特效时长（0.5-1秒，强烈短促）
        EffectType.CAMERA_HIT: (0.5, 0.8),
        EffectType.GLASS_CRACK: (0.6, 1.0),
        EffectType.GLASS_SHATTER_INTENSE: (0.5, 1.0),
        # 【新增】节奏类特效（短促有力）
        EffectType.FLASH_BLACK: (0.1, 0.3),    # 卡点闪黑 - 极短促
        EffectType.ENERGY_WAVE: (0.5, 1.0),    # 能量波 - 中等时长
        EffectType.MOTION_BLUR: (0.3, 0.8),    # 运动模糊 - 中等时长
        # 【新增】氛围滤镜（持续时间较长）
        EffectType.TEAL_ORANGE: (2.0, 5.0),    # 电影色调 - 长时间应用
        EffectType.CYBERPUNK: (2.0, 5.0),      # 赛博朋克 - 长时间应用
        EffectType.SOFT_GLOW: (1.5, 3.0),      # 柔光 - 中长时间
        EffectType.HDR_SHARPEN: (1.5, 3.0),    # HDR锐化 - 中长时间
        EffectType.WARM_TONE: (2.0, 4.0),      # 暖色调 - 长时间
        EffectType.COOL_TONE: (2.0, 4.0),      # 冷色调 - 长时间
        # 【新增】高级动效
        EffectType.SPEED_LINES: (0.5, 1.5),    # 速度线 - 中等时长
        EffectType.MOTION_TRAIL: (0.5, 1.0),   # 拖尾 - 中等时长
        # 素材叠加特效
        EffectType.GLASS_SHATTER: (1.0, 2.0),
        EffectType.CONFETTI: (1.5, 3.0),
        EffectType.SPARKLES: (1.0, 2.0),
    }

    def __init__(self, config: SchedulerConfig = None, asset_manager=None):
        """
        初始化调度器

        Args:
            config: 调度器配置
            asset_manager: 素材管理器（用于获取素材特效资源）
        """
        self.config = config or SchedulerConfig()
        self.asset_manager = asset_manager

        # 设置随机种子
        if self.config.random_seed is not None:
            random.seed(self.config.random_seed)

    def schedule_effects_for_video(
        self,
        video_duration: float,
        segment_info: Optional[List[Dict]] = None
    ) -> List[EffectTrigger]:
        """
        为视频生成特效触发时间表

        Args:
            video_duration: 视频总时长（秒）
            segment_info: 片段信息列表 [{"start": 0, "end": 5, "type": "digital"}, ...]

        Returns:
            特效触发列表
        """
        if video_duration <= 0:
            return []

        # 计算目标特效数量
        min_effects, max_effects = self.DENSITY_EFFECTS_PER_MINUTE[self.config.density]
        minutes = video_duration / 60.0

        target_count = int(random.uniform(min_effects, max_effects) * minutes)
        target_count = max(1, target_count)  # 至少1个特效

        # 对于很短的视频，减少特效数量
        if video_duration < 10:
            target_count = min(1, target_count)
        elif video_duration < 30:
            target_count = min(3, target_count)

        logger.info(f"[调度] 视频时长: {video_duration:.1f}s, 目标特效数: {target_count}")

        # 构建排除区域
        exclusion_zones = list(self.config.excluded_zones)

        # 添加片段边界排除区域
        if segment_info and self.config.avoid_segment_boundaries:
            buffer = self.config.boundary_buffer
            for seg in segment_info:
                start = seg.get('start', 0)
                end = seg.get('end', 0)
                exclusion_zones.append((start - buffer, start + buffer))
                exclusion_zones.append((end - buffer, end + buffer))

        # 添加视频开头和结尾的排除区域
        exclusion_zones.append((0, 1.0))  # 开头1秒
        exclusion_zones.append((video_duration - 1.0, video_duration))  # 结尾1秒

        # 生成特效触发
        triggers = []
        used_times = set()
        attempts = 0
        max_attempts = target_count * 20

        while len(triggers) < target_count and attempts < max_attempts:
            attempts += 1

            # 随机生成时间点
            start_time = random.uniform(1.0, video_duration - 2.0)

            # 检查是否在排除区域
            if self._is_in_exclusion_zone(start_time, exclusion_zones):
                continue

            # 检查最小间隔
            if any(abs(start_time - t) < self.config.min_effect_interval for t in used_times):
                continue

            # 选择特效类型
            effect_type = self._select_effect_type()

            # 确定特效时长和强度
            duration = self._determine_effect_duration(effect_type)
            intensity = random.uniform(0.5, 1.0)

            # 获取素材路径（如果需要）
            asset_path = None
            if effect_type in [EffectType.GLASS_SHATTER, EffectType.CONFETTI,
                              EffectType.SPARKLES, EffectType.FIRE_BURST,
                              EffectType.LIGHTNING, EffectType.SMOKE]:
                if self.asset_manager:
                    asset_path = self.asset_manager.get_effect_asset(effect_type.value)
                else:
                    # 没有素材管理器，跳过素材特效
                    continue

            trigger = EffectTrigger(
                effect_type=effect_type,
                start_time=start_time,
                duration=duration,
                intensity=intensity,
                asset_path=asset_path
            )

            triggers.append(trigger)
            used_times.add(start_time)

        # 按时间排序
        triggers.sort(key=lambda t: t.start_time)

        logger.info(f"[调度] ✅ 生成了 {len(triggers)} 个特效触发点")
        for i, t in enumerate(triggers):
            logger.info(f"  [{i+1}] 🎯 {t.effect_type.value} @ {t.start_time:.2f}s, "
                        f"时长: {t.duration:.2f}s, 强度: {t.intensity:.2f}")

        return triggers

    def schedule_smart_effects(
        self,
        video_duration: float,
        segment_info: Optional[List[Dict]] = None
    ) -> List[EffectTrigger]:
        """
        智能结构模式调度 - 基于抖音爆款视频的黄金视觉结构

        黄金结构:
        - 0-3秒：强钩子特效（闪光、缩放、故障、能量波）
        - 3-7秒：节奏+转场特效（震动、色差、运动模糊）
        - 7-15秒：氛围滤镜（柔光、电影色调）
        - 最后3秒：CTA强提醒（闪光）

        Args:
            video_duration: 视频总时长（秒）
            segment_info: 片段信息列表（可选）

        Returns:
            特效触发列表
        """
        if video_duration <= 0:
            return []

        triggers = []

        logger.info(f"[调度] 使用智能结构模式，视频时长: {video_duration:.1f}s")

        # ===== 1. 钩子区域 (0-3秒) =====
        # 强视觉冲击，快速抓住注意力
        hook_effects = [
            EffectType.FLASH,
            EffectType.ZOOM_PULSE,
            EffectType.GLITCH_LINES,
            EffectType.ENERGY_WAVE,
            EffectType.FLASH_BLACK,
            EffectType.CAMERA_HIT,
        ]

        if video_duration > 1.5:
            hook_time = random.uniform(0.5, min(2.5, video_duration - 1))
            hook_effect = random.choice(hook_effects)
            triggers.append(EffectTrigger(
                effect_type=hook_effect,
                start_time=hook_time,
                duration=self._determine_effect_duration(hook_effect) * 0.8,  # 稍短促
                intensity=1.0  # 最大强度
            ))
            logger.info(f"  [钩子] {hook_effect.value} @ {hook_time:.2f}s")

        # ===== 2. 节奏区域 (3-7秒) =====
        # 快节奏，保持观看留存
        rhythm_effects = [
            EffectType.SHAKE,
            EffectType.CHROMATIC_ABERRATION,
            EffectType.MOTION_BLUR,
            EffectType.SPEED_LINES,
            EffectType.GLASS_CRACK,
        ]

        if video_duration > 5:
            rhythm_start = 3.0
            rhythm_end = min(7.0, video_duration - 3)

            if rhythm_end > rhythm_start + 1:
                rhythm_time = random.uniform(rhythm_start + 0.5, rhythm_end - 0.5)
                rhythm_effect = random.choice(rhythm_effects)
                triggers.append(EffectTrigger(
                    effect_type=rhythm_effect,
                    start_time=rhythm_time,
                    duration=self._determine_effect_duration(rhythm_effect),
                    intensity=0.8
                ))
                logger.info(f"  [节奏] {rhythm_effect.value} @ {rhythm_time:.2f}s")

        # ===== 3. 氛围区域 (7-15秒) =====
        # 氛围感，提升完播率
        atmosphere_effects = [
            EffectType.SOFT_GLOW,
            EffectType.TEAL_ORANGE,
            EffectType.CYBERPUNK,
            EffectType.WARM_TONE,
            EffectType.COOL_TONE,
            EffectType.VIGNETTE_PULSE,
        ]

        if video_duration > 10:
            atmo_start = max(7.0, video_duration * 0.3)
            atmo_end = min(15.0, video_duration - 5)

            if atmo_end > atmo_start + 2:
                atmo_time = random.uniform(atmo_start, atmo_end - 2)
                atmo_effect = random.choice(atmosphere_effects)
                # 氛围效果持续较长时间
                atmo_duration = min(3.0, (atmo_end - atmo_time) * 0.8)
                triggers.append(EffectTrigger(
                    effect_type=atmo_effect,
                    start_time=atmo_time,
                    duration=atmo_duration,
                    intensity=0.6  # 中等强度，不喧宾夺主
                ))
                logger.info(f"  [氛围] {atmo_effect.value} @ {atmo_time:.2f}s, 时长: {atmo_duration:.2f}s")

        # ===== 4. CTA区域 (最后3秒) =====
        # 强提醒，引导互动
        cta_effects = [
            EffectType.FLASH,
            EffectType.FLASH_BLACK,
            EffectType.ZOOM_PULSE,
        ]

        if video_duration > 5:
            cta_time = video_duration - random.uniform(1.5, 2.5)
            cta_effect = random.choice(cta_effects)
            triggers.append(EffectTrigger(
                effect_type=cta_effect,
                start_time=cta_time,
                duration=0.2,  # 极短促
                intensity=0.9
            ))
            logger.info(f"  [CTA] {cta_effect.value} @ {cta_time:.2f}s")

        # 按时间排序
        triggers.sort(key=lambda t: t.start_time)

        logger.info(f"[调度] ✅ 智能模式生成了 {len(triggers)} 个特效触发点")

        return triggers

    def generate_transitions_for_segments(
        self,
        segment_info: List[Dict],
        transition_type: str,
        duration: float,
        enable_dm_transition: bool = True,
        enable_mm_transition: bool = True,
        asset_manager=None
    ) -> List[TransitionConfig]:
        """
        为片段边界生成转场配置

        Args:
            segment_info: 片段信息列表 [{"start": 0, "end": 5, "type": "digital"}, ...]
            transition_type: 转场类型字符串
            duration: 转场时长
            enable_dm_transition: 数字人↔素材边界是否启用转场
            enable_mm_transition: 素材↔素材边界是否启用转场
            asset_manager: 素材管理器

        Returns:
            转场配置列表（数量为 len(segment_info) - 1）
        """
        if len(segment_info) < 2:
            return []

        transitions = []

        # 解析转场类型
        try:
            trans_type = TransitionType(transition_type)
        except ValueError:
            trans_type = TransitionType.FADE

        for i in range(len(segment_info) - 1):
            seg_a = segment_info[i]
            seg_b = segment_info[i + 1]

            type_a = seg_a.get('type', 'digital')
            type_b = seg_b.get('type', 'digital')

            # 判断边界类型
            is_dm_boundary = type_a != type_b
            is_mm_boundary = type_a == 'material' and type_b == 'material'

            # 决定是否应用转场
            should_apply = False
            if is_dm_boundary and enable_dm_transition:
                should_apply = True
            elif is_mm_boundary and enable_mm_transition:
                should_apply = True

            if should_apply:
                # 获取素材路径（如果是素材叠加转场）
                asset_path = None
                if trans_type in [TransitionType.GLITCH, TransitionType.INK_SPLASH,
                                  TransitionType.GLASS_SHATTER, TransitionType.FIRE_WIPE]:
                    if asset_manager:
                        asset_path = asset_manager.get_transition_asset(trans_type.value)

                config = TransitionConfig(
                    transition_type=trans_type,
                    duration=duration,
                    asset_path=asset_path
                )
            else:
                # 不应用转场，使用0时长的fade（相当于硬切）
                config = TransitionConfig(
                    transition_type=TransitionType.FADE,
                    duration=0.0
                )

            transitions.append(config)

        logger.info(f"[调度] 为 {len(segment_info)} 个片段生成了 {len(transitions)} 个转场配置")

        return transitions

    def _is_in_exclusion_zone(
        self,
        time: float,
        zones: List[Tuple[float, float]]
    ) -> bool:
        """检查时间点是否在排除区域内"""
        for start, end in zones:
            if start <= time <= end:
                return True
        return False

    def _select_effect_type(self) -> EffectType:
        """选择特效类型"""
        # 使用优先特效列表或默认候选
        if self.config.preferred_effects:
            candidates = self.config.preferred_effects
        else:
            # 默认只使用代码生成特效（不依赖素材）
            candidates = [
                # 基础特效
                EffectType.SHAKE,
                EffectType.FLASH,
                EffectType.ZOOM_PULSE,
                EffectType.CHROMATIC_ABERRATION,
                EffectType.GLITCH_LINES,
                EffectType.COLOR_SHIFT,
                # 镜头冲击特效
                EffectType.CAMERA_HIT,
                EffectType.GLASS_CRACK,
                EffectType.GLASS_SHATTER_INTENSE,
                # 【新增】节奏类特效
                EffectType.FLASH_BLACK,
                EffectType.ENERGY_WAVE,
                EffectType.MOTION_BLUR,
                # 【新增】氛围滤镜
                EffectType.TEAL_ORANGE,
                EffectType.CYBERPUNK,
                EffectType.SOFT_GLOW,
                EffectType.HDR_SHARPEN,
                EffectType.WARM_TONE,
                EffectType.COOL_TONE,
                # 【新增】高级动效
                EffectType.SPEED_LINES,
                EffectType.MOTION_TRAIL,
            ]

        # 获取权重
        weights = []
        for effect in candidates:
            weight = self.config.effect_weights.get(
                effect,
                self.DEFAULT_WEIGHTS.get(effect, 1.0)
            )
            weights.append(weight)

        # 加权随机选择
        return random.choices(candidates, weights=weights, k=1)[0]

    def _determine_effect_duration(self, effect_type: EffectType) -> float:
        """确定特效时长"""
        min_dur, max_dur = self.EFFECT_DURATIONS.get(
            effect_type,
            (0.3, 0.8)
        )
        return random.uniform(min_dur, max_dur)


# 便捷函数
def schedule_random_effects(
    video_duration: float,
    density: str = "medium",
    seed: Optional[int] = None
) -> List[EffectTrigger]:
    """
    便捷函数：生成随机特效时间表

    Args:
        video_duration: 视频时长（秒）
        density: 密度级别 (low/medium/high)
        seed: 随机种子

    Returns:
        特效触发列表
    """
    density_map = {
        "low": EffectDensity.LOW,
        "medium": EffectDensity.MEDIUM,
        "high": EffectDensity.HIGH
    }

    config = SchedulerConfig(
        density=density_map.get(density, EffectDensity.MEDIUM),
        random_seed=seed
    )

    scheduler = EffectScheduler(config)
    return scheduler.schedule_effects_for_video(video_duration)
