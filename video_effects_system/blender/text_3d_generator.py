"""
3D‡Wh (3D Text Generator)
=================================

úŽBlender„3DWUh
/Í3DHœŒ¨;
"""

import os
from typing import Optional, Tuple, List
from dataclasses import dataclass, field

from .blender_bridge import BlenderBridge, BlenderEffect, BlenderConfig

try:
    from y_utils.logger import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("text_3d_generator")


@dataclass
class Text3DStyle:
    """3D‡W7Mn"""
    color: Tuple[float, float, float] = (1.0, 0.8, 0.0)  # RGB 0-1
    extrude: float = 0.1  # $úñ¦
    bevel_depth: float = 0.02  # Òñ¦
    metallic: float = 0.5  # Ñ^¦
    roughness: float = 0.3  # —Ù¦
    emission_strength: float = 0.0  # ÑI:¦
    font_path: Optional[str] = None  # êšIWS


# „¾3D7
PRESET_3D_STYLES = {
    "gold": Text3DStyle(
        color=(1.0, 0.8, 0.2),
        metallic=0.95,
        roughness=0.2
    ),
    "silver": Text3DStyle(
        color=(0.9, 0.9, 0.95),
        metallic=0.95,
        roughness=0.15
    ),
    "neon_blue": Text3DStyle(
        color=(0.2, 0.5, 1.0),
        emission_strength=5.0,
        metallic=0.0
    ),
    "neon_pink": Text3DStyle(
        color=(1.0, 0.2, 0.6),
        emission_strength=5.0,
        metallic=0.0
    ),
    "glass": Text3DStyle(
        color=(0.8, 0.9, 1.0),
        metallic=0.0,
        roughness=0.1
    ),
    "bronze": Text3DStyle(
        color=(0.8, 0.5, 0.2),
        metallic=0.8,
        roughness=0.4
    ),
}


class Text3DGenerator:
    """
    3D‡Wh

    (Blender2Ó3DWUyH
    """

    def __init__(self, blender_path: Optional[str] = None):
        """
        Ë3D‡Wh

        Args:
            blender_path: BlenderïgL‡öï„
        """
        self.bridge = BlenderBridge(blender_path)

    @property
    def is_available(self) -> bool:
        """ÀåBlender/&ï("""
        return self.bridge.is_available

    def generate_metal_text(
        self,
        text: str,
        output_path: str,
        duration: float = 3.0,
        style: str = "gold"
    ) -> Tuple[bool, str]:
        """
        Ñ^(3D‡W

        Args:
            text: ‡W…¹
            output_path: “úÆ‘ï„
            duration: ¨;ö
            style: „¾7 (gold/silver/bronze)

        Returns:
            (success, message)
        """
        style_config = PRESET_3D_STYLES.get(style, PRESET_3D_STYLES["gold"])

        return self.bridge.render_3d_text(
            text=text,
            output_path=output_path,
            effect=BlenderEffect.METAL_3D,
            duration=duration,
            color=style_config.color
        )

    def generate_neon_text(
        self,
        text: str,
        output_path: str,
        duration: float = 3.0,
        style: str = "neon_blue"
    ) -> Tuple[bool, str]:
        """
        yoHœ3D‡W

        Args:
            text: ‡W…¹
            output_path: “úÆ‘ï„
            duration: ¨;ö
            style: „¾7 (neon_blue/neon_pink)

        Returns:
            (success, message)
        """
        style_config = PRESET_3D_STYLES.get(style, PRESET_3D_STYLES["neon_blue"])

        return self.bridge.render_3d_text(
            text=text,
            output_path=output_path,
            effect=BlenderEffect.NEON_3D,
            duration=duration,
            color=style_config.color
        )

    def generate_glass_text(
        self,
        text: str,
        output_path: str,
        duration: float = 3.0
    ) -> Tuple[bool, str]:
        """
        »ƒHœ3D‡W

        Args:
            text: ‡W…¹
            output_path: “úÆ‘ï„
            duration: ¨;ö

        Returns:
            (success, message)
        """
        style_config = PRESET_3D_STYLES["glass"]

        return self.bridge.render_3d_text(
            text=text,
            output_path=output_path,
            effect=BlenderEffect.GLASS_3D,
            duration=duration,
            color=style_config.color
        )

    def generate_particle_assemble(
        self,
        text: str,
        output_path: str,
        duration: float = 3.0,
        color: Tuple[float, float, float] = (1.0, 0.5, 0.0)
    ) -> Tuple[bool, str]:
        """
        ’PZ‡WHœ

        Args:
            text: ‡W…¹
            output_path: “úÆ‘ï„
            duration: ¨;ö
            color: ’Pœr

        Returns:
            (success, message)
        """
        return self.bridge.render_particle_text(
            text=text,
            output_path=output_path,
            effect=BlenderEffect.PARTICLE_ASSEMBLE,
            duration=duration,
            color=color
        )

    def generate_particle_explode(
        self,
        text: str,
        output_path: str,
        duration: float = 3.0,
        color: Tuple[float, float, float] = (1.0, 0.3, 0.1)
    ) -> Tuple[bool, str]:
        """
        ’P¸‡WHœ

        Args:
            text: ‡W…¹
            output_path: “úÆ‘ï„
            duration: ¨;ö
            color: ’Pœr

        Returns:
            (success, message)
        """
        return self.bridge.render_particle_text(
            text=text,
            output_path=output_path,
            effect=BlenderEffect.PARTICLE_EXPLODE,
            duration=duration,
            color=color
        )


def render_3d_subtitle(
    text: str,
    output_path: str,
    effect_type: str = "metal_3d",
    duration: float = 3.0,
    style: str = "gold"
) -> Tuple[bool, str]:
    """
    ¿wýp2Ó3DWU

    Args:
        text: WU‡W
        output_path: “úï„
        effect_type: Hœ{‹ (metal_3d/neon_3d/glass_3d/particle_assemble/particle_explode)
        duration: ö
        style: „¾7

    Returns:
        (success, message)
    """
    generator = Text3DGenerator()

    if not generator.is_available:
        return False, "Blenderï(÷H‰ÅBlender"

    effect_map = {
        "metal_3d": generator.generate_metal_text,
        "neon_3d": generator.generate_neon_text,
        "glass_3d": generator.generate_glass_text,
        "particle_assemble": generator.generate_particle_assemble,
        "particle_explode": generator.generate_particle_explode,
    }

    render_func = effect_map.get(effect_type, generator.generate_metal_text)

    if effect_type in ["metal_3d", "neon_3d"]:
        return render_func(text, output_path, duration, style)
    else:
        return render_func(text, output_path, duration)
