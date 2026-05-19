"""
API模块包
包含所有的API路由模块
"""

from .auth_api import router as auth_router
from .user_api import router as user_router
from .model_api import router as model_router
from .task_api import router as task_router
from .video_model_api import router as video_model_router
from .training_api import router as training_router
from .system_api import router as system_router
from .group_api import router as group_router
from .wanggan_api import router as wanggan_router
from .batch_api import router as batch_router
from .download_api import router as download_router
from .web_routes import router as web_router
from .audio_trim_api import router as audio_trim_router

__all__ = [
    'auth_router',
    'user_router', 
    'model_router',
    'task_router',
    'video_model_router',
    'training_router',
    'system_router',
    'group_router',
    'wanggan_router',
    'batch_router',
    'download_router',
    'web_router',
    'audio_trim_router'
]