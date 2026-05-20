"""
封面预设模板定义

提供系统预设的封面模板，包括竖版和横版两种方向。
每个模板包含完整的配置信息，可以直接应用到封面生成。
"""

import json
from typing import List, Dict, Any


# ==================== 方向配置 ====================

ORIENTATION_CONFIGS = {
    "vertical": {
        "width": 1080,
        "height": 1920,
        "aspect_ratio": "9:16",
        "default_font_size": 72,
        "max_text_width_ratio": 0.85,
        "description": "竖版 (9:16) - 适合抖音、快手"
    },
    "horizontal": {
        "width": 1920,
        "height": 1080,
        "aspect_ratio": "16:9",
        "default_font_size": 64,
        "max_text_width_ratio": 0.8,
        "description": "横版 (16:9) - 适合B站、YouTube"
    }
}


# ==================== 预设模板 ====================

PRESET_TEMPLATES: List[Dict[str, Any]] = [
    # ========== 竖版模板 ==========
    {
        "name": "经典白字黑边",
        "description": "简洁大气的经典风格，适合各种场景",
        "orientation": "vertical",
        "config": {
            "version": "1.0",
            "layout": {
                "orientation": "vertical",
                "text_position": "center",
                "text_align": "center"
            },
            "font": {
                "font_file": "simhei.ttf",
                "font_size": 72,
                "line_spacing": 1.2
            },
            "text_style": {
                "primary_color": "#FFFFFF",
                "effect_type": "stroke",
                "effect_config": {
                    "stroke_color": "#000000",
                    "stroke_width": 4
                }
            },
            "effects": {},
            "overlay": {
                "enabled": True,
                "color": [0, 0, 0, 100]
            },
            "cover_duration": 2.0
        }
    },
    {
        "name": "霓虹闪耀",
        "description": "夜店风霓虹灯效果，适合潮流内容",
        "orientation": "vertical",
        "config": {
            "version": "1.0",
            "layout": {
                "orientation": "vertical",
                "text_position": "center",
                "text_align": "center"
            },
            "font": {
                "font_file": "simhei.ttf",
                "font_size": 80,
                "line_spacing": 1.3
            },
            "text_style": {
                "primary_color": "#FFFFFF"
            },
            "effects": {
                "neon": {
                    "enabled": True,
                    "core_color": "#FFFFFF",
                    "glow_color": "#FF00FF",
                    "glow_layers": 3,
                    "glow_spread": 8
                }
            },
            "overlay": {
                "enabled": True,
                "color": [0, 0, 0, 150]
            },
            "cover_duration": 2.0
        }
    },
    {
        "name": "抖音爆款红",
        "description": "醒目的红色渐变配黄色描边，高点击率风格",
        "orientation": "vertical",
        "config": {
            "version": "1.0",
            "layout": {
                "orientation": "vertical",
                "text_position": "center",
                "text_align": "center"
            },
            "font": {
                "font_file": "simhei.ttf",
                "font_size": 84,
                "line_spacing": 1.2
            },
            "text_style": {
                "primary_color": "#FF0000"
            },
            "effects": {
                "gradient": {
                    "enabled": True,
                    "type": "linear",
                    "direction": "vertical",
                    "colors": ["#FF6B6B", "#FF0000"]
                },
                "multi_stroke": {
                    "enabled": True,
                    "layers": [
                        {"color": "#FFFF00", "width": 3},
                        {"color": "#000000", "width": 6}
                    ]
                }
            },
            "overlay": {
                "enabled": True,
                "color": [0, 0, 0, 80]
            },
            "cover_duration": 2.0
        }
    },
    {
        "name": "立体阴影",
        "description": "3D立体文字效果，有层次感",
        "orientation": "vertical",
        "config": {
            "version": "1.0",
            "layout": {
                "orientation": "vertical",
                "text_position": "center",
                "text_align": "center"
            },
            "font": {
                "font_file": "simhei.ttf",
                "font_size": 76,
                "line_spacing": 1.2
            },
            "text_style": {
                "primary_color": "#FFFFFF",
                "effect_config": {
                    "stroke_color": "#333333",
                    "stroke_width": 2
                }
            },
            "effects": {
                "shadow": {
                    "enabled": True,
                    "color": "#000000",
                    "offset_x": 6,
                    "offset_y": 6,
                    "blur": 0,
                    "opacity": 1.0
                }
            },
            "overlay": {
                "enabled": True,
                "color": [0, 0, 0, 100]
            },
            "cover_duration": 2.0
        }
    },
    {
        "name": "青春活力",
        "description": "彩虹渐变配发光效果，适合年轻内容",
        "orientation": "vertical",
        "config": {
            "version": "1.0",
            "layout": {
                "orientation": "vertical",
                "text_position": "center",
                "text_align": "center"
            },
            "font": {
                "font_file": "simhei.ttf",
                "font_size": 72,
                "line_spacing": 1.2
            },
            "text_style": {
                "primary_color": "#FFFFFF"
            },
            "effects": {
                "gradient": {
                    "enabled": True,
                    "type": "linear",
                    "direction": "vertical",
                    "colors": ["#FF6B6B", "#4ECDC4", "#45B7D1"]
                },
                "glow": {
                    "enabled": True,
                    "color": "#FFFFFF",
                    "radius": 8,
                    "intensity": 0.5
                }
            },
            "overlay": {
                "enabled": True,
                "color": [0, 0, 0, 100]
            },
            "cover_duration": 2.0
        }
    },
    {
        "name": "金色奢华",
        "description": "金色渐变配深色描边，高端大气",
        "orientation": "vertical",
        "config": {
            "version": "1.0",
            "layout": {
                "orientation": "vertical",
                "text_position": "center",
                "text_align": "center"
            },
            "font": {
                "font_file": "simhei.ttf",
                "font_size": 76,
                "line_spacing": 1.2
            },
            "text_style": {
                "primary_color": "#FFD700"
            },
            "effects": {
                "gradient": {
                    "enabled": True,
                    "type": "linear",
                    "direction": "vertical",
                    "colors": ["#FFD700", "#FFA500", "#FF8C00"]
                },
                "multi_stroke": {
                    "enabled": True,
                    "layers": [
                        {"color": "#8B4513", "width": 2},
                        {"color": "#000000", "width": 5}
                    ]
                }
            },
            "overlay": {
                "enabled": True,
                "color": [0, 0, 0, 120]
            },
            "cover_duration": 2.0
        }
    },
    {
        "name": "清新蓝绿",
        "description": "蓝绿渐变，清新自然风格",
        "orientation": "vertical",
        "config": {
            "version": "1.0",
            "layout": {
                "orientation": "vertical",
                "text_position": "center",
                "text_align": "center"
            },
            "font": {
                "font_file": "simhei.ttf",
                "font_size": 72,
                "line_spacing": 1.2
            },
            "text_style": {
                "primary_color": "#FFFFFF"
            },
            "effects": {
                "gradient": {
                    "enabled": True,
                    "type": "linear",
                    "direction": "horizontal",
                    "colors": ["#00CED1", "#20B2AA", "#3CB371"]
                },
                "glow": {
                    "enabled": True,
                    "color": "#00CED1",
                    "radius": 6,
                    "intensity": 0.4
                }
            },
            "overlay": {
                "enabled": True,
                "color": [0, 0, 0, 100]
            },
            "cover_duration": 2.0
        }
    },

    # ========== 横版模板 ==========
    {
        "name": "横版简约",
        "description": "适合横屏视频的简洁风格",
        "orientation": "horizontal",
        "config": {
            "version": "1.0",
            "layout": {
                "orientation": "horizontal",
                "text_position": "center",
                "text_align": "center"
            },
            "font": {
                "font_file": "simhei.ttf",
                "font_size": 64,
                "line_spacing": 1.2
            },
            "text_style": {
                "primary_color": "#FFFFFF",
                "effect_config": {
                    "stroke_color": "#000000",
                    "stroke_width": 3
                }
            },
            "effects": {},
            "overlay": {
                "enabled": True,
                "color": [0, 0, 0, 100]
            },
            "cover_duration": 2.0
        }
    },
    {
        "name": "横版影视感",
        "description": "电影字幕风格，底部显示",
        "orientation": "horizontal",
        "config": {
            "version": "1.0",
            "layout": {
                "orientation": "horizontal",
                "text_position": "bottom",
                "text_align": "center"
            },
            "font": {
                "font_file": "simhei.ttf",
                "font_size": 56,
                "line_spacing": 1.3
            },
            "text_style": {
                "primary_color": "#F5F5DC"
            },
            "effects": {
                "shadow": {
                    "enabled": True,
                    "color": "#000000",
                    "offset_x": 2,
                    "offset_y": 2,
                    "blur": 4,
                    "opacity": 0.8
                }
            },
            "overlay": {
                "enabled": True,
                "color": [0, 0, 0, 80]
            },
            "cover_duration": 2.0
        }
    }
]


def get_preset_templates() -> List[Dict[str, Any]]:
    """获取所有预设模板"""
    return PRESET_TEMPLATES


def get_preset_templates_by_orientation(orientation: str) -> List[Dict[str, Any]]:
    """根据方向获取预设模板"""
    return [t for t in PRESET_TEMPLATES if t.get('orientation') == orientation]


def get_preset_template_by_name(name: str) -> Dict[str, Any]:
    """根据名称获取预设模板"""
    for template in PRESET_TEMPLATES:
        if template.get('name') == name:
            return template
    return None


def get_orientation_config(orientation: str) -> Dict[str, Any]:
    """获取方向配置"""
    return ORIENTATION_CONFIGS.get(orientation, ORIENTATION_CONFIGS['vertical'])


def template_to_json(template: Dict[str, Any]) -> str:
    """将模板配置转换为JSON字符串"""
    return json.dumps(template.get('config', {}), ensure_ascii=False)


# ==================== 便捷函数 ====================

def list_template_names() -> List[str]:
    """列出所有模板名称"""
    return [t['name'] for t in PRESET_TEMPLATES]


def list_vertical_templates() -> List[str]:
    """列出所有竖版模板名称"""
    return [t['name'] for t in PRESET_TEMPLATES if t['orientation'] == 'vertical']


def list_horizontal_templates() -> List[str]:
    """列出所有横版模板名称"""
    return [t['name'] for t in PRESET_TEMPLATES if t['orientation'] == 'horizontal']


if __name__ == '__main__':
    # 打印所有模板信息
    print("=== 封面预设模板 ===\n")

    print("竖版模板:")
    for t in get_preset_templates_by_orientation('vertical'):
        print(f"  - {t['name']}: {t['description']}")

    print("\n横版模板:")
    for t in get_preset_templates_by_orientation('horizontal'):
        print(f"  - {t['name']}: {t['description']}")

    print(f"\n总计: {len(PRESET_TEMPLATES)} 个模板")
