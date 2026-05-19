"""
主应用文件
整合所有API模块和功能
"""

import os
# 在导入onnxruntime之前设置
os.environ['OMP_NUM_THREADS'] = '4'
os.environ['MKL_NUM_THREADS'] = '4'
os.environ['ONNX_NUM_THREADS'] = '4'
os.environ['OMP_PROC_BIND'] = 'false'
import sys
import time
import redis
import traceback
from contextlib import asynccontextmanager

# 设置CUDA内存分配配置 - 必须在导入PyTorch之前设置
os.environ['PYTORCH_CUDA_ALLOC_CONF'] = 'expandable_segments:True,garbage_collection_threshold:0.8,max_split_size_mb:100'

# 确保数据目录存在
os.makedirs("data", exist_ok=True)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware

from database import init_database, reset_processing_tasks
from video_synthesis import get_video_synthesizer
from config_manager import init_config, get_video_synthesis_config

# 导入所有API模块
from api.auth_api import router as auth_router
from api.user_api import router as user_router
from api.model_api import router as model_router
from api.task_api import router as task_router
from api.video_model_api import router as video_model_router
from api.training_api import router as training_router
from api.system_api import router as system_router
from api.group_api import router as group_router
from api.wanggan_api import router as wanggan_router
from api.batch_api import router as batch_router
from api.download_api import router as download_router
from api.web_routes import router as web_router
from api.kaipai_api import router as kaipai_router

# 导入其他模块
from material_management import register_material_routes
from mix_management import register_mix_apis
from kaipai_sync_service import start_kaipai_sync_service

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

# 全局变量
video_synthesizer = None
start_time = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # Startup
    try:
        # Initialize configuration
        init_config()

        # Initialize database
        init_database()

        # Reset processing tasks
        reset_processing_tasks()

        # Create necessary directories
        os.makedirs("audio", exist_ok=True)
        os.makedirs("models", exist_ok=True)
        os.makedirs("result", exist_ok=True)
        os.makedirs("temp", exist_ok=True)
        os.makedirs("static", exist_ok=True)
        os.makedirs("templates", exist_ok=True)
        os.makedirs("data", exist_ok=True)

        logger.info("Management system started successfully")
        
        # 启动开拍模板同步服务
        try:
            logger.info("正在启动开拍模板同步服务...")
            start_kaipai_sync_service()
            logger.info("开拍模板同步服务启动成功")
        except Exception as e:
            logger.error(f"启动开拍模板同步服务失败: {e}")
            # 不阻止应用启动
    except Exception as e:
        logger.error(f"Error during startup: {str(e)}")
        raise

    global video_synthesizer
    global start_time

    # 初始化视频合成器（使用新的多线程逻辑）
    try:
        logger.info("正在初始化多线程视频合成器...")

        # 获取配置
        synthesis_config = get_video_synthesis_config()
        num_workers = synthesis_config['num_workers']

        logger.info(f"配置的工作线程数量: {num_workers}")

        # 检查Redis连接
        redis_client = redis.Redis(
            host='localhost', port=6379, db=0, decode_responses=True)
        redis_client.ping()  # 测试连接

        lock_key = "video_synthesizer_start_lock"
        lock_timeout = 30  # ���加超时时间到30秒
        max_retries = 3  # 最大重试次数
        retry_count = 0

        while retry_count < max_retries:
            # 尝试获取锁
            got_lock = redis_client.set(
                lock_key, "1", nx=True, ex=lock_timeout)
            if got_lock:
                try:
                    logger.info("获得锁，开始初始化多线程视频合成器...")

                    # 使用新的多线程视频合成器
                    video_synthesizer = get_video_synthesizer(num_workers=num_workers)
                    start_time = int(time.time())
                    logger.info(f"多线程视频合成器初始化成功，工作线程数: {len(video_synthesizer.workers)}，时间: {start_time}")
                    break
                except Exception as vs_error:
                    logger.error(f"视频合成器初始化失败: {str(vs_error)}")
                    logger.error(f"错误详情: {traceback.format_exc()}")
                    # 即使初始化失败，也要释放锁
                    redis_client.delete(lock_key)
                    raise vs_error
                finally:
                    # 启动完毕后主动释放锁
                    redis_client.delete(lock_key)
            else:
                # 没拿到锁，等待一会再试
                retry_count += 1
                wait_time = 2 + retry_count  # 递增等待时间
                logger.info(
                    f"等待GPU资源，{wait_time}秒后重试 (第{retry_count}/{max_retries}次)")
                time.sleep(wait_time)

        if retry_count >= max_retries:
            logger.warning("达到最大重试次数，跳过视频合成器初始化")
            video_synthesizer = None
            start_time = int(time.time())

    except Exception as e:
        logger.error(f"视频合成器初始化过程中出现错误: {str(e)}")
        logger.error(f"错误详情: {traceback.format_exc()}")
        # 不要因为视频合成器初始化失败而阻止整个应用启动
        video_synthesizer = None
        start_time = int(time.time())

    yield

    # Shutdown
    logger.info("Application shutting down...")

# Create FastAPI app with lifespan
app = FastAPI(title="HeyGem Management System",
              version="1.0.0", lifespan=lifespan)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 添加页面重定向异常处理器
from auth import PageRedirectException
from fastapi.responses import RedirectResponse

@app.exception_handler(PageRedirectException)
async def page_redirect_exception_handler(request, exc: PageRedirectException):
    """处理页面重定向异常"""
    return RedirectResponse(url=exc.url, status_code=302)

# Mount static files and templates first
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# 注册所有API路由
app.include_router(auth_router)
app.include_router(user_router)
app.include_router(model_router)
app.include_router(task_router)
app.include_router(video_model_router)
app.include_router(training_router)
app.include_router(system_router)
app.include_router(group_router)
app.include_router(wanggan_router)
app.include_router(batch_router)
app.include_router(download_router)
app.include_router(web_router)
app.include_router(kaipai_router)

# 注册素材管理路由
register_material_routes(app)

# 注册混剪管理API
register_mix_apis(app)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8880)
    """
        # 启动 Redis
    /etc/init.d/redis-server restart > /dev/null 2>&1 &
    echo "Redis 已启动"
    
    # 启动 MySQL
    # /etc/init.d/mysql restart > /dev/null 2>&1 &
    sudo mysqld_safe --user=mysql > /dev/null 2>&1 &
    echo "MySQL 已启动"
    """