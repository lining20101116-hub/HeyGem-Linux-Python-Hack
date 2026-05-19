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
import signal
import subprocess
import atexit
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
from api.python_batch_api import router as python_batch_router
from api.material_sync_api import router as material_sync_router
from api.cleanup_api import router as cleanup_router
from api.bgm_api import router as bgm_router
from api.cover_api import router as cover_router
from api.audio_trim_api import router as audio_trim_router
from api.capcut_api import router as capcut_router
from api.vocal_separation_api import router as vocal_separation_router

# 导入其他模块
from material_management import register_material_routes
from mix_management import register_mix_apis
from grouped_mix_management import register_grouped_mix_download_api
from kaipai_sync_service import start_kaipai_sync_service
from orphan_task_patrol import start_orphan_patrol_service
from material_sync_service import start_material_sync_service, get_material_sync_service
from scheduled_cleanup import init_scheduled_cleanup, get_scheduler_manager
from vocal_separation_processor import start_vocal_separation_processor

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

# 全局变量
video_synthesizer = None
start_time = None
_current_pid = os.getpid()


# ==================== GPU 清理工具函数 ====================

def cleanup_gpu_memory():
    """清理 GPU 显存 - 在关闭时调用"""
    global video_synthesizer
    try:
        logger.info("开始清理 GPU 显存...")

        # 1. 停止视频合成器
        if video_synthesizer is not None:
            try:
                video_synthesizer.shutdown()
                logger.info("视频合成器已关闭")
            except Exception as e:
                logger.warning(f"关闭视频合成器时出错: {e}")
            video_synthesizer = None

        # 2. 清理 PyTorch CUDA 缓存
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.synchronize()
                logger.info("PyTorch CUDA 缓存已清理")
        except Exception as e:
            logger.warning(f"清理 PyTorch CUDA 缓存时出错: {e}")

        # 3. 强制垃圾回收
        import gc
        gc.collect()
        logger.info("GPU 显存清理完成")

    except Exception as e:
        logger.error(f"GPU 显存清理失败: {e}")


def cleanup_residual_gpu_processes():
    """
    启动时清理残留的 GPU Python 进程
    只清理不是当前进程的旧进程
    """
    try:
        current_pid = os.getpid()
        logger.info(f"检查残留 GPU 进程 (当前 PID: {current_pid})...")

        # 使用 nvidia-smi 获取占用 GPU 的进程
        result = subprocess.run(
            ['nvidia-smi', '--query-compute-apps=pid', '--format=csv,noheader'],
            capture_output=True, text=True, timeout=10
        )

        if result.returncode != 0:
            logger.warning("无法获取 GPU 进程列表")
            return

        gpu_pids = []
        for line in result.stdout.strip().split('\n'):
            if line.strip():
                try:
                    pid = int(line.strip())
                    if pid != current_pid:
                        gpu_pids.append(pid)
                except ValueError:
                    continue

        if not gpu_pids:
            logger.info("没有发现残留的 GPU 进程")
            return

        logger.warning(f"发现 {len(gpu_pids)} 个残留 GPU 进程: {gpu_pids}")

        # 检查这些进程是否是旧的 HeyGem 服务进程
        killed_count = 0
        for pid in gpu_pids:
            try:
                # 检查进程命令行
                cmdline_file = f"/proc/{pid}/cmdline"
                if os.path.exists(cmdline_file):
                    with open(cmdline_file, 'r') as f:
                        cmdline = f.read()

                    # 只清理 main.py 或 python 相关进程
                    if 'main.py' in cmdline or 'python' in cmdline.lower():
                        os.kill(pid, signal.SIGKILL)
                        killed_count += 1
                        logger.info(f"已终止残留进程 PID {pid}")
            except (ProcessLookupError, PermissionError, FileNotFoundError):
                # 进程可能已经结束或无权限
                pass
            except Exception as e:
                logger.warning(f"处理进程 {pid} 时出错: {e}")

        if killed_count > 0:
            logger.info(f"已清理 {killed_count} 个残留 GPU 进程，等待显存释放...")
            time.sleep(3)  # 等待显存释放

    except FileNotFoundError:
        logger.info("nvidia-smi 不可用，跳过残留进程清理")
    except Exception as e:
        logger.warning(f"清理残留 GPU 进程时出错: {e}")


def _signal_handler(signum, frame):
    """信号处理器 - 优雅关闭"""
    sig_name = signal.Signals(signum).name
    logger.info(f"收到信号 {sig_name}，开始优雅关闭...")
    cleanup_gpu_memory()
    sys.exit(0)


def _register_signal_handlers():
    """注册信号处理器"""
    try:
        signal.signal(signal.SIGTERM, _signal_handler)
        signal.signal(signal.SIGINT, _signal_handler)
        logger.info("信号处理器已注册 (SIGTERM, SIGINT)")
    except Exception as e:
        logger.warning(f"注册信号处理器失败: {e}")


# 注册 atexit 处理器
atexit.register(cleanup_gpu_memory)


def _trigger_mix_for_recovered_tasks(recovered_task_uuids: list):
    """
    为恢复的任务触发关联的分组混剪

    Args:
        recovered_task_uuids: 恢复的任务UUID列表
    """
    try:
        from database import get_db_session, get_pending_mix_videos_by_task
        from grouped_mix_management import grouped_mix_executor, process_grouped_mix_video

        db = get_db_session()
        try:
            for task_uuid in recovered_task_uuids:
                try:
                    pending_mixes = get_pending_mix_videos_by_task(db, task_uuid)
                    if pending_mixes:
                        logger.info(f"恢复的任务 {task_uuid} 发现 {len(pending_mixes)} 个待处理的分组混剪")
                        for mix_video in pending_mixes:
                            logger.info(f"自动触发分组混剪: {mix_video.grouped_mix_uuid} ({mix_video.name})")
                            grouped_mix_executor.submit(process_grouped_mix_video, mix_video.grouped_mix_uuid)
                except Exception as e:
                    logger.error(f"触发任务 {task_uuid} 的混剪失败: {e}")
        finally:
            db.close()
    except Exception as e:
        logger.error(f"触发恢复任务的混剪失败: {e}")


def _auto_resume_pending_tasks():
    """
    自动续启pending状态的分组任务和分组混剪

    在服务启动后自动恢复之前中断的任务
    """
    import threading
    import time

    def resume_worker():
        # 等待服务完全启动
        time.sleep(10)

        try:
            from database import get_db_session, GroupedTask, GroupedMixVideo
            from grouped_task_processor import get_grouped_task_processor
            from grouped_mix_management import grouped_mix_executor, process_grouped_mix_video

            db = get_db_session()
            try:
                # 获取所有pending状态的分组任务
                pending_tasks = db.query(GroupedTask).filter(
                    GroupedTask.status == 'pending'
                ).all()

                if pending_tasks:
                    logger.info(f"=" * 60)
                    logger.info(f"发现 {len(pending_tasks)} 个待续启的分组任务")
                    logger.info(f"=" * 60)

                    processor = get_grouped_task_processor()
                    for task in pending_tasks:
                        logger.info(f"自动续启分组任务: {task.grouped_task_uuid} ({task.content[:30] if task.content else ''}...)")
                        processor.start_background_processing(task.grouped_task_uuid)

                # 获取所有pending状态的分组混剪
                pending_mixes = db.query(GroupedMixVideo).filter(
                    GroupedMixVideo.status == 'pending'
                ).all()

                if pending_mixes:
                    logger.info(f"=" * 60)
                    logger.info(f"发现 {len(pending_mixes)} 个待续启的分组混剪")
                    logger.info(f"=" * 60)

                    for mix in pending_mixes:
                        logger.info(f"自动续启分组混剪: {mix.grouped_mix_uuid} ({mix.name})")
                        grouped_mix_executor.submit(process_grouped_mix_video, mix.grouped_mix_uuid)

            finally:
                db.close()

        except Exception as e:
            logger.error(f"自动续启任务失败: {e}")
            import traceback
            traceback.print_exc()

    # 在后台线程中执行
    thread = threading.Thread(target=resume_worker, daemon=True)
    thread.start()
    logger.info("自动续启服务已启动，将在10秒后检查待续启任务")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # Startup
    try:
        # 注册信号处理器
        _register_signal_handlers()

        # 清理残留 GPU 进程（可选，仅在需要时启用）
        # cleanup_residual_gpu_processes()

        # Initialize configuration
        init_config()

        # Initialize database
        init_database()

        # Reset processing tasks (with intelligent recovery)
        recovered_tasks = reset_processing_tasks()

        # Trigger mix videos for recovered tasks
        if recovered_tasks:
            logger.info(f"恢复了 {len(recovered_tasks)} 个分组任务，将触发关联的混剪")
            _trigger_mix_for_recovered_tasks(recovered_tasks)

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

        # 启动孤儿任务巡检服务
        try:
            logger.info("正在启动孤儿任务巡检服务...")
            start_orphan_patrol_service()
            logger.info("孤儿任务巡检服务启动成功")
        except Exception as e:
            logger.error(f"启动孤儿任务巡检服务失败: {e}")
            # 不阻止应用启动

        # 启动素材同步服务
        try:
            logger.info("正在启动素材同步服务...")
            start_material_sync_service()
            logger.info("素材同步服务启动成功")
        except Exception as e:
            logger.error(f"启动素材同步服务失败: {e}")
            # 不阻止应用启动

        # 启动自动续启服务
        try:
            logger.info("正在启动自动续启服务...")
            _auto_resume_pending_tasks()
            logger.info("自动续启服务启动成功")
        except Exception as e:
            logger.error(f"启动自动续启服务失败: {e}")
            # 不阻止应用启动

        # 启动定时清理服务
        try:
            logger.info("正在启动定时清理服务...")
            init_scheduled_cleanup(
                enabled=True,
                interval_hours=1.0,  # 每小时检查一次
                expire_hours=24,     # 清理24小时以上的任务
                run_on_startup=False  # 启动时不立即执行，等待服务稳定
            )
            logger.info("定时清理服务启动成功（每小时清理超过24小时的已完成/失败任务）")
        except Exception as e:
            logger.error(f"启动定时清理服务失败: {e}")
            # 不阻止应用启动

        # 启动人声分离处理器
        try:
            logger.info("正在启动人声分离处理器...")
            start_vocal_separation_processor()
            logger.info("人声分离处理器启动成功")
        except Exception as e:
            logger.error(f"启动人声分离处理器失败: {e}")
            # 不阻止应用启动

        # 启动GPU显存管理器（方案1）
        try:
            logger.info("正在启动GPU显存管理器...")
            from gpu_memory_manager import init_gpu_memory_manager
            init_gpu_memory_manager()
            logger.info("GPU显存管理器启动成功")
        except Exception as e:
            logger.error(f"启动GPU显存管理器失败: {e}")
            # 不阻止应用启动

        # 启动GPU模型进程级管理器（方案3）
        try:
            logger.info("正在启动GPU模型进程级管理器...")
            from gpu_model_manager import init_model_manager
            manager = init_model_manager()
            logger.info("GPU模型管理器启动成功")

            # 启动预测性加载器
            try:
                logger.info("正在启动预测性加载器...")
                from gpu_predictive_loader import init_predictive_loader
                init_predictive_loader(manager['lifecycle_mgr'], manager['registry'])
                logger.info("预测性加载器启动成功")
            except Exception as e:
                logger.error(f"启动预测性加载器失败: {e}")

        except Exception as e:
            logger.error(f"启动GPU模型管理器失败: {e}")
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

    # 停止预测性加载器
    try:
        from gpu_predictive_loader import shutdown_predictive_loader
        shutdown_predictive_loader()
        logger.info("预测性加载器已停止")
    except Exception as e:
        logger.warning(f"停止预测性加载器时出错: {e}")

    # 停止GPU模型管理器（方案3）
    try:
        from gpu_model_manager import shutdown_model_manager
        shutdown_model_manager()
        logger.info("GPU模型管理器已停止")
    except Exception as e:
        logger.warning(f"停止GPU模型管理器时出错: {e}")

    # 停止GPU显存管理器（方案1）
    try:
        from gpu_memory_manager import cleanup_gpu_on_shutdown
        cleanup_gpu_on_shutdown()
        logger.info("GPU显存管理器已停止")
    except Exception as e:
        logger.warning(f"停止GPU显存管理器时出错: {e}")

    # 停止定时清理服务
    try:
        scheduler = get_scheduler_manager()
        scheduler.stop()
        logger.info("定时清理服务已停止")
    except Exception as e:
        logger.warning(f"停止定时清理服务时出错: {e}")

    cleanup_gpu_memory()
    logger.info("Application shutdown complete")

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

# Add GPU memory manager request tracking middleware
@app.middleware("http")
async def track_api_requests(request, call_next):
    """跟踪API请求用于GPU空闲检测和模型使用追踪"""
    # 方案1：GPU显存管理器 - 记录API请求
    try:
        from gpu_memory_manager import get_gpu_memory_manager
        manager = get_gpu_memory_manager()
        manager.record_api_request()
    except:
        pass  # 如果GPU管理器未启用，忽略错误

    # 方案3：模型使用追踪 - 根据API路径追踪模型使用
    model_used = None
    try:
        from gpu_model_manager import get_model_manager
        manager = get_model_manager()
        tracker = manager['tracker']

        path = request.url.path

        # 根据API路径判断使用的模型
        if '/api/tts' in path or '/tts' in path:
            model_used = 'index-tts-vllm'
            tracker.record_call(model_used)
        elif '/api/srt' in path or '/subtitle' in path:
            model_used = 'zm-srt-server'
            tracker.record_call(model_used)
        elif '/api/digital' in path or '/synthesis' in path or '/grouped_task' in path:
            model_used = 'digital-human-worker'
            tracker.record_call(model_used)
        elif '/vocal' in path or '/separation' in path:
            model_used = 'vocal-separation'
            tracker.record_call(model_used)

        # 通知预测性加载器（统计命中率）
        if model_used:
            try:
                from gpu_predictive_loader import get_predictive_loader
                loader = get_predictive_loader()
                if loader:
                    loader.on_model_used(model_used)
            except:
                pass
    except:
        pass  # 忽略错误

    response = await call_next(request)
    return response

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
app.include_router(python_batch_router)
app.include_router(material_sync_router)
app.include_router(cleanup_router)
app.include_router(bgm_router)
app.include_router(cover_router)
app.include_router(audio_trim_router)
app.include_router(capcut_router)
app.include_router(vocal_separation_router)

# 注册素材管理路由
register_material_routes(app)

# 注册混剪管理API
register_mix_apis(app)

# 注册分组混剪下载API
register_grouped_mix_download_api(app)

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