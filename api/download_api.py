"""
下载相关API模块
包含模型和视频的下载重定向功能
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse, FileResponse
from sqlalchemy.orm import Session

from database import get_db_session, get_video_model_by_uuid

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(tags=["下载"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

@router.get("/models/{model_uuid}")
async def redirect_download_model(model_uuid: str):
    """重定向模型下载接口到新的下载服务"""
    # 这里假设下载服务运行在 8881 端口
    return RedirectResponse(url=f"http://127.0.0.1:8881/models/{model_uuid}")

@router.get("/video/{task_uuid}")
async def redirect_download_video(task_uuid: str):
    """重定向视频下载接口到新的下载服务"""
    # 这里假设下载服务运行在 8881 端口
    return RedirectResponse(url=f"http://127.0.0.1:8881/video/{task_uuid}")

@router.get("/video_models/{model_uuid}")
async def redirect_download_video_model(model_uuid: str):
    """重定向视频形象下载接口到新的下载服务"""
    # 这里假设下载服务运行在 8881 端口
    return RedirectResponse(url=f"http://127.0.0.1:8881/video_models/{model_uuid}")

@router.get("/video_models/{model_uuid}/download")
async def download_video_model(model_uuid: str, db: Session = Depends(get_db_with_pool)):
    """视频形象下载接口"""
    import os
    
    video_model = get_video_model_by_uuid(db, model_uuid)
    if not video_model:
        raise HTTPException(status_code=404, detail="视频形象不存在")

    if video_model.train_status != "completed":
        raise HTTPException(status_code=400, detail="视频形象训练未完成")

    # Find the source video file
    video_dir = os.path.join("videos", model_uuid)
    if not os.path.exists(video_dir):
        raise HTTPException(status_code=404, detail="视频文件不存在")

    # Look for source file with any extension
    source_files = [f for f in os.listdir(
        video_dir) if f.startswith("source.")]
    if not source_files:
        raise HTTPException(status_code=404, detail="源视频文件不存在")

    video_path = os.path.join(video_dir, source_files[0])

    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="视频文件不存在")

    return FileResponse(
        video_path,
        media_type="video/mp4",
        filename=f"{video_model.model_name}.mp4"
    )

@router.get("/video_models/{model_uuid}/preview")
async def get_video_model_preview(model_uuid: str, db: Session = Depends(get_db_with_pool)):
    """获取视频形象预览图片"""
    import os
    
    video_model = get_video_model_by_uuid(db, model_uuid)
    if not video_model:
        raise HTTPException(status_code=404, detail="视频形象不存在")

    if video_model.train_status != "completed":
        raise HTTPException(status_code=400, detail="视频形象训练未完成")

    # 查找预览图片文件
    video_dir = os.path.join("videos", model_uuid)
    preview_path = os.path.join(video_dir, "view.png")

    if not os.path.exists(preview_path):
        raise HTTPException(status_code=404, detail="预览图片不存在")

    return FileResponse(
        path=preview_path,
        filename=f"{video_model.model_name}_preview.png",
        media_type='image/png'
    )