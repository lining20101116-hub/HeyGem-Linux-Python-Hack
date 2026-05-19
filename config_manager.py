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

# 初始化配置
def init_config():
    """初始化配置"""
    get_server_config()
    logger.info("配置管理器初始化完成")