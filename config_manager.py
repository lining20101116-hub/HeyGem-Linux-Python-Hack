"""
配置管理模块
统一管理应用配置，包括服务器URL、视频合成等配置
"""

import os
import configparser

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

# 全局配置变量
_config = None
_download_url_prefix = 'http://0.0.0.0:8881/'
_upload_base_prefix = 'http://0.0.0.0:8881/'
_result_dir = './result'
_temp_dir = './temp'
_data_dir = './data'

def load_config():
    """加载配置文件"""
    global _config
    if _config is None:
        _config = configparser.ConfigParser()
        config_path = os.path.join("config", "config.ini")

        if os.path.exists(config_path):
            _config.read(config_path, encoding='utf-8')
            logger.info(f"配置文件加载成功: {config_path}")
        else:
            logger.warning(f"配置文件不存在: {config_path}，使用默认配置")

    return _config

def get_server_config():
    """获取服务器相关配置"""
    global _download_url_prefix, _upload_base_prefix
    
    config = load_config()
    
    # 默认配置
    default_download_url = 'http://0.0.0.0:8881/'
    default_upload_base = 'http://0.0.0.0:8881/'
    
    try:
        if config.has_section('SERVER'):
            _download_url_prefix = config.get('SERVER', 'download_base', fallback=default_download_url)
            _upload_base_prefix = config.get('SERVER', 'upload_base', fallback=default_upload_base)
        else:
            _download_url_prefix = default_download_url
            _upload_base_prefix = default_upload_base
            
        logger.info(f"服务器配置: download_url_prefix={_download_url_prefix}, upload_base_prefix={_upload_base_prefix}")
        
    except Exception as e:
        logger.error(f"读取服务器配置失败: {str(e)}，使用默认配置")
        _download_url_prefix = default_download_url
        _upload_base_prefix = default_upload_base
    
    return {
        'download_url_prefix': _download_url_prefix,
        'upload_base_prefix': _upload_base_prefix
    }

def get_download_url_prefix():
    """获取下载URL前缀"""
    if _download_url_prefix == 'http://0.0.0.0:8881/':
        # 如果还是默认值，重新加载配置
        get_server_config()
    return _download_url_prefix

def get_upload_base_prefix():
    """获取上传基础URL前缀"""
    if _upload_base_prefix == 'http://0.0.0.0:8881/':
        # 如果还是默认值，重新加载配置
        get_server_config()
    return _upload_base_prefix

def get_video_synthesis_config():
    """获取视频合成相关配置"""
    config = load_config()
    
    # 确保服务器配置已加载
    get_server_config()

    # 默认配置
    default_config = {
        'num_workers': 1,
        'worker_timeout': 600
    }

    try:
        if config.has_section('VIDEO_SYNTHESIS'):
            num_workers = config.getint('VIDEO_SYNTHESIS', 'num_workers', fallback=default_config['num_workers'])
            worker_timeout = config.getint('VIDEO_SYNTHESIS', 'worker_timeout', fallback=default_config['worker_timeout'])
        else:
            num_workers = default_config['num_workers']
            worker_timeout = default_config['worker_timeout']

        logger.info(f"视频合成配置: num_workers={num_workers}, worker_timeout={worker_timeout}")
        return {
            'num_workers': num_workers,
            'worker_timeout': worker_timeout
        }
    except Exception as e:
        logger.error(f"读取视频合成配置失败: {str(e)}，使用默认配置")
        return default_config

def get_paths_config():
    """获取路径相关配置"""
    global _result_dir, _temp_dir, _data_dir

    config = load_config()

    # 默认配置
    default_result_dir = './result'
    default_temp_dir = './temp'
    default_data_dir = './data'

    try:
        if config.has_section('PATHS'):
            _result_dir = config.get('PATHS', 'result_dir', fallback=default_result_dir)
            _temp_dir = config.get('PATHS', 'temp_dir', fallback=default_temp_dir)
            _data_dir = config.get('PATHS', 'data_dir', fallback=default_data_dir)
        else:
            _result_dir = default_result_dir
            _temp_dir = default_temp_dir
            _data_dir = default_data_dir

        # 确保目录存在
        os.makedirs(_result_dir, exist_ok=True)
        os.makedirs(_temp_dir, exist_ok=True)
        os.makedirs(_data_dir, exist_ok=True)

        logger.info(f"路径配置: result_dir={_result_dir}, temp_dir={_temp_dir}, data_dir={_data_dir}")

    except Exception as e:
        logger.error(f"读取路径配置失败: {str(e)}，使用默认配置")
        _result_dir = default_result_dir
        _temp_dir = default_temp_dir
        _data_dir = default_data_dir

    return {
        'result_dir': _result_dir,
        'temp_dir': _temp_dir,
        'data_dir': _data_dir
    }

def get_result_dir():
    """获取视频输出目录"""
    global _result_dir
    if _result_dir == './result':
        # 如果还是默认值，重新加载配置
        get_paths_config()
    return _result_dir

def get_temp_dir():
    """获取临时文件目录"""
    global _temp_dir
    if _temp_dir == './temp':
        # 如果还是默认值，重新加载配置
        get_paths_config()
    return _temp_dir

def get_data_dir():
    """获取数据目录"""
    global _data_dir
    if _data_dir == './data':
        # 如果还是默认值，重新加载配置
        get_paths_config()
    return _data_dir

RESOLUTION_PRESETS = {
    '720p': (720, 1280),
    '1080p': (1080, 1920),
    '2k': (1440, 2560),
    '4k': (2160, 3840),
}

# Minimum recommended bitrates per resolution (kbps)
# Used to auto-scale when user-configured bitrate is too low for the target resolution
_RESOLUTION_MIN_BITRATES = {
    '720p':  {'intermediate': 8000,  'output': 8000},
    '1080p': {'intermediate': 15000, 'output': 20000},
    '2k':    {'intermediate': 25000, 'output': 35000},
    '4k':    {'intermediate': 35000, 'output': 45000},
}

def _parse_bitrate_kbps(bitrate_str: str) -> int:
    """Parse bitrate string like '8000k' or '20M' to integer kbps."""
    s = bitrate_str.strip().lower()
    if s.endswith('m'):
        return int(float(s[:-1]) * 1000)
    if s.endswith('k'):
        return int(float(s[:-1]))
    return int(s)

def _format_bitrate(kbps: int) -> str:
    """Format integer kbps back to string like '45000k'."""
    return f'{kbps}k'

def _apply_adaptive_bitrate(config_dict: dict) -> dict:
    """If target resolution has higher minimum bitrate than configured, upgrade it."""
    mode = config_dict.get('resolution_mode', 'auto').lower().strip()
    if mode not in _RESOLUTION_MIN_BITRATES:
        return config_dict

    mins = _RESOLUTION_MIN_BITRATES[mode]
    cur_intermediate = _parse_bitrate_kbps(config_dict['intermediate_bitrate'])
    cur_output = _parse_bitrate_kbps(config_dict['output_bitrate'])

    if cur_intermediate < mins['intermediate']:
        logger.info(f"自适应码率: intermediate {config_dict['intermediate_bitrate']} -> {_format_bitrate(mins['intermediate'])} (分辨率 {mode})")
        config_dict['intermediate_bitrate'] = _format_bitrate(mins['intermediate'])
    if cur_output < mins['output']:
        logger.info(f"自适应码率: output {config_dict['output_bitrate']} -> {_format_bitrate(mins['output'])} (分辨率 {mode})")
        config_dict['output_bitrate'] = _format_bitrate(mins['output'])

    return config_dict

def get_video_quality_config():
    """获取视频编码质量配置"""
    config = load_config()

    defaults = {
        'fps_mode': 'auto',
        'fixed_fps': 25,
        'resolution_mode': 'auto',
        'custom_width': 1080,
        'custom_height': 1920,
        'target_resolution': None,
        'intermediate_bitrate': '8000k',
        'intermediate_preset': 'medium',
        'output_bitrate': '8000k',
        'output_preset': 'medium',
        'material_scale_quality': 'high',
        'material_max_upscale_ratio': 1.5,
    }

    try:
        if config.has_section('VIDEO_QUALITY'):
            result = {
                'fps_mode': config.get('VIDEO_QUALITY', 'fps_mode', fallback=defaults['fps_mode']),
                'fixed_fps': config.getint('VIDEO_QUALITY', 'fixed_fps', fallback=defaults['fixed_fps']),
                'resolution_mode': config.get('VIDEO_QUALITY', 'resolution_mode', fallback=defaults['resolution_mode']),
                'custom_width': config.getint('VIDEO_QUALITY', 'custom_width', fallback=defaults['custom_width']),
                'custom_height': config.getint('VIDEO_QUALITY', 'custom_height', fallback=defaults['custom_height']),
                'intermediate_bitrate': config.get('VIDEO_QUALITY', 'intermediate_bitrate', fallback=defaults['intermediate_bitrate']),
                'intermediate_preset': config.get('VIDEO_QUALITY', 'intermediate_preset', fallback=defaults['intermediate_preset']),
                'output_bitrate': config.get('VIDEO_QUALITY', 'output_bitrate', fallback=defaults['output_bitrate']),
                'output_preset': config.get('VIDEO_QUALITY', 'output_preset', fallback=defaults['output_preset']),
                'material_scale_quality': config.get('VIDEO_QUALITY', 'material_scale_quality', fallback=defaults['material_scale_quality']),
                'material_max_upscale_ratio': config.getfloat('VIDEO_QUALITY', 'material_max_upscale_ratio', fallback=defaults['material_max_upscale_ratio']),
            }
            mode = result['resolution_mode'].lower().strip()
            if mode == 'auto':
                result['target_resolution'] = None
            elif mode in RESOLUTION_PRESETS:
                result['target_resolution'] = RESOLUTION_PRESETS[mode]
            elif mode == 'custom':
                result['target_resolution'] = (result['custom_width'], result['custom_height'])
            else:
                logger.warning(f"未知 resolution_mode: {mode}，回退到 auto")
                result['target_resolution'] = None
            result = _apply_adaptive_bitrate(result)
            return result
    except Exception as e:
        logger.error(f"读取视频质量配置失败: {e}，使用默认配置")

    return defaults


def get_caption_style_config():
    """获取字幕样式配置"""
    config = load_config()

    defaults = {
        'template': 'default',
        'highlight_keywords': [],
        'highlight_color': (255, 230, 0),
        'max_chars_per_line': 16,
        'margin_bottom_ratio': 0.08,
    }

    try:
        if config.has_section('CAPTION_STYLE'):
            template = config.get('CAPTION_STYLE', 'template', fallback='default')
            # 解析关键词列表
            kw_raw = config.get('CAPTION_STYLE', 'highlight_keywords', fallback='')
            keywords = [k.strip() for k in kw_raw.split(',') if k.strip()] if kw_raw.strip() else []
            # 解析高亮颜色
            color_raw = config.get('CAPTION_STYLE', 'highlight_color', fallback='255,230,0')
            try:
                parts = [int(x.strip()) for x in color_raw.split(',')]
                highlight_color = tuple(parts[:3]) if len(parts) >= 3 else defaults['highlight_color']
            except ValueError:
                highlight_color = defaults['highlight_color']

            return {
                'template': template,
                'highlight_keywords': keywords,
                'highlight_color': highlight_color,
                'max_chars_per_line': config.getint('CAPTION_STYLE', 'max_chars_per_line', fallback=16),
                'margin_bottom_ratio': config.getfloat('CAPTION_STYLE', 'margin_bottom_ratio', fallback=0.08),
            }
    except Exception as e:
        logger.error(f"读取字幕样式配置失败: {e}，使用默认配置")

    return defaults


# 初始化配置
def init_config():
    """初始化配置"""
    get_server_config()
    get_paths_config()
    logger.info("配置管理器初始化完成")