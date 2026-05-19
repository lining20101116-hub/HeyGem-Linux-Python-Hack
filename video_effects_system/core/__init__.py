"""
核心模块
"""

from .transition_engine import TransitionEngine, TransitionType, TransitionConfig, ClipSegment
from .special_effects_engine import SpecialEffectsEngine, EffectType, EffectTrigger
from .effect_scheduler import EffectScheduler, SchedulerConfig, EffectDensity
from .asset_manager import AssetManager, AssetInfo, get_asset_manager

__all__ = [
    'TransitionEngine',
    'TransitionType',
    'TransitionConfig',
    'ClipSegment',
    'SpecialEffectsEngine',
    'EffectType',
    'EffectTrigger',
    'EffectScheduler',
    'SchedulerConfig',
    'EffectDensity',
    'AssetManager',
    'AssetInfo',
    'get_asset_manager'
]
