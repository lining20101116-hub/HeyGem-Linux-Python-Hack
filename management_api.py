import os
import uuid
import time
import shutil
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, Depends, HTTPException, status, Request, Response, Form, File, UploadFile
from fastapi.responses import JSONResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

# Import our modules
from database import (
    get_db, init_database, reset_processing_tasks,
    User, Model, Task,
    get_user_by_username, create_user, update_user, get_models_by_user, get_all_models,
    create_model, get_tasks_by_user, get_all_tasks, create_task,
    update_model_status, update_task_status
)
from auth import (
    login_user, get_current_user, get_current_admin_user, get_optional_current_user,
    require_login, require_admin, check_model_permission, check_task_permission
)
try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

# Create FastAPI app
app = FastAPI(title="HeyGem Management System", version="1.0.0")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files and templates
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Pydantic models for API
class LoginRequest(BaseModel):
    username: str
    password: str

class UserCreateRequest(BaseModel):
    username: str
    nickname: str
    password: str
    user_type: str = "user"
    expire_days: int = 30

class UserUpdateRequest(BaseModel):
    nickname: Optional[str] = None
    password: Optional[str] = None
    expire_time: Optional[str] = None  # ISO format datetime string

class ModelCreateRequest(BaseModel):
    model_name: str

class TaskCreateRequest(BaseModel):
    task_name: str
    content: Optional[str] = None
    model_uuid: Optional[str] = None

class AudioTrainRequest(BaseModel):
    model_uuid: str

class VideoGenerateRequest(BaseModel):
    model_uuid: str
    task_uuid: str
    content: str

# Response models
class StandardResponse(BaseModel):
    code: int
    msg: str
    time: str
    model_id: Optional[str] = None
    task_id: Optional[str] = None

# Authentication endpoints
@app.post("/api/login")
async def login(request: LoginRequest, response: Response, db: Session = Depends(get_db)):
    """用户登录"""
    access_token, user = login_user(db, request.username, request.password)
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误"
        )
    
    # Set cookie
    response.set_cookie(
        key="access_token",
        value=access_token,
        max_age=24*60*60,  # 24 hours
        httponly=True,
        secure=False,  # Set to True in production with HTTPS
        samesite="lax"
    )
    
    return {
        "code": 200,
        "msg": "登录成功",
        "user_type": user.user_type,
        "nickname": user.nickname
    }

@app.post("/api/logout")
async def logout(response: Response):
    """用户登出"""
    response.delete_cookie(key="access_token")
    return {"code": 200, "msg": "登出成功"}

# User management endpoints
@app.get("/api/users")
async def get_users(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """获取用户列表（管理员）"""
    users = db.query(User).offset(skip).limit(limit).all()
    return {
        "code": 200,
        "data": [
            {
                "id": user.id,
                "username": user.username,
                "nickname": user.nickname,
                "user_type": user.user_type,
                "expire_time": user.expire_time.isoformat() if user.expire_time else None,
                "created_time": user.created_time.isoformat(),
                "is_expired": user.is_expired()
            }
            for user in users
        ]
    }

@app.post("/api/users")
async def create_user_api(
    request: UserCreateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """创建用户（管理员）"""
    # Check if username already exists
    existing_user = get_user_by_username(db, request.username)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="用户名已存在"
        )
    
    user = create_user(
        db, request.username, request.nickname, request.password,
        request.user_type, request.expire_days
    )
    
    return {
        "code": 200,
        "msg": "用户创建成功",
        "data": {
            "id": user.id,
            "username": user.username,
            "nickname": user.nickname,
            "user_type": user.user_type
        }
    }

@app.put("/api/users/{user_id}")
async def update_user_api(
    user_id: int,
    request: UserUpdateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """更新用户信息（管理员）"""
    from datetime import datetime

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在"
        )

    # Parse expire_time if provided
    expire_time = None
    if request.expire_time:
        try:
            expire_time = datetime.fromisoformat(request.expire_time.replace('Z', '+00:00'))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="过期时间格式错误"
            )

    updated_user = update_user(
        db, user_id, request.nickname, request.password, expire_time
    )

    if not updated_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在"
        )

    return {
        "code": 200,
        "msg": "用户更新成功",
        "data": {
            "id": updated_user.id,
            "username": updated_user.username,
            "nickname": updated_user.nickname,
            "user_type": updated_user.user_type,
            "expire_time": updated_user.expire_time.isoformat() if updated_user.expire_time else None
        }
    }

@app.delete("/api/users/{user_id}")
async def delete_user(
    user_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """删除用户（管理员）"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在"
        )

    if user.username == "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="不能删除管理员账号"
        )

    db.delete(user)
    db.commit()

    return {"code": 200, "msg": "用户删除成功"}

# Model management endpoints
@app.get("/api/models")
async def get_models(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """获取模型列表"""
    if current_user.is_admin():
        models = get_all_models(db, skip, limit)
    else:
        models = get_models_by_user(db, current_user.id, skip, limit)
    
    return {
        "code": 200,
        "data": [
            {
                "id": model.id,
                "model_name": model.model_name,
                "model_uuid": model.model_uuid,
                "train_status": model.train_status,
                "download_url": model.download_url,
                "error_reason": model.error_reason,
                "created_time": model.created_time.isoformat(),
                "updated_time": model.updated_time.isoformat(),
                "owner": model.owner.nickname if current_user.is_admin() else None
            }
            for model in models
        ]
    }

@app.get("/api/models/completed")
async def get_completed_models(
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """获取已完成的模型列表（用于任务创建）"""
    if current_user.is_admin():
        models = db.query(Model).filter(Model.train_status == 'completed').all()
    else:
        models = db.query(Model).filter(
            Model.user_id == current_user.id,
            Model.train_status == 'completed'
        ).all()

    return {
        "code": 200,
        "data": [
            {
                "model_uuid": model.model_uuid,
                "model_name": model.model_name,
                "owner": model.owner.nickname if current_user.is_admin() else None
            }
            for model in models
        ]
    }

@app.post("/api/models")
async def create_model_api(
    request: ModelCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """创建模型"""
    model = create_model(db, current_user.id, request.model_name)

    return {
        "code": 200,
        "msg": "模型创建成功",
        "data": {
            "id": model.id,
            "model_name": model.model_name,
            "model_uuid": model.model_uuid,
            "train_status": model.train_status
        }
    }

@app.put("/api/models/{model_id}")
async def update_model(
    model_id: int,
    request: ModelCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """更新模型"""
    model = db.query(Model).filter(Model.id == model_id).first()
    if not model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="模型不存在"
        )
    
    if not check_model_permission(current_user, model.user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限操作此模型"
        )
    
    model.model_name = request.model_name
    model.updated_time = datetime.now()
    db.commit()
    
    return {"code": 200, "msg": "模型更新成功"}

@app.delete("/api/models/{model_id}")
async def delete_model(
    model_id: int,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """删除模型"""
    model = db.query(Model).filter(Model.id == model_id).first()
    if not model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="模型不存在"
        )
    
    if not check_model_permission(current_user, model.user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限操作此模型"
        )
    
    # Delete model files
    model_dir = os.path.join("audio", model.model_uuid)
    if os.path.exists(model_dir):
        shutil.rmtree(model_dir)
    
    db.delete(model)
    db.commit()
    
    return {"code": 200, "msg": "模型删除成功"}

# Task management endpoints
@app.get("/api/tasks")
async def get_tasks(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """获取任务列表"""
    if current_user.is_admin():
        tasks = get_all_tasks(db, skip, limit)
    else:
        tasks = get_tasks_by_user(db, current_user.id, skip, limit)
    
    return {
        "code": 200,
        "data": [
            {
                "id": task.id,
                "task_name": task.task_name,
                "task_uuid": task.task_uuid,
                "content": task.content,
                "task_status": task.task_status,
                "download_url": task.download_url,
                "error_reason": task.error_reason,
                "created_time": task.created_time.isoformat(),
                "updated_time": task.updated_time.isoformat(),
                "owner": task.owner.nickname if current_user.is_admin() else None
            }
            for task in tasks
        ]
    }

@app.post("/api/tasks")
async def create_task_api(
    request: TaskCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """创建任务"""
    # Validate model if provided
    if request.model_uuid:
        model = db.query(Model).filter(Model.model_uuid == request.model_uuid).first()
        if not model:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="指定的模型不存在"
            )

        # Check if user has permission to use this model
        if not current_user.is_admin() and model.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无权限使用此模型"
            )

        # Check if model is completed
        if model.train_status != 'completed':
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="只能选择训练完成的模型"
            )

    task = create_task(db, current_user.id, request.task_name, request.content, request.model_uuid)

    return {
        "code": 200,
        "msg": "任务创建成功",
        "data": {
            "id": task.id,
            "task_name": task.task_name,
            "task_uuid": task.task_uuid,
            "task_status": task.task_status,
            "model_uuid": task.model_uuid
        }
    }

@app.put("/api/tasks/{task_id}")
async def update_task(
    task_id: int,
    request: TaskCreateRequest,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """更新任务"""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )

    if not check_task_permission(current_user, task.user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限操作此任务"
        )

    task.task_name = request.task_name
    if request.content is not None:
        task.content = request.content
    task.updated_time = datetime.now()
    db.commit()

    return {"code": 200, "msg": "任务更新成功"}

@app.delete("/api/tasks/{task_id}")
async def delete_task(
    task_id: int,
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """删除任务"""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )

    if not check_task_permission(current_user, task.user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限操作此任务"
        )

    # Delete task files
    task_dir = os.path.join("result", task.task_uuid)
    if os.path.exists(task_dir):
        shutil.rmtree(task_dir)

    db.delete(task)
    db.commit()

    return {"code": 200, "msg": "任务删除成功"}

# Training and generation endpoints
@app.post("/audio_train", response_model=StandardResponse)
async def audio_train(
    model_uuid: str = Form(...),
    audio_file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """音频训练接口"""
    current_time = int(time.time())

    # Find model by UUID
    model = db.query(Model).filter(Model.model_uuid == model_uuid).first()
    if not model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="模型不存在"
        )

    # Create audio directory
    audio_dir = os.path.join("audio", model_uuid)
    os.makedirs(audio_dir, exist_ok=True)

    # Save audio file
    file_extension = os.path.splitext(audio_file.filename)[1]
    audio_path = os.path.join(audio_dir, f"audio{file_extension}")

    try:
        with open(audio_path, "wb") as buffer:
            shutil.copyfileobj(audio_file.file, buffer)
    except Exception as e:
        logger.error(f"Error saving audio file: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="音频文件保存失败"
        )

    # Update model status to training
    update_model_status(db, model_uuid, "training")

    # TODO: 这里应该调用实际的训练逻辑
    # 现在先模拟训练过程
    try:
        # 模拟训练成功
        download_url = f"/models/{model_uuid}"
        update_model_status(db, model_uuid, "completed", download_url)
        logger.info(f"Model {model_uuid} training completed")
    except Exception as e:
        error_msg = f"训练失败: {str(e)}"
        update_model_status(db, model_uuid, "failed", error_reason=error_msg)
        logger.error(f"Model {model_uuid} training failed: {str(e)}")

    return StandardResponse(
        code=200,
        msg="ok",
        time=str(current_time),
        model_id=model_uuid
    )

@app.post("/video_gene", response_model=StandardResponse)
async def video_generate(
    model_uuid: str = Form(...),
    video_file: UploadFile = File(...),
    task_uuid: str = Form(...),
    content: str = Form(...),
    db: Session = Depends(get_db)
):
    """视频合成接口"""
    current_time = int(time.time())

    # Find model by UUID
    model = db.query(Model).filter(Model.model_uuid == model_uuid).first()
    if not model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="模型不存在"
        )

    # Find task by UUID
    task = db.query(Task).filter(Task.task_uuid == task_uuid).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )

    # Create result directory
    result_dir = os.path.join("result", task_uuid)
    os.makedirs(result_dir, exist_ok=True)

    # Save video file (temporary)
    file_extension = os.path.splitext(video_file.filename)[1]
    video_path = os.path.join(result_dir, f"input{file_extension}")

    try:
        with open(video_path, "wb") as buffer:
            shutil.copyfileobj(video_file.file, buffer)
    except Exception as e:
        logger.error(f"Error saving video file: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="视频文件保存失败"
        )

    # Update task status to processing
    update_task_status(db, task_uuid, "processing")

    # TODO: 这里应该调用实际的合成逻辑
    # 现在先模拟合成过程
    try:
        # 模拟合成成功
        download_url = f"/video/{task_uuid}"
        update_task_status(db, task_uuid, "completed", download_url)
        logger.info(f"Task {task_uuid} generation completed")
    except Exception as e:
        error_msg = f"合成失败: {str(e)}"
        update_task_status(db, task_uuid, "failed", error_reason=error_msg)
        logger.error(f"Task {task_uuid} generation failed: {str(e)}")

    return StandardResponse(
        code=200,
        msg="ok",
        time=str(current_time),
        task_id=task_uuid
    )

# Download endpoints
@app.get("/models/{model_uuid}")
async def download_model(model_uuid: str, db: Session = Depends(get_db)):
    """模型下载接口"""
    model = db.query(Model).filter(Model.model_uuid == model_uuid).first()
    if not model:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="模型不存在"
        )

    audio_dir = os.path.join("audio", model_uuid)
    if not os.path.exists(audio_dir):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="模型文件不存在"
        )

    # Find audio file
    audio_file = None
    for file in os.listdir(audio_dir):
        if file.startswith("audio."):
            audio_file = file
            break

    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="音频文件不存在"
        )

    file_path = os.path.join(audio_dir, audio_file)
    file_extension = os.path.splitext(audio_file)[1]
    filename = f"{model_uuid}{file_extension}"

    return FileResponse(
        path=file_path,
        filename=filename,
        media_type='application/octet-stream'
    )

@app.get("/video/{task_uuid}")
async def download_video(task_uuid: str, db: Session = Depends(get_db)):
    """视频下载接口"""
    task = db.query(Task).filter(Task.task_uuid == task_uuid).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )

    result_dir = os.path.join("result", task_uuid)
    if not os.path.exists(result_dir):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="视频文件不存在"
        )

    # Find video file
    video_file = None
    for file in os.listdir(result_dir):
        if file.endswith(('.mp4', '.avi', '.mov')):
            video_file = file
            break

    if not video_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="视频文件不存在"
        )

    file_path = os.path.join(result_dir, video_file)
    file_extension = os.path.splitext(video_file)[1]
    filename = f"{task_uuid}{file_extension}"

    return FileResponse(
        path=file_path,
        filename=filename,
        media_type='application/octet-stream'
    )

# Web page routes
@app.get("/")
async def index(request: Request, current_user: Optional[User] = Depends(get_optional_current_user)):
    """首页"""
    if current_user:
        if current_user.is_admin():
            return RedirectResponse(url="/admin/dashboard")
        else:
            return RedirectResponse(url="/user/dashboard")
    return RedirectResponse(url="/login")

@app.get("/login")
async def login_page(request: Request):
    """登录页面"""
    return templates.TemplateResponse("login.html", {"request": request})

@app.get("/admin/login")
async def admin_login_page(request: Request):
    """管理员登录页面"""
    return templates.TemplateResponse("admin_login.html", {"request": request})

@app.get("/admin/dashboard")
async def admin_dashboard(request: Request, current_user: User = Depends(require_admin)):
    """管理员仪表板"""
    return templates.TemplateResponse("admin_dashboard.html", {
        "request": request,
        "user": current_user
    })

@app.get("/admin/users")
async def admin_users_page(request: Request, current_user: User = Depends(require_admin)):
    """用户管理页面"""
    return templates.TemplateResponse("admin_users.html", {
        "request": request,
        "user": current_user
    })

@app.get("/admin/models")
async def admin_models_page(request: Request, current_user: User = Depends(require_admin)):
    """模型管理页面（管理员）"""
    return templates.TemplateResponse("admin_models.html", {
        "request": request,
        "user": current_user
    })

@app.get("/admin/tasks")
async def admin_tasks_page(request: Request, current_user: User = Depends(require_admin)):
    """任务管理页面（管理员）"""
    return templates.TemplateResponse("admin_tasks.html", {
        "request": request,
        "user": current_user
    })

@app.get("/user/dashboard")
async def user_dashboard(request: Request, current_user: User = Depends(require_login)):
    """用户仪表板"""
    return templates.TemplateResponse("user_dashboard.html", {
        "request": request,
        "user": current_user
    })

@app.get("/user/models")
async def user_models_page(request: Request, current_user: User = Depends(require_login)):
    """模型管理页面（用户）"""
    return templates.TemplateResponse("user_models.html", {
        "request": request,
        "user": current_user
    })

@app.get("/user/tasks")
async def user_tasks_page(request: Request, current_user: User = Depends(require_login)):
    """任务管理页面（用户）"""
    return templates.TemplateResponse("user_tasks.html", {
        "request": request,
        "user": current_user
    })

# Startup event
@app.on_event("startup")
async def startup_event():
    """应用启动事件"""
    try:
        # Initialize database
        init_database()

        # Reset processing tasks
        reset_processing_tasks()

        # Create necessary directories
        os.makedirs("audio", exist_ok=True)
        os.makedirs("result", exist_ok=True)
        os.makedirs("static", exist_ok=True)
        os.makedirs("templates", exist_ok=True)

        logger.info("Management system started successfully")
    except Exception as e:
        logger.error(f"Error during startup: {str(e)}")
        raise

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8881)
