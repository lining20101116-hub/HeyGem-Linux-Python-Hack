import os
import sys
import uuid
import time
import shutil
import configparser
from datetime import datetime
from typing import List, Optional
from fastapi import FastAPI, Depends, HTTPException, status, Request, UploadFile, File, Form
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, func, desc
from sqlalchemy.orm import Session, relationship
from sqlalchemy.dialects.mysql import CHAR

# 导入项目模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from database import Base, Material, get_db, get_db_session
from auth import require_login, require_admin, check_user_permission, User, SECRET_KEY, ALGORITHM

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

# 定义素材数据库模型

# 请求和响应模型
class MaterialResponse(BaseModel):
    id: int
    file_name: str
    file_size: int
    file_type: str
    material_uuid: str
    created_time: str
    updated_time: str

class MaterialListResponse(BaseModel):
    code: int
    msg: str
    data: List[MaterialResponse]
    pagination: dict

class MaterialDeleteRequest(BaseModel):
    material_uuids: List[str]

# 加载配置文件
def load_config():
    """加载配置文件"""
    config = configparser.ConfigParser()
    config_path = os.path.join("config", "config.ini")

    if os.path.exists(config_path):
        config.read(config_path, encoding='utf-8')
    else:
        raise Exception(f"配置文件不存在: {config_path}")

    return config

# 获取上传服务器基础URL
def get_upload_base_prefix():
    config = load_config()
    if config.has_section('SERVER') and config.has_option('SERVER', 'upload_base'):
        return config.get('SERVER', 'upload_base')
    return "http://localhost:8882"  # 默认值

# 创建上传服务器应用
upload_app = FastAPI(title="Material Upload Service")

# 添加CORS中间件
upload_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 数据库操作函数
def get_materials_by_user(
    db: Session, 
    user_id: int, 
    skip: int = 0, 
    limit: int = 20, 
    search: str = None,
    order_by: str = "created_time",
    order_desc: bool = True
) -> List[Material]:
    """获取用户的素材列表"""
    query = db.query(Material).filter(Material.user_id == user_id)
    
    # 添加搜索条件
    if search:
        query = query.filter(Material.file_name.like(f"%{search}%"))
    
    # 添加排序
    if order_by == "created_time":
        if order_desc:
            query = query.order_by(desc(Material.created_time))
        else:
            query = query.order_by(Material.created_time)
    elif order_by == "file_name":
        if order_desc:
            query = query.order_by(desc(Material.file_name))
        else:
            query = query.order_by(Material.file_name)
    elif order_by == "file_size":
        if order_desc:
            query = query.order_by(desc(Material.file_size))
        else:
            query = query.order_by(Material.file_size)
    
    return query.offset(skip).limit(limit).all()

def get_all_materials(
    db: Session, 
    skip: int = 0, 
    limit: int = 20, 
    search: str = None,
    order_by: str = "created_time",
    order_desc: bool = True
) -> List[Material]:
    """获取所有素材列表（管理员用）"""
    # 使用join加载用户信息，以便在结果中包含用户名
    query = db.query(Material).join(Material.owner)
    
    # 添加搜索条件
    if search:
        query = query.filter(Material.file_name.like(f"%{search}%"))
    
    # 添加排序
    if order_by == "created_time":
        if order_desc:
            query = query.order_by(desc(Material.created_time))
        else:
            query = query.order_by(Material.created_time)
    elif order_by == "file_name":
        if order_desc:
            query = query.order_by(desc(Material.file_name))
        else:
            query = query.order_by(Material.file_name)
    elif order_by == "file_size":
        if order_desc:
            query = query.order_by(desc(Material.file_size))
        else:
            query = query.order_by(Material.file_size)
    
    return query.offset(skip).limit(limit).all()

def get_materials_count_by_user(db: Session, user_id: int, search: str = None) -> int:
    """获取用户素材总数"""
    query = db.query(func.count(Material.id)).filter(Material.user_id == user_id)
    if search:
        query = query.filter(Material.file_name.like(f"%{search}%"))
    return query.scalar()

def get_all_materials_count(db: Session, search: str = None) -> int:
    """获取所有素材总数"""
    query = db.query(func.count(Material.id))
    if search:
        query = query.filter(Material.file_name.like(f"%{search}%"))
    return query.scalar()

def create_material(
    db: Session, 
    user_id: int, 
    file_name: str, 
    file_path: str, 
    file_size: int, 
    file_type: str
) -> Material:
    """创建素材记录"""
    material = Material(
        user_id=user_id,
        file_name=file_name,
        file_path=file_path,
        file_size=file_size,
        file_type=file_type
    )
    db.add(material)
    db.commit()
    db.refresh(material)
    return material

def delete_material(db: Session, material_uuid: str) -> bool:
    """删除素材记录"""
    material = db.query(Material).filter(Material.material_uuid == material_uuid).first()
    if material:
        # 删除文件
        try:
            if os.path.exists(material.file_path):
                os.remove(material.file_path)
                logger.info(f"Deleted material file: {material.file_path}")
        except Exception as e:
            logger.error(f"Error deleting material file {material.file_path}: {str(e)}")
        
        # 删除数据库记录
        db.delete(material)
        db.commit()
        return True
    return False

# 上传接口
@upload_app.post("/api/materials/upload")
async def upload_material(
    file: UploadFile = File(...),
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db)
):
    """上传素材文件"""
    try:
        # 验证文件
        if not file.filename:
            raise HTTPException(status_code=400, detail="未选择文件")
        
        # 检查文件类型
        file_extension = os.path.splitext(file.filename)[1].lower()
        allowed_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.webm']
        if file_extension not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"不支持的文件格式，请上传 {', '.join(allowed_extensions)} 格式的文件"
            )
        
        # 读取文件内容
        content = await file.read()
        file_size = len(content)
        
        # 检查文件大小（限制为500MB）
        if file_size > 500 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="文件过大，请上传小于500MB的文件")
        
        # 创建用户素材目录
        user_material_dir = os.path.join("data", str(current_user.id))
        os.makedirs(user_material_dir, exist_ok=True)
        
        # 生成唯一文件名
        timestamp = int(time.time())
        safe_filename = f"{timestamp}_{uuid.uuid4().hex}{file_extension}"
        file_path = os.path.join(user_material_dir, safe_filename)
        
        # 保存文件
        with open(file_path, "wb") as f:
            f.write(content)
        
        # 创建素材记录
        material = create_material(
            db=db,
            user_id=current_user.id,
            file_name=file.filename,
            file_path=file_path,
            file_size=file_size,
            file_type=file.content_type or f"video/{file_extension[1:]}"
        )
        
        return {
            "code": 200,
            "msg": "文件上传成功",
            "data": {
                "material_uuid": material.material_uuid,
                "file_name": material.file_name,
                "file_size": material.file_size,
                "created_time": material.created_time.isoformat()
            }
        }
    
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"文件上传失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"文件上传失败: {str(e)}")

# 启动上传服务器
def start_upload_server():
    import uvicorn
    from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
    from starlette.middleware.sessions import SessionMiddleware
    
    # 添加session中间件，确保与management_api共享session
    upload_app.add_middleware(
        SessionMiddleware,
        secret_key=SECRET_KEY,
        session_cookie="access_token",
        max_age=24*60*60,  # 24小时
        same_site="lax"
    )
    
    # 启动服务器
    uvicorn.run(upload_app, host="0.0.0.0", port=8882)

# 以下是要添加到 management_api.py 的路由

def register_material_routes(app: FastAPI):
    """注册素材管理路由到主应用"""
    
    @app.get("/api/materials")
    async def get_materials(
        skip: int = 0,
        limit: int = 20,
        search: str = None,
        order_by: str = "created_time",
        order_desc: bool = True,
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """获取素材列表"""
        if current_user.is_admin():
            materials = get_all_materials(db, skip, limit, search, order_by, order_desc)
            total = get_all_materials_count(db, search)
        else:
            materials = get_materials_by_user(db, current_user.id, skip, limit, search, order_by, order_desc)
            total = get_materials_count_by_user(db, current_user.id, search)
        
        return {
            "code": 200,
            "msg": "ok",
            "data": [
                {
                    "id": material.id,
                    "file_name": material.file_name,
                    "file_size": material.file_size,
                    "file_type": material.file_type,
                    "file_path": material.file_path,
                    "material_uuid": material.material_uuid,
                    "created_time": material.created_time.isoformat(),
                    "updated_time": material.updated_time.isoformat(),
                    "owner": material.owner.nickname if hasattr(material, 'owner') and material.owner else None
                }
                for material in materials
            ],
            "pagination": {
                "total": total,
                "skip": skip,
                "limit": limit,
                "has_more": skip + limit < total
            }
        }
    
    class MaterialImportFolderRequest(BaseModel):
        folder_path: str

    def normalize_path_for_import(path: str) -> str:
        """标准化路径格式（支持Windows/WSL双向转换）"""
        import re as _re
        if not path:
            return path
        is_wsl = os.path.exists('/proc/version')
        if is_wsl:
            win_match = _re.match(r'^([A-Za-z]):[/\\](.*)$', path)
            if win_match:
                drive = win_match.group(1).lower()
                rest = win_match.group(2).replace('\\', '/')
                return f'/mnt/{drive}/{rest}'
            return path.replace('\\', '/')
        else:
            wsl_match = _re.match(r'^/mnt/([a-z])/(.*)$', path)
            if wsl_match:
                drive = wsl_match.group(1).upper()
                rest = wsl_match.group(2).replace('/', '\\')
                return f'{drive}:\\{rest}'
            return path

    @app.post("/api/materials/import_folder")
    async def import_materials_from_folder(
        request: MaterialImportFolderRequest,
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """从本地文件夹批量导入素材"""
        folder_path = normalize_path_for_import(request.folder_path.strip())

        if not os.path.isdir(folder_path):
            raise HTTPException(status_code=400, detail=f"文件夹不存在: {folder_path}")

        video_extensions = ('.mp4', '.avi', '.mov', '.mkv', '.webm')
        imported = []
        skipped = []

        for entry in sorted(os.listdir(folder_path)):
            file_path = os.path.join(folder_path, entry)
            if not os.path.isfile(file_path):
                continue
            if not entry.lower().endswith(video_extensions):
                continue

            try:
                file_size = os.path.getsize(file_path)
                ext = os.path.splitext(entry)[1].lower()
                file_type = f"video/{ext[1:]}"

                material = create_material(
                    db=db,
                    user_id=current_user.id,
                    file_name=entry,
                    file_path=file_path,
                    file_size=file_size,
                    file_type=file_type
                )
                imported.append({
                    "file_name": entry,
                    "material_uuid": material.material_uuid
                })
            except Exception as e:
                logger.error(f"导入素材失败 [{entry}]: {str(e)}")
                skipped.append({"file_name": entry, "reason": str(e)})

        return {
            "code": 200,
            "msg": f"导入完成：成功 {len(imported)} 个，跳过 {len(skipped)} 个",
            "data": {
                "imported": imported,
                "skipped": skipped
            }
        }

    @app.delete("/api/materials")
    async def delete_materials(
        request: MaterialDeleteRequest,
        current_user: User = Depends(require_login),
        db: Session = Depends(get_db)
    ):
        """批量删除素材"""
        if not request.material_uuids:
            return {
                "code": 400,
                "msg": "未选择要删除的素材"
            }
        
        success_count = 0
        failed_count = 0
        
        for material_uuid in request.material_uuids:
            # 获取素材信息
            material = db.query(Material).filter(Material.material_uuid == material_uuid).first()
            
            if not material:
                failed_count += 1
                continue
            
            # 检查权限
            if not current_user.is_admin() and material.user_id != current_user.id:
                failed_count += 1
                continue
            
            # 删除素材
            if delete_material(db, material_uuid):
                success_count += 1
            else:
                failed_count += 1
        
        return {
            "code": 200,
            "msg": f"删除完成，成功: {success_count}, 失败: {failed_count}",
            "data": {
                "success_count": success_count,
                "failed_count": failed_count
            }
        }

# 如果直接运行此文件，则启动上传服务器
if __name__ == "__main__":
    start_upload_server()
