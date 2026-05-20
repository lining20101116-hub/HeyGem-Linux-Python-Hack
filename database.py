import os
import uuid
import json
from datetime import datetime, timedelta
from typing import Optional, List
from sqlalchemy import UniqueConstraint, create_engine, Column, Integer, String, DateTime, Text, Enum, ForeignKey, text, func, desc, Float
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session, relationship
from sqlalchemy.dialects.mysql import CHAR
import configparser
from passlib.context import CryptContext
import bcrypt

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


def _is_running_in_wsl():
    try:
        with open('/proc/version', 'r', encoding='utf-8') as f:
            version_info = f.read().lower()
        return 'microsoft' in version_info or 'wsl' in version_info
    except Exception:
        return False

# Read database configuration
config = configparser.ConfigParser()
config.read('config/config.ini', encoding='utf-8')

# Database configuration
DB_HOST = config.get('DATABASE', 'host', fallback='localhost')
DB_PORT = int(os.getenv('HEYGEM_DB_PORT', config.get('DATABASE', 'port', fallback='3306')))
DB_USER = config.get('DATABASE', 'user', fallback='root')
DB_PASSWORD = config.get('DATABASE', 'password', fallback='')
DB_NAME = config.get('DATABASE', 'name', fallback='heygem_management')

# Windows deployments use a forwarded MySQL port 3301. In WSL, connect to the
# local MySQL service directly unless an explicit override is provided.
if 'HEYGEM_DB_PORT' not in os.environ and DB_PORT == 3301 and _is_running_in_wsl():
    logger.info("WSL detected with DATABASE.port=3301; using local MySQL port 3306 instead")
    DB_PORT = 3306

# Create database URL
DATABASE_URL = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"

# Create engine with connection pool configuration
engine = create_engine(
    DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    pool_size=10,          # 连接池大小
    max_overflow=20,       # 最大溢出连接数
    pool_timeout=30,       # 获取连接超时时间
    pool_recycle=3600      # 连接回收时间（1小时）
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create base class
Base = declarative_base()

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    nickname = Column(String(100), nullable=False)
    password_hash = Column(String(255), nullable=False)
    expire_time = Column(DateTime, nullable=True)  # admin账号为None表示永不失效
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now,
                          onupdate=datetime.now)
    user_type = Column(
        Enum('admin', 'user', name='user_type_enum'), nullable=False, default='user')

    updated_time = Column(DateTime, default=datetime.now,
                          onupdate=datetime.now)
    user_type = Column(
        Enum('admin', 'user', name='user_type_enum'), nullable=False, default='user')

    # Relationships
    models = relationship("Model", back_populates="owner",
                          cascade="all, delete-orphan")
    video_models = relationship("VideoModel", back_populates="owner",
                                cascade="all, delete-orphan")
    tasks = relationship("Task", back_populates="owner",
                         cascade="all, delete-orphan")

    def verify_password(self, password: str) -> bool:
        """验证密码 - 直接使用bcrypt，避免与passlib的兼容性问题"""
        try:
            # 直接使用bcrypt验证，兼容任何bcrypt版本
            return bcrypt.checkpw(
                password.encode('utf-8'),
                self.password_hash.encode('utf-8')
            )
        except Exception as e:
            logger.error(f"密码验证失败: {e}")
            return False

    def set_password(self, password: str):
        """设置密码 - 直接使用bcrypt，避免与passlib的兼容性问题"""
        try:
            # 直接使用bcrypt生成哈希
            salt = bcrypt.gensalt()
            hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
            self.password_hash = hashed.decode('utf-8')
        except Exception as e:
            logger.error(f"密码哈希失败: {e}")
            raise

    def is_expired(self) -> bool:
        """检查用户是否已过期"""
        if self.expire_time is None:  # admin账号永不过期
            return False
        return datetime.now() > self.expire_time

    def is_admin(self) -> bool:
        """检查是否为管理员"""
        return self.user_type == 'admin'


class Model(Base):
    __tablename__ = "models"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    model_name = Column(String(200), nullable=False)
    audio_file_path = Column(String(500), nullable=True)  # 音频文件路径
    download_url = Column(String(500), nullable=True)
    model_uuid = Column(CHAR(36), unique=True, index=True,
                        nullable=False, default=lambda: str(uuid.uuid4()))
    model_uuid = Column(CHAR(36), unique=True, index=True,
                        nullable=False, default=lambda: str(uuid.uuid4()))
    train_status = Column(Enum('new', 'training', 'completed', 'failed', name='train_status_enum'),
                          nullable=False, default='new')
    error_reason = Column(Text, nullable=True)
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now,
                          onupdate=datetime.now)
    updated_time = Column(DateTime, default=datetime.now,
                          onupdate=datetime.now)

    # Relationships
    owner = relationship("User", back_populates="models")

class Material(Base):
    __tablename__ = "materials"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    file_name = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, nullable=False)  # 文件大小（字节）
    file_type = Column(String(50), nullable=False)  # 文件类型（如 video/mp4）
    material_uuid = Column(CHAR(36), unique=True, index=True, nullable=False, default=lambda: str(uuid.uuid4()))
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # 关系
    owner = relationship("User", backref="materials")
class VideoModel(Base):
    __tablename__ = "video_models"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    model_name = Column(String(200), nullable=False)
    video_file_path = Column(String(500), nullable=True)  # 视频文件路径
    download_url = Column(String(500), nullable=True)
    model_uuid = Column(CHAR(36), unique=True, index=True,
                        nullable=False, default=lambda: str(uuid.uuid4()))
    train_status = Column(Enum('new', 'training', 'completed', 'failed', name='video_train_status_enum'),
                          nullable=False, default='new')
    error_reason = Column(Text, nullable=True)
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now,
                          onupdate=datetime.now)

    # Relationships
    owner = relationship("User", back_populates="video_models")


class MixVideo(Base):
    __tablename__ = "mix_videos"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(200), nullable=False)  # 混剪名称
    material_uuid = Column(CHAR(36), ForeignKey("materials.material_uuid"), nullable=False)  # 关联的素材UUID
    task_uuid = Column(CHAR(36), ForeignKey("tasks.task_uuid"), nullable=False)  # 关联的任务UUID
    mix_uuid = Column(CHAR(36), unique=True, index=True, nullable=False, default=lambda: str(uuid.uuid4()))  # 混剪UUID
    status = Column(Enum('new', 'processing', 'completed', 'failed', name='mix_status_enum'),
                   nullable=False, default='new')  # 状态：新建、合成中、完成、失败
    output_file_path = Column(String(500), nullable=True)  # 成品文件路径
    error_reason = Column(Text, nullable=True)  # 失败原因
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # 关系
    owner = relationship("User", backref="mix_videos")
    material = relationship("Material", backref="mix_videos")
    task = relationship("Task", backref="mix_videos")


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, index=True)
    setting_key = Column(String(100), unique=True, nullable=False, index=True)
    setting_value = Column(Text, nullable=True)
    setting_type = Column(String(50), nullable=False, default='text')  # text, image, json
    description = Column(String(500), nullable=True)
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class CoverTemplate(Base):
    """封面模板表"""
    __tablename__ = "cover_templates"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)  # NULL表示系统预设模板
    template_uuid = Column(CHAR(36), unique=True, index=True, nullable=False,
                          default=lambda: str(uuid.uuid4()))
    name = Column(String(100), nullable=False)  # 模板名称
    description = Column(String(500), nullable=True)  # 模板描述
    template_type = Column(Enum('system', 'user', name='cover_template_type_enum'),
                          nullable=False, default='user')  # 系统模板/用户模板
    orientation = Column(Enum('vertical', 'horizontal', name='cover_orientation_enum'),
                        nullable=False, default='vertical')  # 竖版/横版
    config_json = Column(Text, nullable=False)  # JSON格式的完整配置
    preview_image_path = Column(String(500), nullable=True)  # 模板预览图路径
    is_active = Column(Enum('true', 'false', name='cover_template_active_enum'),
                      nullable=False, default='true')
    use_count = Column(Integer, nullable=False, default=0)  # 使用次数
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    owner = relationship("User", backref="cover_templates")


class CoverFont(Base):
    """封面字体表 - 管理可用字体"""
    __tablename__ = "cover_fonts"

    id = Column(Integer, primary_key=True, index=True)
    font_name = Column(String(100), nullable=False)  # 字体显示名称
    font_family = Column(String(100), nullable=False)  # 字体族名称
    font_file = Column(String(200), nullable=False, unique=True)  # 字体文件名
    font_category = Column(Enum('heiti', 'kaiti', 'songti', 'shouxie', 'yishu', 'other',
                                name='cover_font_category_enum'), nullable=False, default='other')
    # 分类：黑体、楷体、宋体、手写体、艺术字体、其他
    is_active = Column(Enum('true', 'false', name='cover_font_active_enum'),
                      nullable=False, default='true')
    sort_order = Column(Integer, nullable=False, default=0)  # 排序
    created_time = Column(DateTime, default=datetime.now)


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    model_uuid = Column(CHAR(36), nullable=True)  # 关联的音频模型UUID
    video_model_uuid = Column(CHAR(36), nullable=True)  # 关联的视频形象UUID
    task_name = Column(String(200), nullable=False)
    content = Column(Text, nullable=True)  # 文案内容
    subtitle_option = Column(Enum('无', '白', '黑', name='subtitle_option_enum'),
                           nullable=False, default='无')  # 字幕选项
    download_url = Column(String(500), nullable=True)
    task_uuid = Column(CHAR(36), unique=True, index=True,
                       nullable=False, default=lambda: str(uuid.uuid4()))
    task_status = Column(Enum('new', 'processing', 'completed', 'failed', name='task_status_enum'),
                         nullable=False, default='new')
    error_reason = Column(Text, nullable=True)
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now,
                          onupdate=datetime.now)

    # Relationships
    owner = relationship("User", back_populates="tasks")


class Group(Base):
    __tablename__ = "groups"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(200), nullable=False)  # 分组名称
    group_uuid = Column(CHAR(36), unique=True, index=True, nullable=False, default=lambda: str(uuid.uuid4()))
    category = Column(Enum('digital_human', 'material', name='group_category_enum'), nullable=False)  # 分类：数字人、素材
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.time)

    # 添加复合唯一约束：同一用户下的分组名称必须唯一
    __table_args__ = (
        UniqueConstraint('user_id', 'name', name='uq_user_group_name'),
    )

    # Relationships
    owner = relationship("User", backref="groups")

class GroupedDigitalHuman(Base):
    __tablename__ = "grouped_digital_humans"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(200), nullable=False)  # 名称
    grouped_human_uuid = Column(CHAR(36), unique=True, index=True, nullable=False, default=lambda: str(uuid.uuid4()))
    group_uuid = Column(CHAR(36), ForeignKey("groups.group_uuid"), nullable=False)  # 分组UUID
    video_model_uuid = Column(CHAR(36), ForeignKey("video_models.model_uuid"), nullable=False)  # 关联的视频形象UUID
    order_index = Column(Integer, nullable=False)  # 顺序，从1开始累加
    status = Column(Enum('active', 'inactive', name='grouped_human_status_enum'), nullable=False, default='active')  # 状态
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    owner = relationship("User", backref="grouped_digital_humans")
    group = relationship("Group", backref="grouped_digital_humans")
    video_model = relationship("VideoModel", backref="grouped_digital_humans")


class GroupedTask(Base):
    __tablename__ = "grouped_tasks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(200), nullable=False)  # 任务名称
    grouped_task_uuid = Column(CHAR(36), unique=True, index=True, nullable=False, default=lambda: str(uuid.uuid4()))
    group_uuid = Column(CHAR(36), nullable=True)  # 分组UUID（选择分组模式）
    digital_human_folder_path = Column(String(500), nullable=True)  # 本地数字人文件夹路径（选择本地文件夹模式）
    model_uuid = Column(CHAR(36), ForeignKey("models.model_uuid"), nullable=True)  # 声音模型UUID
    status = Column(Enum('new', 'pending', 'processing', 'completed', 'failed', name='grouped_task_status_enum'), nullable=False, default='new')
    ext_json = Column(Text, nullable=True)  # 扩展JSON字段，存储多个数字人视频信息
    content = Column(Text, nullable=True)  # 文案
    digital_human_count = Column(Integer, nullable=False, default=1)  # 数字人个数
    digital_human_order = Column(String(50), nullable=False, default='sequential')  # 数字人出镜顺序：random、sequential、reverse、custom
    custom_order = Column(String(500), nullable=True)  # 自定义顺序，如"1,3,2"
    download_url = Column(String(500), nullable=True)  # 合成后的视频下载地址
    error_reason = Column(Text, nullable=True)
    # 封面配置
    cover_enabled = Column(Enum('true', 'false', name='cover_enabled_enum'), nullable=False, default='false')  # 是否启用封面
    cover_title = Column(String(200), nullable=True)  # 封面标题，默认使用任务名称
    cover_position = Column(String(20), nullable=False, default='center')  # 文字位置：center/top/bottom
    cover_duration = Column(String(10), nullable=False, default='2.0')  # 封面时长(秒)
    cover_image_path = Column(String(500), nullable=True)  # 封面图片路径
    # BGM背景音乐配置
    bgm_enabled = Column(Enum('true', 'false', name='task_bgm_enabled_enum'), nullable=False, default='true')  # 是否启用BGM
    bgm_path = Column(String(500), nullable=True)  # BGM文件路径，None则随机选择
    bgm_volume = Column(String(10), nullable=False, default='0.20')  # BGM音量(0-1)
    bgm_fade_in = Column(String(10), nullable=False, default='1.5')  # 淡入时长(秒)
    bgm_fade_out = Column(String(10), nullable=False, default='2.5')  # 淡出时长(秒)
    bgm_smart_duck = Column(Enum('true', 'false', name='task_bgm_smart_duck_enum'), nullable=False, default='false')  # 智能闪避
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    owner = relationship("User", backref="grouped_tasks")
    group = relationship("Group", foreign_keys=[group_uuid], primaryjoin="GroupedTask.group_uuid == Group.group_uuid", backref="grouped_tasks")
    model = relationship("Model", backref="grouped_tasks")


class GroupedMaterial(Base):
    __tablename__ = "grouped_materials"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(200), nullable=False)  # 素材名称
    grouped_material_uuid = Column(CHAR(36), unique=True, index=True, nullable=False, default=lambda: str(uuid.uuid4()))
    group_uuid = Column(CHAR(36), ForeignKey("groups.group_uuid"), nullable=False)  # 分组UUID
    material_uuid = Column(CHAR(36), ForeignKey("materials.material_uuid"), nullable=False)  # 关联的素材UUID
    order_index = Column(Integer, nullable=False)  # 顺序
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    owner = relationship("User", backref="grouped_materials")
    group = relationship("Group", backref="grouped_materials")
    material = relationship("Material", backref="grouped_materials")


class GroupedMixVideo(Base):
    __tablename__ = "grouped_mix_videos"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(200), nullable=False)  # 分组混剪名称
    grouped_mix_uuid = Column(CHAR(36), unique=True, index=True, nullable=False, default=lambda: str(uuid.uuid4()))
    grouped_task_uuid = Column(CHAR(36), nullable=True)  # 分组任务UUID（与digital_human_folder_path二选一）
    digital_human_folder_path = Column(String(500), nullable=True)  # 本地数字人文件夹路径（与grouped_task_uuid二选一）
    material_group_uuid = Column(CHAR(36), nullable=True)  # 素材分组UUID（可选，与material_folder_path二选一）
    material_folder_path = Column(String(500), nullable=True)  # 本地素材文件夹路径（可选，与material_group_uuid二选一）
    material_order = Column(String(50), nullable=False, default='sequential')  # 素材合成顺序：random、sequential、reverse、custom
    custom_material_order = Column(String(500), nullable=True)  # 自定义素材顺序
    material_ratio = Column(String(10), nullable=False, default='0.5')  # 素材占用比例，0-1之间的一位小数
    wanggan_template = Column(String(200), nullable=True)  # 网感模板
    kaipai_recipe_id = Column(String(100), nullable=True)  # 开拍模板ID
    use_kaipai = Column(Enum('true', 'false', name='use_kaipai_enum'), nullable=False, default='false')  # 是否使用开拍模板
    status = Column(Enum('new', 'pending', 'processing', 'completed', 'failed', name='grouped_mix_status_enum'), nullable=False, default='new')
    output_file_path = Column(String(500), nullable=True)  # 成品文件路径
    error_reason = Column(Text, nullable=True)
    # BGM背景音乐配置
    bgm_enabled = Column(Enum('true', 'false', name='bgm_enabled_enum'), nullable=False, default='true')  # 是否启用BGM
    bgm_path = Column(String(500), nullable=True)  # BGM文件路径，None则随机选择
    bgm_volume = Column(String(10), nullable=False, default='0.20')  # BGM音量(0-1)
    bgm_fade_in = Column(String(10), nullable=False, default='1.5')  # 淡入时长(秒)
    bgm_fade_out = Column(String(10), nullable=False, default='2.5')  # 淡出时长(秒)
    bgm_smart_duck = Column(Enum('true', 'false', name='bgm_smart_duck_enum'), nullable=False, default='false')  # 智能闪避
    # 封面配置
    cover_enabled = Column(Enum('true', 'false', name='mix_cover_enabled_enum'), nullable=False, default='false')  # 是否启用封面
    cover_title = Column(String(200), nullable=True)  # 封面标题，默认使用任务名称
    cover_position = Column(String(20), nullable=False, default='center')  # 文字位置：center/top/bottom
    cover_duration = Column(String(10), nullable=False, default='2.0')  # 封面时长(秒)
    cover_image_path = Column(String(500), nullable=True)  # 封面图片路径
    # 转场配置
    transition_enabled = Column(Enum('true', 'false', name='transition_enabled_enum'), nullable=False, default='false')  # 是否启用转场
    transition_type = Column(String(50), nullable=False, default='fade')  # 转场类型：fade/dissolve/wipe/slide/zoom/glitch/ink_splash/glass_shatter
    transition_duration = Column(String(10), nullable=False, default='0.5')  # 转场时长（秒）
    transition_asset_uuid = Column(CHAR(36), nullable=True)  # 自定义转场素材UUID
    digital_material_transition = Column(Enum('true', 'false', name='dm_transition_enum'), nullable=False, default='true')  # 数字人↔素材边界转场
    material_material_transition = Column(Enum('true', 'false', name='mm_transition_enum'), nullable=False, default='true')  # 素材↔素材边界转场
    # 特效配置
    effects_enabled = Column(Enum('true', 'false', name='effects_enabled_enum'), nullable=False, default='false')  # 是否启用特效
    effects_config_json = Column(Text, nullable=True)  # JSON格式特效配置（可指定特定时间点的特效）
    effects_density = Column(String(10), nullable=False, default='medium')  # 特效密度：low/medium/high
    effects_random_seed = Column(String(20), nullable=True)  # 随机种子（用于可重复的随机效果）
    # 镜头裂纹特效配置
    camera_hit_enabled = Column(Enum('true', 'false', name='camera_hit_enabled_enum'), nullable=False, default='false')  # 是否启用镜头裂纹特效
    camera_hit_intensity = Column(String(10), nullable=False, default='high')  # 裂纹强度：low/medium/high
    # 渲染质量
    render_quality = Column(String(20), nullable=False, default='high')  # 渲染质量：fast/balanced/high/ultra
    # 【新增】智能触发模式
    trigger_mode = Column(String(20), nullable=False, default='random')  # 触发模式：random（随机）、smart（智能结构）
    # 【新增】氛围滤镜
    atmosphere_filter = Column(String(50), nullable=True)  # 氛围滤镜：teal_orange/cyberpunk/warm_tone/cool_tone/soft_glow/hdr_sharpen
    # 【新增】字幕特效配置
    subtitle_effect_enabled = Column(Enum('true', 'false', name='subtitle_effect_enabled_enum'), nullable=False, default='false')  # 是否启用字幕特效
    subtitle_effect_type = Column(String(30), nullable=False, default='outline')  # 字幕特效类型：static/outline/pop_in/shake/energy/fade/stretch/typewriter/slide_in/karaoke/wave/rainbow/energy_pulse
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    owner = relationship("User", backref="grouped_mix_videos")
    grouped_task = relationship("GroupedTask", foreign_keys=[grouped_task_uuid], primaryjoin="GroupedMixVideo.grouped_task_uuid == GroupedTask.grouped_task_uuid", backref="grouped_mix_videos")
    material_group = relationship("Group", foreign_keys=[material_group_uuid], primaryjoin="GroupedMixVideo.material_group_uuid == Group.group_uuid", backref="material_mix_videos")


class GroupedMixKaipaiTask(Base):
    __tablename__ = "grouped_mix_kaipai_tasks"

    id = Column(Integer, primary_key=True, index=True)
    grouped_mix_uuid = Column(CHAR(36), ForeignKey("grouped_mix_videos.grouped_mix_uuid"), nullable=False, unique=True)  # 分组混剪UUID
    recipe_id = Column(String(100), nullable=False)  # 使用的开拍配方ID
    upload_record_id = Column(String(100), nullable=True)  # 上传后的record_id
    formula_task_id = Column(String(100), nullable=True)  # 制作任务ID
    export_task_id = Column(String(100), nullable=True)  # 导出任务ID
    kaipai_result_url = Column(String(500), nullable=True)  # 开拍成品URL
    status = Column(Enum('pending', 'uploading', 'processing', 'exporting', 'completed', 'failed', name='kaipai_task_status_enum'), nullable=False, default='pending')
    error_reason = Column(Text, nullable=True)
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    grouped_mix = relationship("GroupedMixVideo", backref="kaipai_tasks")


class WangganTemplate(Base):
    __tablename__ = "wanggan_templates"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(200), nullable=False)  # 模板名称
    description = Column(Text, nullable=True)  # 模板描述
    token_cost = Column(String(20), nullable=False, default='1.0')  # 令牌消耗/秒
    config = Column(Text, nullable=True)  # JSON格式的模板配置
    is_active = Column(Enum('true', 'false', name='wanggan_template_active_enum'), nullable=False, default='true')  # 是否启用
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    owner = relationship("User", backref="wanggan_templates")


class KaipaiConfig(Base):
    __tablename__ = "kaipai_configs"

    id = Column(Integer, primary_key=True, index=True)
    access_token = Column(Text, nullable=False)  # Access-Token
    mt_web_access_token = Column(Text, nullable=False)  # __mt_web_access_token__
    is_active = Column(Enum('true', 'false', name='kaipai_config_active_enum'), nullable=False, default='true')  # 是否启用
    description = Column(String(500), nullable=True)  # 配置描述
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class KaipaiRecipe(Base):
    __tablename__ = "kaipai_recipes"

    id = Column(Integer, primary_key=True, index=True)
    recipe_id = Column(String(100), unique=True, nullable=False, index=True)  # 开拍配方ID
    recipe_name = Column(String(200), nullable=False)  # 配方名称
    thumbnail = Column(String(500), nullable=True)  # 缩略图
    change_vertical_thumbnail = Column(String(500), nullable=True)  # 竖版缩略图
    dynamic_thumbnail = Column(String(500), nullable=True)  # 动态缩略图
    recipe_type = Column(Integer, nullable=True)  # 类型
    pay_type = Column(Integer, nullable=True)  # 付费类型
    is_fill_light = Column(Integer, nullable=False, default=0)  # 是否补光
    is_cutout = Column(Integer, nullable=False, default=0)  # 是否抠图
    theme_color_list = Column(Text, nullable=True)  # 主题颜色列表（JSON格式）
    ext_data = Column(Text, nullable=True)  # 扩展数据（JSON格式）
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class BatchProcess(Base):
    """Python批量处理任务"""
    __tablename__ = "batch_processes"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(CHAR(36), unique=True, index=True, nullable=False, default=lambda: str(uuid.uuid4()))
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    materials_path = Column(Text, nullable=False)  # 素材路径（Windows格式，可存储JSON格式的路径列表）
    articles_path = Column(String(500), nullable=False)  # 文案路径（Windows格式）
    material_assignment = Column(String(20), default='all')  # 素材分配方式: all/random
    group_uuid = Column(CHAR(36), nullable=False)  # 分组UUID
    status = Column(Enum('pending', 'processing', 'completed', 'failed', name='batch_process_status_enum'),
                   nullable=False, default='pending')
    progress = Column(Integer, default=0)  # 进度 0-100
    current_step = Column(String(200), nullable=True)  # 当前步骤描述
    tasks_created = Column(Integer, default=0)  # 创建的任务数
    mix_videos_created = Column(Integer, default=0)  # 创建的混剪数
    material_groups_created = Column(Integer, default=0)  # 创建的素材分组数
    synthesis_started = Column(Integer, default=0)  # 已启动渲染的任务数
    digital_human_count = Column(Integer, default=1)  # 数字人数量
    digital_human_order = Column(String(20), default='sequential')  # 数字人顺序: sequential/random
    voice_model_uuid = Column(CHAR(36), nullable=True)  # 声音模型UUID
    model_uuid = Column(CHAR(36), nullable=True)  # 声音模型UUID (兼容旧字段)
    material_ratio = Column(String(10), default='0.5')  # 素材占比
    material_order = Column(String(20), default='sequential')  # 素材顺序: sequential/random
    error = Column(Text, nullable=True)  # 错误信息
    log = Column(Text, nullable=True)  # 处理日志（JSON格式）
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    owner = relationship("User", backref="batch_processes")


class EncodingStats(Base):
    """编码统计记录表 - 用于追踪GPU/CPU编码使用情况"""
    __tablename__ = "encoding_stats"

    id = Column(Integer, primary_key=True, index=True)
    task_uuid = Column(CHAR(36), index=True, nullable=True)  # 关联任务UUID
    task_type = Column(String(50), nullable=False, default='video')  # 任务类型: video, grouped_mix
    encoder_type = Column(String(50), nullable=False)  # 编码器类型: nvenc, libx264, fallback
    encoder_name = Column(String(50), nullable=False)  # 具体编码器: h264_nvenc, hevc_nvenc, libx264
    was_fallback = Column(Integer, nullable=False, default=0)  # 是否为降级编码: 0=否, 1=是
    fallback_reason = Column(Text, nullable=True)  # 降级原因
    gpu_memory_before = Column(Integer, nullable=True)  # 编码前GPU显存(MB)
    gpu_memory_after = Column(Integer, nullable=True)  # 编码后GPU显存(MB)
    encoding_duration = Column(Integer, nullable=True)  # 编码耗时(秒)
    video_duration = Column(Integer, nullable=True)  # 视频时长(秒)
    output_size = Column(Integer, nullable=True)  # 输出文件大小(字节)
    resolution = Column(String(20), nullable=True)  # 分辨率: 1080x1920
    fps = Column(Integer, nullable=True)  # 帧率
    bitrate = Column(String(20), nullable=True)  # 码率: 15M
    success = Column(Integer, nullable=False, default=1)  # 是否成功: 0=失败, 1=成功
    error_message = Column(Text, nullable=True)  # 错误信息
    created_time = Column(DateTime, default=datetime.now, index=True)


class GpuModelStats(Base):
    """GPU模型使用统计表"""
    __tablename__ = "gpu_model_stats"

    id = Column(Integer, primary_key=True, index=True)
    model_name = Column(String(100), unique=True, nullable=False, index=True)
    model_type = Column(String(50), nullable=False)  # tts, digital_human, srt, vocal_separation
    priority = Column(String(20), nullable=False, default='medium')  # high, medium, low
    status = Column(String(20), nullable=False, default='unloaded')  # loaded, unloaded, loading, unloading
    last_used_at = Column(DateTime, nullable=True)
    total_calls = Column(Integer, nullable=False, default=0)
    load_count = Column(Integer, nullable=False, default=0)
    unload_count = Column(Integer, nullable=False, default=0)
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class GpuModelLifecycleLog(Base):
    """GPU模型生命周期日志表"""
    __tablename__ = "gpu_model_lifecycle_logs"

    id = Column(Integer, primary_key=True, index=True)
    model_name = Column(String(100), nullable=False, index=True)
    action = Column(String(20), nullable=False)  # load, unload, load_failed, unload_failed
    reason = Column(String(200), nullable=True)  # manual_api, predictive_preload, vram_reload, idle_timeout
    memory_before_mb = Column(Integer, nullable=True)
    memory_after_mb = Column(Integer, nullable=True)
    duration_sec = Column(Float, nullable=True)
    success = Column(Integer, nullable=False, default=1)  # 0=失败, 1=成功
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now, index=True)


class VocalSeparationTask(Base):
    """人声分离任务表"""
    __tablename__ = "vocal_separation_tasks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    task_uuid = Column(CHAR(36), unique=True, index=True, nullable=False, default=lambda: str(uuid.uuid4()))
    task_name = Column(String(200), nullable=False)

    # 输入文件
    input_file_path = Column(String(500), nullable=False)
    input_file_size = Column(Integer, nullable=False)  # 字节
    input_duration = Column(Float, nullable=True)  # 秒

    # 分离配置
    separation_mode = Column(Enum('2stem', '4stem', name='vocal_separation_mode_enum'), nullable=False, default='2stem')  # 2轨/4轨
    model_name = Column(String(50), nullable=False, default='mdx_extra_q')  # Demucs模型

    # 任务状态
    status = Column(Enum('new', 'queued', 'processing', 'completed', 'failed', name='vocal_separation_status_enum'),
                   nullable=False, default='new')
    progress = Column(Integer, nullable=False, default=0)  # 0-100
    error_reason = Column(Text, nullable=True)

    # 输出文件（2-stem）
    output_vocals_path = Column(String(500), nullable=True)
    output_accompaniment_path = Column(String(500), nullable=True)

    # 输出文件（4-stem，可选）
    output_drums_path = Column(String(500), nullable=True)
    output_bass_path = Column(String(500), nullable=True)
    output_other_path = Column(String(500), nullable=True)

    # OSS链接
    oss_vocals_url = Column(String(500), nullable=True)
    oss_accompaniment_url = Column(String(500), nullable=True)
    oss_drums_url = Column(String(500), nullable=True)
    oss_bass_url = Column(String(500), nullable=True)
    oss_other_url = Column(String(500), nullable=True)

    # 时间戳
    created_time = Column(DateTime, default=datetime.now, index=True)
    started_time = Column(DateTime, nullable=True)
    completed_time = Column(DateTime, nullable=True)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    owner = relationship("User", backref="vocal_separation_tasks")


class UserVocalSeparationQuota(Base):
    """用户人声分离配额表"""
    __tablename__ = "user_vocal_separation_quotas"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    daily_limit = Column(Integer, nullable=False, default=10)  # 每日限额（普通用户10次）
    daily_used = Column(Integer, nullable=False, default=0)
    monthly_limit = Column(Integer, nullable=False, default=100)  # 每月限额
    monthly_used = Column(Integer, nullable=False, default=0)
    last_reset_date = Column(DateTime, default=datetime.now)
    last_monthly_reset = Column(DateTime, default=datetime.now)

    # 管理员无限额标记
    is_unlimited = Column(Integer, nullable=False, default=0)  # 0=有限额, 1=无限额

    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    owner = relationship("User", backref="vocal_separation_quota", uselist=False)


class CapCutTemplate(Base):
    """CapCut模板管理表"""
    __tablename__ = "capcut_templates"

    id = Column(Integer, primary_key=True, index=True)
    template_uuid = Column(CHAR(36), unique=True, index=True, nullable=False, default=lambda: str(uuid.uuid4()))
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    # 基础信息
    name = Column(String(255), nullable=False)  # 模板名称
    description = Column(Text, nullable=True)  # 模板描述
    template_path = Column(String(1024), nullable=False)  # CapCut草稿目录路径

    # 占位符配置（JSON格式存储）
    placeholders = Column(Text, nullable=True)  # 占位符定义JSON，如 {"VIDEO_1": "视频素材1", "TITLE": "标题文字"}

    # 状态
    status = Column(Enum('active', 'inactive', name='capcut_template_status_enum'), nullable=False, default='active')

    # 时间戳
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    owner = relationship("User", backref="capcut_templates")


class CapCutTask(Base):
    """CapCut模板任务表"""
    __tablename__ = "capcut_tasks"

    id = Column(Integer, primary_key=True, index=True)
    task_uuid = Column(CHAR(36), unique=True, index=True, nullable=False, default=lambda: str(uuid.uuid4()))
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    template_uuid = Column(CHAR(36), ForeignKey("capcut_templates.template_uuid"), nullable=False)

    # 任务名称
    name = Column(String(255), nullable=False)  # 任务名称

    # 占位符填充数据（JSON格式）
    fill_data = Column(Text, nullable=True)  # 占位符填充数据JSON，如 {"VIDEO_1": "/path/to/video.mp4", "TITLE": "新标题"}

    # 数据来源关联（可选）
    digital_human_task_uuid = Column(CHAR(36), nullable=True)  # 数字人任务UUID
    material_group_uuid = Column(CHAR(36), nullable=True)  # 素材分组UUID

    # BGM设置
    bgm_enabled = Column(Enum('true', 'false', name='capcut_bgm_enabled_enum'), nullable=False, default='false')
    bgm_source = Column(Enum('material_group', 'custom', name='capcut_bgm_source_enum'), nullable=True)
    bgm_material_group_uuid = Column(CHAR(36), nullable=True)  # BGM素材分组UUID
    bgm_custom_path = Column(String(1024), nullable=True)  # 自定义BGM路径
    bgm_volume = Column(Float, nullable=False, default=0.5)  # BGM音量0-1

    # 输出路径
    output_draft_path = Column(String(1024), nullable=True)  # 生成的草稿目录路径

    # 状态
    status = Column(Enum('new', 'processing', 'completed', 'failed', name='capcut_task_status_enum'), nullable=False, default='new')
    error_reason = Column(Text, nullable=True)  # 错误原因

    # 时间戳
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    # Relationships
    owner = relationship("User", backref="capcut_tasks")
    template = relationship("CapCutTemplate", backref="tasks")


def get_db() -> Session:
    """获取数据库会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_db_session() -> Session:
    """获取数据库会话（直接返回Session对象，用于线程池管理）"""
    return SessionLocal()


def create_database_indexes():
    """创建数据库索引以提高查询性能"""
    try:
        db = SessionLocal()
        try:
            # 创建索引的SQL语句（兼容MySQL 5.7+）
            indexes = [
                ("idx_tasks_user_id_created_time",
                 "CREATE INDEX idx_tasks_user_id_created_time ON tasks(user_id, created_time DESC)"),
                ("idx_tasks_created_time",
                 "CREATE INDEX idx_tasks_created_time ON tasks(created_time DESC)"),
                ("idx_tasks_status",
                 "CREATE INDEX idx_tasks_status ON tasks(task_status)"),
                ("idx_tasks_status_updated",
                 "CREATE INDEX idx_tasks_status_updated ON tasks(task_status, updated_time DESC)"),
                ("idx_tasks_user_status_updated",
                 "CREATE INDEX idx_tasks_user_status_updated ON tasks(user_id, task_status, updated_time DESC)"),
                ("idx_models_user_id_created_time",
                 "CREATE INDEX idx_models_user_id_created_time ON models(user_id, created_time DESC)"),
                ("idx_models_train_status",
                 "CREATE INDEX idx_models_train_status ON models(train_status)"),
                ("idx_models_status_updated",
                 "CREATE INDEX idx_models_status_updated ON models(train_status, updated_time DESC)"),
                ("idx_models_user_status_updated",
                 "CREATE INDEX idx_models_user_status_updated ON models(user_id, train_status, updated_time DESC)"),
                ("idx_users_user_type",
                 "CREATE INDEX idx_users_user_type ON users(user_type)")
            ]

            for index_name, index_sql in indexes:
                try:
                    # 先检查索引是否存在
                    check_sql = f"""
                        SELECT COUNT(*) FROM information_schema.statistics
                        WHERE table_schema = DATABASE()
                        AND table_name = '{index_sql.split(' ON ')[1].split('(')[0]}'
                        AND index_name = '{index_name}'
                    """
                    result = db.execute(text(check_sql)).scalar()

                    if result == 0:
                        db.execute(text(index_sql))
                        logger.info(f"Index created: {index_name}")
                    else:
                        logger.info(f"Index already exists: {index_name}")
                except Exception as e:
                    logger.warning(
                        f"Index creation failed for {index_name}: {str(e)}")

            db.commit()
            logger.info("Database indexes creation process completed")
        finally:
            db.close()
    except Exception as e:
        logger.error(f"Database index creation failed: {str(e)}")


def init_database():
    """初始化数据库"""
    try:
        # Create all tables
        Base.metadata.create_all(bind=engine)
        # 确保所有表存在
        Base.metadata.create_all(bind=engine, tables=[
            Material.__table__, MixVideo.__table__, Group.__table__,
            GroupedDigitalHuman.__table__, GroupedTask.__table__,
            GroupedMaterial.__table__, GroupedMixVideo.__table__,
            WangganTemplate.__table__, KaipaiConfig.__table__,
            KaipaiRecipe.__table__, GroupedMixKaipaiTask.__table__,
            BatchProcess.__table__, EncodingStats.__table__,
            CapCutTemplate.__table__, CapCutTask.__table__
        ])
        logger.info("Database tables created successfully")

        # Create indexes for better performance
        create_database_indexes()

        # Create default admin user
        db = SessionLocal()
        try:
            admin_user = db.query(User).filter(
                User.username == "admin").first()
            if not admin_user:
                admin_user = User(
                    username="admin",
                    nickname="系统管理员",
                    user_type="admin",
                    expire_time=None  # 永不失效
                )
                admin_user.set_password("admin123")  # 默认密码
                db.add(admin_user)
                db.commit()
                logger.info("Default admin user created: admin/admin123")
            else:
                logger.info("Admin user already exists")

            # 重置所有进行中的任务为失败状态
            reset_processing_tasks()
            reset_processing_mix_videos(db)
        finally:
            db.close()

    except Exception as e:
        logger.error(f"Error initializing database: {str(e)}")
        raise


def get_user_by_username(db: Session, username: str) -> Optional[User]:
    """根据用户名获取用户"""
    return db.query(User).filter(User.username == username).first()


def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
    """根据ID获取用户"""
    return db.query(User).filter(User.id == user_id).first()


def create_user(db: Session, username: str, nickname: str, password: str,
                user_type: str = "user", expire_days: int = 30) -> User:
    """创建用户"""
    user = User(
        username=username,
        nickname=nickname,
        user_type=user_type,
        expire_time=datetime.now() + timedelta(days=expire_days) if user_type != "admin" else None
    )
    user.set_password(password)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update_user(db: Session, user_id: int, nickname: str = None, password: str = None,
                expire_time: datetime = None) -> Optional[User]:
    """更新用户信息"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return None

    if nickname is not None:
        user.nickname = nickname
    if password is not None:
        user.set_password(password)
    if expire_time is not None:
        user.expire_time = expire_time

    user.updated_time = datetime.now()
    db.commit()
    db.refresh(user)
    return user


def get_models_by_user(db: Session, user_id: int, skip: int = 0, limit: int = 100) -> List[Model]:
    """获取用户的模型列表"""
    return db.query(Model).filter(Model.user_id == user_id).offset(skip).limit(limit).all()


def get_all_models(db: Session, skip: int = 0, limit: int = 100) -> List[Model]:
    """获取所有模型列表（管理员用）"""
    return db.query(Model).offset(skip).limit(limit).all()


def get_completed_models_by_user(db: Session, user_id: int, limit: int = 50) -> List[Model]:
    """获取用户的已完成模型列表（优化版）"""
    return db.query(Model).filter(
        Model.user_id == user_id,
        Model.train_status == 'completed'
    ).order_by(Model.updated_time.desc()).limit(limit).all()


def get_completed_tasks_by_user(db: Session, user_id: int) -> List[Task]:
    """获取用户的已完成任务列表"""
    return db.query(Task).filter(Task.user_id == user_id, Task.task_status == 'completed').all()


# Material related functions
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


def get_all_completed_models(db: Session, limit: int = 100) -> List[Model]:
    """获取所有已完成模型列表（管理员用，优化版）"""
    from sqlalchemy.orm import joinedload
    return db.query(Model).options(joinedload(Model.owner)).filter(
        Model.train_status == 'completed'
    ).order_by(Model.updated_time.desc()).limit(limit).all()


def create_model(db: Session, user_id: int, model_name: str) -> Model:
    """创建模型"""
    model = Model(
        user_id=user_id,
        model_name=model_name
    )
    db.add(model)
    db.commit()
    db.refresh(model)
    return model


def get_tasks_by_user(db: Session, user_id: int, skip: int = 0, limit: int = 100) -> List[Task]:
    """获取用户的任务列表"""
    return db.query(Task).filter(Task.user_id == user_id).order_by(Task.created_time.desc()).offset(skip).limit(limit).all()


def get_all_tasks(db: Session, skip: int = 0, limit: int = 100) -> List[Task]:
    """获取所有任务列表（管理员用）"""
    from sqlalchemy.orm import joinedload
    return db.query(Task).options(joinedload(Task.owner)).order_by(Task.created_time.desc()).offset(skip).limit(limit).all()


def get_tasks_count_by_user(db: Session, user_id: int) -> int:
    """获取用户任务总数"""
    return db.query(Task).filter(Task.user_id == user_id).count()


def get_all_tasks_count(db: Session) -> int:
    """获取所有任务总数"""
    return db.query(Task).count()


def get_models_count_by_user(db: Session, user_id: int) -> int:
    """获取用户模型总数"""
    return db.query(Model).filter(Model.user_id == user_id).count()


def get_all_models_count(db: Session) -> int:
    """获取所有模型总数"""
    return db.query(Model).count()


def get_model_by_uuid(db: Session, model_uuid: str) -> Optional[Model]:
    """根据UUID获取模型"""
    return db.query(Model).filter(Model.model_uuid == model_uuid).first()


def create_task(db: Session, user_id: int, task_name: str, content: str = None,
                model_uuid: str = None, video_model_uuid: str = None, subtitle_option: str = '无') -> Task:
    """创建任务"""
    task = Task(
        user_id=user_id,
        task_name=task_name,
        content=content,
        model_uuid=model_uuid,
        video_model_uuid=video_model_uuid,
        subtitle_option=subtitle_option
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


# Video Model related functions
def get_video_models_by_user(db: Session, user_id: int, skip: int = 0, limit: int = 100) -> List[VideoModel]:
    """获取用户的视频形象列表"""
    return db.query(VideoModel).filter(VideoModel.user_id == user_id).order_by(VideoModel.created_time.desc()).offset(skip).limit(limit).all()


# Mix Video related functions
def get_mix_videos_by_user(db: Session, user_id: int, skip: int = 0, limit: int = 20) -> List[MixVideo]:
    """获取用户的混剪列表"""
    return db.query(MixVideo).filter(MixVideo.user_id == user_id).order_by(MixVideo.created_time.desc()).offset(skip).limit(limit).all()


def get_all_mix_videos(db: Session, skip: int = 0, limit: int = 20) -> List[MixVideo]:
    """获取所有混剪列表（管理员用）"""
    return db.query(MixVideo).join(MixVideo.owner).order_by(MixVideo.created_time.desc()).offset(skip).limit(limit).all()


def get_mix_videos_count_by_user(db: Session, user_id: int) -> int:
    """获取用户的混剪总数"""
    return db.query(MixVideo).filter(MixVideo.user_id == user_id).count()


def get_all_mix_videos_count(db: Session) -> int:
    """获取所有混剪总数"""
    return db.query(MixVideo).count()


def create_mix_video(db: Session, user_id: int, name: str, material_uuid: str, task_uuid: str) -> MixVideo:
    """创建混剪记录"""
    mix_video = MixVideo(
        user_id=user_id,
        name=name,
        material_uuid=material_uuid,
        task_uuid=task_uuid
    )
    db.add(mix_video)
    db.commit()
    db.refresh(mix_video)
    return mix_video


def get_mix_video_by_uuid(db: Session, mix_uuid: str) -> Optional[MixVideo]:
    """根据UUID获取混剪记录"""
    return db.query(MixVideo).filter(MixVideo.mix_uuid == mix_uuid).first()


def update_mix_video_status(db: Session, mix_uuid: str, status: str, error_reason: str = None, output_file_path: str = None):
    """更新混剪状态"""
    mix_video = db.query(MixVideo).filter(MixVideo.mix_uuid == mix_uuid).first()
    if mix_video:
        mix_video.status = status
        if error_reason is not None:
            mix_video.error_reason = error_reason
        if output_file_path is not None:
            mix_video.output_file_path = output_file_path
        mix_video.updated_time = datetime.now()
        db.commit()
        return True
    return False


def delete_mix_video(db: Session, mix_uuid: str) -> bool:
    """删除混剪记录"""
    mix_video = db.query(MixVideo).filter(MixVideo.mix_uuid == mix_uuid).first()
    if mix_video:
        # 删除成品文件
        if mix_video.output_file_path and os.path.exists(mix_video.output_file_path):
            try:
                os.remove(mix_video.output_file_path)
            except Exception as e:
                logger.warning(f"删除混剪文件失败: {e}")

        db.delete(mix_video)
        db.commit()
        return True
    return False


def reset_processing_mix_videos(db: Session):
    """重置所有进行中的混剪任务为失败状态（系统重启时调用）"""
    processing_mix_videos = db.query(MixVideo).filter(MixVideo.status == 'processing').all()
    for mix_video in processing_mix_videos:
        mix_video.status = 'failed'
        mix_video.error_reason = '系统重启'
        mix_video.updated_time = datetime.now()
    db.commit()
    logger.info(f"重置了 {len(processing_mix_videos)} 个进行中的混剪任务为失败状态")


def get_all_video_models(db: Session, skip: int = 0, limit: int = 100) -> List[VideoModel]:
    """获取所有视频形象列表（管理员用）"""
    from sqlalchemy.orm import joinedload
    return db.query(VideoModel).options(joinedload(VideoModel.owner)).order_by(VideoModel.created_time.desc()).offset(skip).limit(limit).all()


def get_completed_video_models_by_user(db: Session, user_id: int, limit: int = 50) -> List[VideoModel]:
    """获取用户的已完成视频形象列表"""
    return db.query(VideoModel).filter(
        VideoModel.user_id == user_id,
        VideoModel.train_status == 'completed'
    ).order_by(VideoModel.updated_time.desc()).limit(limit).all()


def get_all_completed_video_models(db: Session, limit: int = 100) -> List[VideoModel]:
    """获取所有已完成视频形象列表（管理员用）"""
    from sqlalchemy.orm import joinedload
    return db.query(VideoModel).options(joinedload(VideoModel.owner)).filter(
        VideoModel.train_status == 'completed'
    ).order_by(VideoModel.updated_time.desc()).limit(limit).all()


def get_video_models_count_by_user(db: Session, user_id: int) -> int:
    """获取用户视频形象总数"""
    return db.query(VideoModel).filter(VideoModel.user_id == user_id).count()


def get_all_video_models_count(db: Session) -> int:
    """获取所有视频形象总数"""
    return db.query(VideoModel).count()


def create_video_model(db: Session, user_id: int, model_name: str) -> VideoModel:
    """创建视频形象"""
    video_model = VideoModel(
        user_id=user_id,
        model_name=model_name
    )
    db.add(video_model)
    db.commit()
    db.refresh(video_model)
    return video_model


def get_video_model_by_uuid(db: Session, model_uuid: str) -> Optional[VideoModel]:
    """根据UUID获取视频形象"""
    return db.query(VideoModel).filter(VideoModel.model_uuid == model_uuid).first()


def update_video_model_status(db: Session, model_uuid: str, status: str,
                              download_url: str = None, error_reason: str = None) -> Optional[VideoModel]:
    """更新视频形象状态"""
    video_model = db.query(VideoModel).filter(
        VideoModel.model_uuid == model_uuid).first()
    if video_model:
        video_model.train_status = status
        if download_url is not None:
            video_model.download_url = download_url
        if error_reason is not None:
            video_model.error_reason = error_reason
        video_model.updated_time = datetime.now()
        db.commit()
        db.refresh(video_model)
    return video_model


def update_video_model_name(db: Session, model_uuid: str, model_name: str) -> Optional[VideoModel]:
    """更新视频形象名称"""
    video_model = db.query(VideoModel).filter(
        VideoModel.model_uuid == model_uuid).first()
    if video_model:
        video_model.model_name = model_name
        video_model.updated_time = datetime.now()
        db.commit()
        db.refresh(video_model)
    return video_model


def delete_video_model(db: Session, model_uuid: str) -> bool:
    """删除视频形象"""
    video_model = db.query(VideoModel).filter(
        VideoModel.model_uuid == model_uuid).first()
    if video_model:
        db.delete(video_model)
        db.commit()
        return True
    return False


# System Settings related functions
def get_system_setting(db: Session, setting_key: str) -> Optional[SystemSetting]:
    """获取系统设置"""
    return db.query(SystemSetting).filter(SystemSetting.setting_key == setting_key).first()


def get_all_system_settings(db: Session) -> List[SystemSetting]:
    """获取所有系统设置"""
    return db.query(SystemSetting).order_by(SystemSetting.setting_key).all()


def create_or_update_system_setting(db: Session, setting_key: str, setting_value: str,
                                   setting_type: str = 'text', description: str = None) -> SystemSetting:
    """创建或更新系统设置"""
    setting = db.query(SystemSetting).filter(SystemSetting.setting_key == setting_key).first()

    if setting:
        # 更新现有设置
        setting.setting_value = setting_value
        setting.setting_type = setting_type
        if description is not None:
            setting.description = description
        setting.updated_time = datetime.now()
    else:
        # 创建新设置
        setting = SystemSetting(
            setting_key=setting_key,
            setting_value=setting_value,
            setting_type=setting_type,
            description=description
        )
        db.add(setting)

    db.commit()
    db.refresh(setting)
    return setting


def delete_system_setting(db: Session, setting_key: str) -> bool:
    """删除系统设置"""
    setting = db.query(SystemSetting).filter(SystemSetting.setting_key == setting_key).first()
    if setting:
        db.delete(setting)
        db.commit()
        return True
    return False


# ==================== CoverTemplate CRUD ====================

def get_cover_template(db: Session, template_uuid: str) -> Optional[CoverTemplate]:
    """根据UUID获取封面模板"""
    return db.query(CoverTemplate).filter(CoverTemplate.template_uuid == template_uuid).first()


def get_cover_templates(db: Session, user_id: Optional[int] = None,
                        template_type: Optional[str] = None,
                        orientation: Optional[str] = None,
                        is_active: str = 'true') -> List[CoverTemplate]:
    """获取封面模板列表"""
    query = db.query(CoverTemplate)

    if is_active:
        query = query.filter(CoverTemplate.is_active == is_active)

    if template_type:
        query = query.filter(CoverTemplate.template_type == template_type)
    elif user_id:
        # 获取系统模板 + 用户自己的模板
        query = query.filter(
            (CoverTemplate.template_type == 'system') |
            (CoverTemplate.user_id == user_id)
        )

    if orientation:
        query = query.filter(CoverTemplate.orientation == orientation)

    return query.order_by(CoverTemplate.template_type.desc(), CoverTemplate.use_count.desc()).all()


def create_cover_template(db: Session, name: str, config_json: str,
                          user_id: Optional[int] = None,
                          template_type: str = 'user',
                          orientation: str = 'vertical',
                          description: Optional[str] = None,
                          preview_image_path: Optional[str] = None) -> CoverTemplate:
    """创建封面模板"""
    template = CoverTemplate(
        user_id=user_id,
        name=name,
        description=description,
        template_type=template_type,
        orientation=orientation,
        config_json=config_json,
        preview_image_path=preview_image_path
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return template


def update_cover_template(db: Session, template_uuid: str,
                          name: Optional[str] = None,
                          description: Optional[str] = None,
                          config_json: Optional[str] = None,
                          preview_image_path: Optional[str] = None,
                          is_active: Optional[str] = None) -> Optional[CoverTemplate]:
    """更新封面模板"""
    template = db.query(CoverTemplate).filter(CoverTemplate.template_uuid == template_uuid).first()
    if not template:
        return None

    if name is not None:
        template.name = name
    if description is not None:
        template.description = description
    if config_json is not None:
        template.config_json = config_json
    if preview_image_path is not None:
        template.preview_image_path = preview_image_path
    if is_active is not None:
        template.is_active = is_active

    template.updated_time = datetime.now()
    db.commit()
    db.refresh(template)
    return template


def delete_cover_template(db: Session, template_uuid: str) -> bool:
    """删除封面模板（仅允许删除用户模板）"""
    template = db.query(CoverTemplate).filter(
        CoverTemplate.template_uuid == template_uuid,
        CoverTemplate.template_type == 'user'
    ).first()
    if template:
        db.delete(template)
        db.commit()
        return True
    return False


def increment_cover_template_use_count(db: Session, template_uuid: str) -> Optional[CoverTemplate]:
    """增加模板使用次数"""
    template = db.query(CoverTemplate).filter(CoverTemplate.template_uuid == template_uuid).first()
    if template:
        template.use_count += 1
        db.commit()
        db.refresh(template)
    return template


# ==================== CoverFont CRUD ====================

def get_cover_font(db: Session, font_file: str) -> Optional[CoverFont]:
    """根据文件名获取字体"""
    return db.query(CoverFont).filter(CoverFont.font_file == font_file).first()


def get_cover_fonts(db: Session, category: Optional[str] = None,
                    is_active: str = 'true') -> List[CoverFont]:
    """获取字体列表"""
    query = db.query(CoverFont)

    if is_active:
        query = query.filter(CoverFont.is_active == is_active)

    if category:
        query = query.filter(CoverFont.font_category == category)

    return query.order_by(CoverFont.sort_order, CoverFont.font_name).all()


def create_cover_font(db: Session, font_name: str, font_family: str,
                      font_file: str, font_category: str = 'other',
                      sort_order: int = 0) -> CoverFont:
    """创建字体记录"""
    font = CoverFont(
        font_name=font_name,
        font_family=font_family,
        font_file=font_file,
        font_category=font_category,
        sort_order=sort_order
    )
    db.add(font)
    db.commit()
    db.refresh(font)
    return font


def update_cover_font(db: Session, font_file: str,
                      font_name: Optional[str] = None,
                      is_active: Optional[str] = None,
                      sort_order: Optional[int] = None) -> Optional[CoverFont]:
    """更新字体记录"""
    font = db.query(CoverFont).filter(CoverFont.font_file == font_file).first()
    if not font:
        return None

    if font_name is not None:
        font.font_name = font_name
    if is_active is not None:
        font.is_active = is_active
    if sort_order is not None:
        font.sort_order = sort_order

    db.commit()
    db.refresh(font)
    return font


def delete_cover_font(db: Session, font_file: str) -> bool:
    """删除字体记录"""
    font = db.query(CoverFont).filter(CoverFont.font_file == font_file).first()
    if font:
        db.delete(font)
        db.commit()
        return True
    return False


def update_model_status(db: Session, model_uuid: str, status: str,
                        download_url: str = None, error_reason: str = None) -> Optional[Model]:
    """更新模型状态"""
    model = db.query(Model).filter(Model.model_uuid == model_uuid).first()
    if model:
        model.train_status = status
        if download_url:
            model.download_url = download_url
        if error_reason:
            model.error_reason = error_reason
        model.updated_time = datetime.now()
        db.commit()
        db.refresh(model)
    return model


def update_task_status(db: Session, task_uuid: str, status: str,
                       download_url: str = None, error_reason: str = None) -> Optional[Task]:
    """更新任务状态"""
    task = db.query(Task).filter(Task.task_uuid == task_uuid).first()
    if task:
        task.task_status = status
        if download_url:
            task.download_url = download_url
        if error_reason:
            task.error_reason = error_reason
        task.updated_time = datetime.now()
        db.commit()
        db.refresh(task)
    return task


def reset_processing_tasks():
    """
    应用重启时，智能处理中断的任务

    对于分组任务：
    1. 首先尝试使用状态追踪器检查是否有可恢复的任务
    2. 如果所有视频片段都已完成，则恢复任务并标记为完成
    3. 否则标记为失败
    """
    db = SessionLocal()
    recovered_tasks = []
    failed_tasks = []
    resume_tasks = []

    try:
        # 重置训练中的模型
        training_models = db.query(Model).filter(
            Model.train_status == 'training').all()
        for model in training_models:
            model.train_status = 'failed'
            model.error_reason = '应用重启，训练中断'
            model.updated_time = datetime.now()

        # 重置处理中的任务
        processing_tasks = db.query(Task).filter(
            Task.task_status == 'processing').all()
        for task in processing_tasks:
            task.task_status = 'failed'
            task.error_reason = '应用重启，合成中断'
            task.updated_time = datetime.now()

        # 智能处理分组任务
        processing_grouped_tasks = db.query(GroupedTask).filter(
            GroupedTask.status == 'processing').all()

        resume_tasks = []  # 需要续启的任务
        for task in processing_grouped_tasks:
            # 尝试智能恢复（检查是否已全部完成）
            recovered = _try_recover_grouped_task(db, task)
            if recovered:
                recovered_tasks.append(task.grouped_task_uuid)
            else:
                # 检查是否有部分进度可以续启
                has_checkpoint = _check_task_has_checkpoint(task.grouped_task_uuid)
                if has_checkpoint:
                    # 有断点，标记为pending状态以便自动续启
                    task.status = 'pending'
                    task.error_reason = None  # 清除错误信息
                    task.updated_time = datetime.now()
                    resume_tasks.append(task.grouped_task_uuid)
                    logger.info(f"分组任务 {task.grouped_task_uuid} 有断点，将自动续启")
                else:
                    task.status = 'failed'
                    task.error_reason = '应用重启，合成中断'
                    task.updated_time = datetime.now()
                    failed_tasks.append(task.grouped_task_uuid)

        # 智能处理分组混剪
        processing_grouped_mix = db.query(GroupedMixVideo).filter(
            GroupedMixVideo.status == 'processing').all()
        resume_mix = []  # 需要续启的混剪
        for mix in processing_grouped_mix:
            # 检查是否有部分进度
            has_checkpoint = _check_mix_has_checkpoint(mix.grouped_mix_uuid)
            if has_checkpoint:
                mix.status = 'pending'
                mix.error_reason = None
                mix.updated_time = datetime.now()
                resume_mix.append(mix.grouped_mix_uuid)
                logger.info(f"分组混剪 {mix.grouped_mix_uuid} 有断点，将自动续启")
            else:
                mix.status = 'failed'
                mix.error_reason = '应用重启，合成中断'
                mix.updated_time = datetime.now()

        db.commit()

        logger.info(
            f"Reset {len(training_models)} training models, {len(processing_tasks)} processing tasks, "
            f"{len(failed_tasks)} grouped tasks failed, {len(recovered_tasks)} grouped tasks recovered, "
            f"{len(resume_tasks)} grouped tasks will resume, "
            f"and {len(processing_grouped_mix)} grouped mix videos ({len(resume_mix)} will resume)")

        if recovered_tasks:
            logger.info(f"恢复的分组任务: {recovered_tasks}")

    except Exception as e:
        logger.error(f"Error resetting processing tasks: {str(e)}")
        db.rollback()
    finally:
        db.close()

    # 返回恢复的任务列表和需要续启的任务列表
    return recovered_tasks + resume_tasks


def _check_task_has_checkpoint(task_uuid: str) -> bool:
    """
    检查分组任务是否有断点可以续启

    Args:
        task_uuid: 任务UUID

    Returns:
        是否有断点
    """
    import os
    try:
        from task_state_tracker import get_task_state_tracker
        state_tracker = get_task_state_tracker()

        task_state = state_tracker.get_task_state(task_uuid)
        if not task_state:
            return False

        segments = state_tracker.get_segments_state(task_uuid)
        if not segments:
            return False

        # 检查是否有任何已完成的片段
        for seg_idx, seg_state in segments.items():
            audio_path = seg_state.get('audio_path', '')
            video_path = seg_state.get('video_path', '')

            # 如果有音频或视频文件存在，说明有断点
            if audio_path and os.path.exists(audio_path):
                return True
            if video_path and os.path.exists(video_path):
                return True

        return False
    except Exception as e:
        logger.warning(f"检查任务断点失败 {task_uuid}: {e}")
        return False


def _check_mix_has_checkpoint(mix_uuid: str) -> bool:
    """
    检查分组混剪是否有断点可以续启

    Args:
        mix_uuid: 混剪UUID

    Returns:
        是否有断点
    """
    import os
    try:
        # 检查segment文件目录
        segment_dir = os.path.join("data", "grouped_mix", mix_uuid, "segments")
        if os.path.exists(segment_dir) and os.listdir(segment_dir):
            # 有segment文件说明素材拆分已完成
            logger.info(f"混剪 {mix_uuid} 发现segment断点: {segment_dir}")
            return True

        # 检查临时工作目录
        temp_dir = os.path.join("temp", "grouped_mix", mix_uuid)
        if os.path.exists(temp_dir):
            # 检查是否有素材背景视频
            bg_video = os.path.join(temp_dir, "output", "material_background.mp4")
            if os.path.exists(bg_video):
                logger.info(f"混剪 {mix_uuid} 发现素材背景断点: {bg_video}")
                return True

        return False
    except Exception as e:
        logger.warning(f"检查混剪断点失败 {mix_uuid}: {e}")
        return False


def _try_recover_grouped_task(db: Session, task: GroupedTask) -> bool:
    """
    尝试恢复分组任务

    检查视频文件是否存在，如果所有片段的视频都存在，则恢复任务

    Args:
        db: 数据库会话
        task: 分组任务

    Returns:
        是否成功恢复
    """
    import os
    import json

    task_uuid = task.grouped_task_uuid
    logger.info(f"尝试恢复分组任务: {task_uuid}")

    try:
        # 方法1：尝试使用状态追踪器检查
        try:
            from task_state_tracker import get_task_state_tracker
            state_tracker = get_task_state_tracker()

            task_state = state_tracker.get_task_state(task_uuid)
            if task_state:
                total_segments = task_state.get("total_segments", 0)
                segments = state_tracker.get_segments_state(task_uuid)

                if total_segments > 0 and len(segments) == total_segments:
                    # 检查所有片段的视频是否都已完成
                    all_done = True
                    video_paths = []

                    for i in range(total_segments):
                        segment = segments.get(i, {})
                        video_path = segment.get("video_path", "")

                        if segment.get("state") == "video_done" and video_path and os.path.exists(video_path):
                            video_paths.append(video_path)
                        else:
                            # 尝试检查默认路径
                            expected_path = f"./result/{task_uuid}_video_seg_{i}.mp4"
                            if os.path.exists(expected_path):
                                video_paths.append(expected_path)
                            else:
                                all_done = False
                                break

                    if all_done and len(video_paths) == total_segments:
                        # 所有视频都完成了，恢复任务
                        return _complete_recovered_task(db, task, video_paths, state_tracker)

        except Exception as e:
            logger.warning(f"状态追踪器检查失败: {e}")

        # 方法2：直接检查文件系统
        # 从任务内容推断片段数量
        content = task.content or ""
        lines = [l.strip() for l in content.split('\n') if l.strip()]
        estimated_segments = len(lines) if lines else task.digital_human_count

        video_paths = []
        for i in range(estimated_segments):
            expected_path = f"./result/{task_uuid}_video_seg_{i}.mp4"
            if os.path.exists(expected_path):
                video_paths.append(expected_path)
            else:
                break

        # 如果找到了所有预期的视频文件
        if len(video_paths) > 0 and len(video_paths) == estimated_segments:
            return _complete_recovered_task(db, task, video_paths)

        logger.info(f"分组任务 {task_uuid} 无法恢复，找到 {len(video_paths)}/{estimated_segments} 个视频片段")
        return False

    except Exception as e:
        logger.error(f"恢复分组任务 {task_uuid} 时发生错误: {e}")
        return False


def _complete_recovered_task(db: Session, task: GroupedTask, video_paths: list, state_tracker=None) -> bool:
    """
    完成恢复的任务

    Args:
        db: 数据库会话
        task: 分组任务
        video_paths: 视频文件路径列表
        state_tracker: 状态追踪器（可选）

    Returns:
        是否成功完成
    """
    import os
    import json
    import subprocess
    from datetime import datetime

    task_uuid = task.grouped_task_uuid

    try:
        # 合并视频
        output_dir = f"data/grouped_tasks/{task_uuid}"
        os.makedirs(output_dir, exist_ok=True)

        video_list_file = os.path.join(output_dir, "video_list.txt")
        final_video_path = os.path.join(output_dir, f"{task_uuid}_final.mp4")

        # 如果最终视频已存在，直接使用
        if not os.path.exists(final_video_path):
            # 创建视频列表文件
            with open(video_list_file, 'w', encoding='utf-8') as f:
                for video_path in video_paths:
                    abs_path = os.path.abspath(video_path)
                    f.write(f"file '{abs_path}'\n")

            # 使用ffmpeg合并视频
            cmd = [
                'ffmpeg', '-y', '-f', 'concat', '-safe', '0',
                '-i', video_list_file,
                '-c', 'copy',
                final_video_path
            ]

            logger.info(f"恢复任务 {task_uuid}，合并视频...")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

            # 清理临时文件
            try:
                if os.path.exists(video_list_file):
                    os.remove(video_list_file)
            except:
                pass

            if not os.path.exists(final_video_path):
                logger.error(f"恢复任务 {task_uuid} 视频合并失败")
                return False

        # 更新任务状态
        task.status = 'completed'
        task.download_url = f"/api/grouped_tasks/{task_uuid}/download"
        task.error_reason = None
        task.updated_time = datetime.now()

        # 更新扩展JSON
        ext_json = {
            'recovered': True,
            'recovered_at': datetime.now().isoformat(),
            'video_paths': video_paths,
            'final_video_path': final_video_path,
            'total_segments': len(video_paths)
        }
        task.ext_json = json.dumps(ext_json, ensure_ascii=False)

        # 更新状态追踪器
        if state_tracker:
            try:
                state_tracker.mark_task_completed(task_uuid, final_video_path)
            except:
                pass

        logger.info(f"分组任务 {task_uuid} 恢复成功，最终视频: {final_video_path}")
        return True

    except Exception as e:
        logger.error(f"完成恢复任务 {task_uuid} 时发生错误: {e}")
        return False


# Group related functions
def get_groups_by_user(db: Session, user_id: int, category: str = None, skip: int = 0, limit: int = 100) -> List[Group]:
    """获取用户的分组列表"""
    query = db.query(Group).filter(Group.user_id == user_id)
    if category:
        query = query.filter(Group.category == category)
    return query.order_by(Group.created_time.desc()).offset(skip).limit(limit).all()


def get_all_groups(db: Session, category: str = None, skip: int = 0, limit: int = 100) -> List[Group]:
    """获取所有分组列表（管理员用）"""
    query = db.query(Group).join(Group.owner)
    if category:
        query = query.filter(Group.category == category)
    return query.order_by(Group.created_time.desc()).offset(skip).limit(limit).all()


def get_groups_count_by_user(db: Session, user_id: int, category: str = None) -> int:
    """获取用户分组总数"""
    query = db.query(func.count(Group.id)).filter(Group.user_id == user_id)
    if category:
        query = query.filter(Group.category == category)
    return query.scalar()


def get_all_groups_count(db: Session, category: str = None) -> int:
    """获取所有分组总数"""
    query = db.query(func.count(Group.id))
    if category:
        query = query.filter(Group.category == category)
    return query.scalar()


def create_group(db: Session, user_id: int, name: str, category: str) -> Group:
    """创建分组"""
    # 检查同一用户下是否已存在相同名称的分组
    existing_group = db.query(Group).filter(
        Group.user_id == user_id,
        Group.name == name
    ).first()
    
    if existing_group:
        raise ValueError(f"分组名称 '{name}' 已存在，请使用其他名称")
    
    group = Group(
        user_id=user_id,
        name=name,
        category=category
    )
    db.add(group)
    db.commit()
    db.refresh(group)
    return group


def get_or_create_group(db: Session, user_id: int, name: str, category: str) -> tuple:
    """获取或创建分组，返回 (group, created) 元组"""
    # 检查同一用户下是否已存在相同名称的分组
    existing_group = db.query(Group).filter(
        Group.user_id == user_id,
        Group.name == name
    ).first()

    if existing_group:
        return existing_group, False  # 返回现有分组，created=False

    # 创建新分组
    group = Group(
        user_id=user_id,
        name=name,
        category=category
    )
    db.add(group)
    db.commit()
    db.refresh(group)
    return group, True  # 返回新分组，created=True


def get_group_by_uuid(db: Session, group_uuid: str) -> Optional[Group]:
    """根据UUID获取分组"""
    return db.query(Group).filter(Group.group_uuid == group_uuid).first()


def update_group(db: Session, group_uuid: str, name: str = None) -> Optional[Group]:
    """更新分组"""
    group = db.query(Group).filter(Group.group_uuid == group_uuid).first()
    if group:
        if name is not None:
            # 检查同一用户下是否已存在相同名称的分组（排除当前分组）
            existing_group = db.query(Group).filter(
                Group.user_id == group.user_id,
                Group.name == name,
                Group.group_uuid != group_uuid
            ).first()
            
            if existing_group:
                raise ValueError(f"分组名称 '{name}' 已存在，请使用其他名称")
            
            group.name = name
        group.updated_time = datetime.now()
        db.commit()
        db.refresh(group)
    return group


def delete_group(db: Session, group_uuid: str) -> bool:
    """删除分组"""
    group = db.query(Group).filter(Group.group_uuid == group_uuid).first()
    if group:
        db.delete(group)
        db.commit()
        return True
    return False


# Grouped Digital Human related functions
def get_grouped_digital_humans_by_user(db: Session, user_id: int, group_uuid: str = None, skip: int = 0, limit: int = 100) -> List[GroupedDigitalHuman]:
    """获取用户的分组数字人列表"""
    query = db.query(GroupedDigitalHuman).filter(GroupedDigitalHuman.user_id == user_id)
    if group_uuid:
        query = query.filter(GroupedDigitalHuman.group_uuid == group_uuid)
    return query.order_by(GroupedDigitalHuman.order_index).offset(skip).limit(limit).all()


def get_all_grouped_digital_humans(db: Session, group_uuid: str = None, skip: int = 0, limit: int = 100) -> List[GroupedDigitalHuman]:
    """获取所有分组数字人列表（管理员用）"""
    query = db.query(GroupedDigitalHuman).join(GroupedDigitalHuman.owner)
    if group_uuid:
        query = query.filter(GroupedDigitalHuman.group_uuid == group_uuid)
    return query.order_by(GroupedDigitalHuman.order_index).offset(skip).limit(limit).all()


def get_grouped_digital_humans_count_by_user(db: Session, user_id: int, group_uuid: str = None) -> int:
    """获取用户分组数字人总数"""
    query = db.query(func.count(GroupedDigitalHuman.id)).filter(GroupedDigitalHuman.user_id == user_id)
    if group_uuid:
        query = query.filter(GroupedDigitalHuman.group_uuid == group_uuid)
    return query.scalar()


def get_all_grouped_digital_humans_count(db: Session, group_uuid: str = None) -> int:
    """获取所有分组数字人总数"""
    query = db.query(func.count(GroupedDigitalHuman.id))
    if group_uuid:
        query = query.filter(GroupedDigitalHuman.group_uuid == group_uuid)
    return query.scalar()


def create_grouped_digital_human(db: Session, user_id: int, name: str, group_uuid: str, video_model_uuid: str) -> GroupedDigitalHuman:
    """创建分组数字人"""
    # 获取当前分组中最大的顺序
    max_order = db.query(func.max(GroupedDigitalHuman.order_index)).filter(
        GroupedDigitalHuman.group_uuid == group_uuid).scalar() or 0
    
    grouped_human = GroupedDigitalHuman(
        user_id=user_id,
        name=name,
        group_uuid=group_uuid,
        video_model_uuid=video_model_uuid,
        order_index=max_order + 1
    )
    db.add(grouped_human)
    db.commit()
    db.refresh(grouped_human)
    return grouped_human


def get_grouped_digital_human_by_uuid(db: Session, grouped_human_uuid: str) -> Optional[GroupedDigitalHuman]:
    """根据UUID获取分组数字人"""
    return db.query(GroupedDigitalHuman).filter(GroupedDigitalHuman.grouped_human_uuid == grouped_human_uuid).first()


def update_grouped_digital_human_order(db: Session, grouped_human_uuid: str, new_order: int) -> bool:
    """更新分组数字人顺序"""
    human = db.query(GroupedDigitalHuman).filter(GroupedDigitalHuman.grouped_human_uuid == grouped_human_uuid).first()
    if human:
        old_order = human.order_index
        human.order_index = new_order
        human.updated_time = datetime.now()
        
        # 调整其他数字人的顺序
        if old_order < new_order:
            # 向下移动，中间的数字人顺序减1
            db.query(GroupedDigitalHuman).filter(
                GroupedDigitalHuman.group_uuid == human.group_uuid,
                GroupedDigitalHuman.order_index > old_order,
                GroupedDigitalHuman.order_index <= new_order,
                GroupedDigitalHuman.id != human.id
            ).update({'order_index': GroupedDigitalHuman.order_index - 1})
        else:
            # 向上移动，中间的数字人顺序加1
            db.query(GroupedDigitalHuman).filter(
                GroupedDigitalHuman.group_uuid == human.group_uuid,
                GroupedDigitalHuman.order_index >= new_order,
                GroupedDigitalHuman.order_index < old_order,
                GroupedDigitalHuman.id != human.id
            ).update({'order_index': GroupedDigitalHuman.order_index + 1})
        
        db.commit()
        return True
    return False


def delete_grouped_digital_human(db: Session, grouped_human_uuid: str) -> bool:
    """删除分组数字人"""
    human = db.query(GroupedDigitalHuman).filter(GroupedDigitalHuman.grouped_human_uuid == grouped_human_uuid).first()
    if human:
        # 删除后，更新同组其他数字人的顺序
        db.query(GroupedDigitalHuman).filter(
            GroupedDigitalHuman.group_uuid == human.group_uuid,
            GroupedDigitalHuman.order_index > human.order_index
        ).update({'order_index': GroupedDigitalHuman.order_index - 1})
        
        db.delete(human)
        db.commit()
        return True
    return False


# Grouped Task related functions
def get_grouped_tasks_by_user(db: Session, user_id: int, group_uuid: str = None, skip: int = 0, limit: int = 100) -> List[GroupedTask]:
    """获取用户的分组任务列表"""
    query = db.query(GroupedTask).filter(GroupedTask.user_id == user_id)
    if group_uuid:
        query = query.filter(GroupedTask.group_uuid == group_uuid)
    return query.order_by(GroupedTask.created_time.desc()).offset(skip).limit(limit).all()


def get_all_grouped_tasks(db: Session, group_uuid: str = None, skip: int = 0, limit: int = 100) -> List[GroupedTask]:
    """获取所有分组任务列表（管理员用）"""
    query = db.query(GroupedTask).join(GroupedTask.owner)
    if group_uuid:
        query = query.filter(GroupedTask.group_uuid == group_uuid)
    return query.order_by(GroupedTask.created_time.desc()).offset(skip).limit(limit).all()


def get_grouped_tasks_count_by_user(db: Session, user_id: int, group_uuid: str = None) -> int:
    """获取用户分组任务总数"""
    query = db.query(func.count(GroupedTask.id)).filter(GroupedTask.user_id == user_id)
    if group_uuid:
        query = query.filter(GroupedTask.group_uuid == group_uuid)
    return query.scalar()


def get_all_grouped_tasks_count(db: Session, group_uuid: str = None) -> int:
    """获取所有分组任务总数"""
    query = db.query(func.count(GroupedTask.id))
    if group_uuid:
        query = query.filter(GroupedTask.group_uuid == group_uuid)
    return query.scalar()


def create_grouped_task(db: Session, user_id: int, name: str, group_uuid: str = None, model_uuid: str = None,
                        content: str = None, digital_human_count: int = 1, digital_human_order: str = 'sequential',
                        custom_order: str = None,
                        cover_enabled: str = 'false', cover_title: str = None,
                        cover_position: str = 'center', cover_duration: str = '2.0',
                        bgm_enabled: str = 'true', bgm_path: str = None,
                        bgm_volume: str = '0.20', bgm_fade_in: str = '1.5',
                        bgm_fade_out: str = '2.5', bgm_smart_duck: str = 'false',
                        digital_human_folder_path: str = None) -> GroupedTask:
    """创建分组任务"""
    # 规范化空字符串为 None，避免违反外键约束
    if isinstance(model_uuid, str) and model_uuid.strip() == "":
        model_uuid = None
    if isinstance(group_uuid, str) and group_uuid.strip() == "":
        group_uuid = None
    task = GroupedTask(
        user_id=user_id,
        name=name,
        group_uuid=group_uuid,
        digital_human_folder_path=digital_human_folder_path,
        model_uuid=model_uuid,
        content=content,
        digital_human_count=digital_human_count,
        digital_human_order=digital_human_order,
        custom_order=custom_order,
        cover_enabled=cover_enabled,
        cover_title=cover_title,
        cover_position=cover_position,
        cover_duration=cover_duration,
        bgm_enabled=bgm_enabled,
        bgm_path=bgm_path,
        bgm_volume=bgm_volume,
        bgm_fade_in=bgm_fade_in,
        bgm_fade_out=bgm_fade_out,
        bgm_smart_duck=bgm_smart_duck
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def get_grouped_task_by_uuid(db: Session, grouped_task_uuid: str) -> Optional[GroupedTask]:
    """根据UUID获取分组任务"""
    return db.query(GroupedTask).filter(GroupedTask.grouped_task_uuid == grouped_task_uuid).first()


def update_grouped_task_status(db: Session, grouped_task_uuid: str, status: str, 
                              download_url: str = None, error_reason: str = None, 
                              ext_json: str = None) -> Optional[GroupedTask]:
    """更新分组任务状态"""
    task = db.query(GroupedTask).filter(GroupedTask.grouped_task_uuid == grouped_task_uuid).first()
    if task:
        task.status = status
        if download_url is not None:
            task.download_url = download_url
        if error_reason is not None:
            task.error_reason = error_reason
        if ext_json is not None:
            task.ext_json = ext_json
        task.updated_time = datetime.now()
        db.commit()
        db.refresh(task)
    return task


def update_grouped_task(db: Session, grouped_task_uuid: str, name: str = None,
                       group_uuid: str = None, model_uuid: str = None,
                       content: str = None, digital_human_count: int = None,
                       digital_human_order: str = None, custom_order: str = None,
                       cover_enabled: str = None, cover_title: str = None,
                       cover_position: str = None, cover_duration: str = None,
                       bgm_enabled: str = None, bgm_path: str = None,
                       bgm_volume: str = None, bgm_fade_in: str = None,
                       bgm_fade_out: str = None, bgm_smart_duck: str = None,
                       digital_human_folder_path: str = '_NOT_SET_') -> Optional[GroupedTask]:
    """更新分组任务"""
    task = db.query(GroupedTask).filter(GroupedTask.grouped_task_uuid == grouped_task_uuid).first()
    if task:
        if name is not None:
            task.name = name
        if group_uuid is not None:
            task.group_uuid = group_uuid if group_uuid.strip() else None
        if digital_human_folder_path != '_NOT_SET_':
            task.digital_human_folder_path = digital_human_folder_path
        if model_uuid is not None:
            # 允许通过空字符串清空模型
            if isinstance(model_uuid, str) and model_uuid.strip() == "":
                model_uuid = None
            task.model_uuid = model_uuid
        if content is not None:
            task.content = content
        if digital_human_count is not None:
            task.digital_human_count = digital_human_count
        if digital_human_order is not None:
            task.digital_human_order = digital_human_order
        if custom_order is not None:
            task.custom_order = custom_order
        # 封面配置
        if cover_enabled is not None:
            task.cover_enabled = cover_enabled
        if cover_title is not None:
            task.cover_title = cover_title if cover_title.strip() else None
        if cover_position is not None:
            task.cover_position = cover_position
        if cover_duration is not None:
            task.cover_duration = cover_duration
        # BGM配置
        if bgm_enabled is not None:
            task.bgm_enabled = bgm_enabled
        if bgm_path is not None:
            task.bgm_path = bgm_path if bgm_path.strip() else None
        if bgm_volume is not None:
            task.bgm_volume = bgm_volume
        if bgm_fade_in is not None:
            task.bgm_fade_in = bgm_fade_in
        if bgm_fade_out is not None:
            task.bgm_fade_out = bgm_fade_out
        if bgm_smart_duck is not None:
            task.bgm_smart_duck = bgm_smart_duck
        task.updated_time = datetime.now()
        db.commit()
        db.refresh(task)
    return task


def delete_grouped_task(db: Session, grouped_task_uuid: str) -> bool:
    """删除分组任务及其关联的混剪视频记录"""
    task = db.query(GroupedTask).filter(GroupedTask.grouped_task_uuid == grouped_task_uuid).first()
    if task:
        # 1. 先获取所有关联的 GroupedMixVideo UUID
        mix_videos = db.query(GroupedMixVideo).filter(
            GroupedMixVideo.grouped_task_uuid == grouped_task_uuid
        ).all()
        mix_uuids = [v.grouped_mix_uuid for v in mix_videos]

        # 2. 删除关联的 GroupedMixKaipaiTask 记录（它有外键指向 grouped_mix_videos）
        if mix_uuids:
            db.query(GroupedMixKaipaiTask).filter(
                GroupedMixKaipaiTask.grouped_mix_uuid.in_(mix_uuids)
            ).delete(synchronize_session=False)

        # 3. 删除关联的 GroupedMixVideo 记录（因为有外键约束且不允许为NULL）
        db.query(GroupedMixVideo).filter(
            GroupedMixVideo.grouped_task_uuid == grouped_task_uuid
        ).delete(synchronize_session=False)

        # 4. 删除任务本身
        db.delete(task)
        db.commit()
        return True
    return False


# Grouped Material related functions
def get_grouped_materials_by_user(db: Session, user_id: int, group_uuid: str = None, skip: int = 0, limit: int = 100) -> List[GroupedMaterial]:
    """获取用户的分组素材列表"""
    query = db.query(GroupedMaterial).filter(GroupedMaterial.user_id == user_id)
    if group_uuid:
        query = query.filter(GroupedMaterial.group_uuid == group_uuid)
    return query.order_by(GroupedMaterial.order_index).offset(skip).limit(limit).all()


def get_all_grouped_materials(db: Session, group_uuid: str = None, skip: int = 0, limit: int = 100) -> List[GroupedMaterial]:
    """获取所有分组素材列表（管理员用）"""
    query = db.query(GroupedMaterial).join(GroupedMaterial.owner)
    if group_uuid:
        query = query.filter(GroupedMaterial.group_uuid == group_uuid)
    return query.order_by(GroupedMaterial.order_index).offset(skip).limit(limit).all()


def get_grouped_materials_count_by_user(db: Session, user_id: int, group_uuid: str = None) -> int:
    """获取用户分组素材总数"""
    query = db.query(func.count(GroupedMaterial.id)).filter(GroupedMaterial.user_id == user_id)
    if group_uuid:
        query = query.filter(GroupedMaterial.group_uuid == group_uuid)
    return query.scalar()


def get_all_grouped_materials_count(db: Session, group_uuid: str = None) -> int:
    """获取所有分组素材总数"""
    query = db.query(func.count(GroupedMaterial.id))
    if group_uuid:
        query = query.filter(GroupedMaterial.group_uuid == group_uuid)
    return query.scalar()


def create_grouped_material(db: Session, user_id: int, name: str, group_uuid: str, material_uuid: str) -> GroupedMaterial:
    """创建分组素材"""
    # 获取当前分组中最大的顺序
    max_order = db.query(func.max(GroupedMaterial.order_index)).filter(
        GroupedMaterial.group_uuid == group_uuid).scalar() or 0
    
    grouped_material = GroupedMaterial(
        user_id=user_id,
        name=name,
        group_uuid=group_uuid,
        material_uuid=material_uuid,
        order_index=max_order + 1
    )
    db.add(grouped_material)
    db.commit()
    db.refresh(grouped_material)
    return grouped_material


def get_grouped_material_by_uuid(db: Session, grouped_material_uuid: str) -> Optional[GroupedMaterial]:
    """根据UUID获取分组素材"""
    return db.query(GroupedMaterial).filter(GroupedMaterial.grouped_material_uuid == grouped_material_uuid).first()


def update_grouped_material(db: Session, grouped_material_uuid: str, name: str = None, new_order: int = None) -> bool:
    """更新分组素材"""
    material = db.query(GroupedMaterial).filter(GroupedMaterial.grouped_material_uuid == grouped_material_uuid).first()
    if material:
        # 更新名称
        if name is not None:
            material.name = name
        
        # 更新顺序
        if new_order is not None:
            old_order = material.order_index
            material.order_index = new_order
            
            # 调整其他素材的顺序
            if old_order < new_order:
                # 向下移动，中间的素材顺序减1
                db.query(GroupedMaterial).filter(
                    GroupedMaterial.group_uuid == material.group_uuid,
                    GroupedMaterial.order_index > old_order,
                    GroupedMaterial.order_index <= new_order,
                    GroupedMaterial.id != material.id
                ).update({'order_index': GroupedMaterial.order_index - 1})
            else:
                # 向上移动，中间的素材顺序加1
                db.query(GroupedMaterial).filter(
                    GroupedMaterial.group_uuid == material.group_uuid,
                    GroupedMaterial.order_index >= new_order,
                    GroupedMaterial.order_index < old_order,
                    GroupedMaterial.id != material.id
                ).update({'order_index': GroupedMaterial.order_index + 1})
        
        material.updated_time = datetime.now()
        db.commit()
        return True
    return False


def delete_grouped_material(db: Session, grouped_material_uuid: str) -> bool:
    """删除分组素材"""
    material = db.query(GroupedMaterial).filter(GroupedMaterial.grouped_material_uuid == grouped_material_uuid).first()
    if material:
        # 删除后，更新同组其他素材的顺序
        db.query(GroupedMaterial).filter(
            GroupedMaterial.group_uuid == material.group_uuid,
            GroupedMaterial.order_index > material.order_index
        ).update({'order_index': GroupedMaterial.order_index - 1})
        
        db.delete(material)
        db.commit()
        return True
    return False


# Grouped Mix Video related functions
def get_grouped_mix_videos_by_user(db: Session, user_id: int, skip: int = 0, limit: int = 100) -> List[GroupedMixVideo]:
    """获取用户的分组混剪列表"""
    return db.query(GroupedMixVideo).filter(GroupedMixVideo.user_id == user_id).order_by(GroupedMixVideo.created_time.desc()).offset(skip).limit(limit).all()


def get_all_grouped_mix_videos(db: Session, skip: int = 0, limit: int = 100) -> List[GroupedMixVideo]:
    """获取所有分组混剪列表（管理员用）"""
    return db.query(GroupedMixVideo).join(GroupedMixVideo.owner).order_by(GroupedMixVideo.created_time.desc()).offset(skip).limit(limit).all()


def get_grouped_mix_videos_count_by_user(db: Session, user_id: int) -> int:
    """获取用户分组混剪总数"""
    return db.query(GroupedMixVideo).filter(GroupedMixVideo.user_id == user_id).count()


def get_all_grouped_mix_videos_count(db: Session) -> int:
    """获取所有分组混剪总数"""
    return db.query(GroupedMixVideo).count()


def create_grouped_mix_video(db: Session, user_id: int, name: str, grouped_task_uuid: str = None,
                           material_group_uuid: str = None, material_order: str = 'sequential',
                           custom_material_order: str = None, material_ratio: str = '0.5',
                           wanggan_template: str = None, use_kaipai: str = 'false',
                           kaipai_recipe_id: str = None,
                           material_folder_path: str = None,
                           digital_human_folder_path: str = None,
                           bgm_enabled: str = 'true', bgm_path: str = None,
                           bgm_volume: str = '0.20', bgm_fade_in: str = '1.5',
                           bgm_fade_out: str = '2.5', bgm_smart_duck: str = 'false',
                           cover_enabled: str = 'false', cover_title: str = None,
                           cover_position: str = 'center', cover_duration: str = '2.0',
                           # 转场参数
                           transition_enabled: str = 'false', transition_type: str = 'fade',
                           transition_duration: str = '0.5',
                           digital_material_transition: str = 'true',
                           material_material_transition: str = 'true',
                           # 特效参数
                           effects_enabled: str = 'false', effects_density: str = 'medium',
                           effects_random_seed: str = None, effects_config_json: str = None,
                           # 镜头裂纹特效参数
                           camera_hit_enabled: str = 'false', camera_hit_intensity: str = 'high',
                           render_quality: str = 'high',
                           # 【新增】智能触发和氛围滤镜参数
                           trigger_mode: str = 'random', atmosphere_filter: str = None,
                           # 【新增】字幕特效参数
                           subtitle_effect_enabled: str = 'false', subtitle_effect_type: str = 'outline') -> GroupedMixVideo:
    """创建分组混剪

    Args:
        material_group_uuid: 素材分组UUID（已废弃，保留兼容性）
        material_folder_path: 本地素材文件夹路径（新增，推荐使用）
        bgm_enabled: 是否启用BGM ('true'/'false')
        bgm_path: BGM文件路径，None则随机选择
        bgm_volume: BGM音量(0-1)
        bgm_fade_in: 淡入时长(秒)
        bgm_fade_out: 淡出时长(秒)
        bgm_smart_duck: 是否启用智能闪避 ('true'/'false')
        cover_enabled: 是否启用视频封面 ('true'/'false')
        cover_title: 封面标题文字
        cover_position: 标题位置 ('top'/'center'/'bottom')
        cover_duration: 封面持续时间(秒)
        transition_enabled: 是否启用转场 ('true'/'false')
        transition_type: 转场类型 (fade/dissolve/wipe等)
        transition_duration: 转场时长(秒)
        digital_material_transition: 数字人↔素材边界是否转场 ('true'/'false')
        material_material_transition: 素材↔素材边界是否转场 ('true'/'false')
        effects_enabled: 是否启用特效 ('true'/'false')
        effects_density: 特效密度 (low/medium/high)
        effects_random_seed: 随机种子
        effects_config_json: 自定义特效配置JSON
        camera_hit_enabled: 是否启用镜头裂纹特效 ('true'/'false')
        camera_hit_intensity: 镜头裂纹强度 (low/medium/high)
        render_quality: 渲染质量 (fast/balanced/high/ultra)
        trigger_mode: 特效触发模式 (random/smart) - smart为抖音黄金结构模式
        atmosphere_filter: 氛围滤镜 (teal_orange/cyberpunk/warm_tone/cool_tone/soft_glow/hdr_sharpen)
        subtitle_effect_enabled: 是否启用字幕特效 ('true'/'false')
        subtitle_effect_type: 字幕特效类型 (static/outline/pop_in/shake/energy/fade/stretch/typewriter/slide_in/karaoke/wave/rainbow/energy_pulse)
    """
    mix_video = GroupedMixVideo(
        user_id=user_id,
        name=name,
        grouped_task_uuid=grouped_task_uuid,
        digital_human_folder_path=digital_human_folder_path,
        material_group_uuid=material_group_uuid,
        material_folder_path=material_folder_path,
        material_order=material_order,
        custom_material_order=custom_material_order,
        material_ratio=material_ratio,
        wanggan_template=wanggan_template,
        use_kaipai=use_kaipai,
        kaipai_recipe_id=kaipai_recipe_id,
        bgm_enabled=bgm_enabled,
        bgm_path=bgm_path,
        bgm_volume=bgm_volume,
        bgm_fade_in=bgm_fade_in,
        bgm_fade_out=bgm_fade_out,
        bgm_smart_duck=bgm_smart_duck,
        cover_enabled=cover_enabled,
        cover_title=cover_title,
        cover_position=cover_position,
        cover_duration=cover_duration,
        # 转场参数
        transition_enabled=transition_enabled,
        transition_type=transition_type,
        transition_duration=transition_duration,
        digital_material_transition=digital_material_transition,
        material_material_transition=material_material_transition,
        # 特效参数
        effects_enabled=effects_enabled,
        effects_density=effects_density,
        effects_random_seed=effects_random_seed,
        effects_config_json=effects_config_json,
        # 镜头裂纹特效参数
        camera_hit_enabled=camera_hit_enabled,
        camera_hit_intensity=camera_hit_intensity,
        render_quality=render_quality,
        # 【新增】智能触发和氛围滤镜
        trigger_mode=trigger_mode,
        atmosphere_filter=atmosphere_filter,
        # 【新增】字幕特效
        subtitle_effect_enabled=subtitle_effect_enabled,
        subtitle_effect_type=subtitle_effect_type
    )
    db.add(mix_video)
    db.commit()
    db.refresh(mix_video)
    return mix_video


def get_grouped_mix_video_by_uuid(db: Session, grouped_mix_uuid: str) -> Optional[GroupedMixVideo]:
    """根据UUID获取分组混剪"""
    return db.query(GroupedMixVideo).filter(GroupedMixVideo.grouped_mix_uuid == grouped_mix_uuid).first()


def update_grouped_mix_video_status(db: Session, grouped_mix_uuid: str, status: str, 
                                   output_file_path: str = None, error_reason: str = None) -> Optional[GroupedMixVideo]:
    """更新分组混剪状态"""
    mix_video = db.query(GroupedMixVideo).filter(GroupedMixVideo.grouped_mix_uuid == grouped_mix_uuid).first()
    if mix_video:
        mix_video.status = status
        if output_file_path is not None:
            mix_video.output_file_path = output_file_path
        if error_reason is not None:
            mix_video.error_reason = error_reason
        elif status == 'completed':
            mix_video.error_reason = None
        mix_video.updated_time = datetime.now()
        db.commit()
        db.refresh(mix_video)
    return mix_video


def get_grouped_mix_videos_by_task(db: Session, grouped_task_uuid: str) -> List[GroupedMixVideo]:
    """根据分组任务UUID获取所有关联的分组混剪"""
    return db.query(GroupedMixVideo).filter(
        GroupedMixVideo.grouped_task_uuid == grouped_task_uuid
    ).all()


def get_pending_mix_videos_by_task(db: Session, grouped_task_uuid: str) -> List[GroupedMixVideo]:
    """获取分组任务关联的待处理混剪（new或failed状态）"""
    return db.query(GroupedMixVideo).filter(
        GroupedMixVideo.grouped_task_uuid == grouped_task_uuid,
        GroupedMixVideo.status.in_(['new', 'failed'])
    ).all()


def update_grouped_mix_video(db: Session, grouped_mix_uuid: str,
                            name: str = None,
                            grouped_task_uuid: str = None,
                            material_group_uuid: str = None,
                            material_folder_path: str = None,
                            material_order: str = None,
                            custom_material_order: str = None,
                            material_ratio: str = None,
                            wanggan_template: str = None,
                            use_kaipai: str = None,
                            kaipai_recipe_id: str = None,
                            bgm_enabled: str = None,
                            bgm_path: str = None,
                            bgm_volume: str = None,
                            bgm_fade_in: str = None,
                            bgm_fade_out: str = None,
                            bgm_smart_duck: str = None,
                            cover_enabled: str = None,
                            cover_title: str = None,
                            cover_position: str = None,
                            cover_duration: str = None,
                            # 转场参数
                            transition_enabled: str = None,
                            transition_type: str = None,
                            transition_duration: str = None,
                            digital_material_transition: str = None,
                            material_material_transition: str = None,
                            # 特效参数
                            effects_enabled: str = None,
                            effects_density: str = None,
                            effects_random_seed: str = None,
                            effects_config_json: str = None,
                            # 镜头裂纹特效参数
                            camera_hit_enabled: str = None,
                            camera_hit_intensity: str = None,
                            render_quality: str = None,
                            # 【新增】智能触发和氛围滤镜参数
                            trigger_mode: str = None,
                            atmosphere_filter: str = None,
                            # 【新增】字幕特效参数
                            subtitle_effect_enabled: str = None,
                            subtitle_effect_type: str = None) -> Optional[GroupedMixVideo]:
    """更新分组混剪信息"""
    mix_video = db.query(GroupedMixVideo).filter(GroupedMixVideo.grouped_mix_uuid == grouped_mix_uuid).first()
    if mix_video:
        if name is not None:
            mix_video.name = name
        if grouped_task_uuid is not None:
            mix_video.grouped_task_uuid = grouped_task_uuid
        if material_group_uuid is not None:
            mix_video.material_group_uuid = material_group_uuid
        if material_folder_path is not None:
            mix_video.material_folder_path = material_folder_path
        if material_order is not None:
            mix_video.material_order = material_order
        if custom_material_order is not None:
            mix_video.custom_material_order = custom_material_order
        if material_ratio is not None:
            mix_video.material_ratio = material_ratio
        if wanggan_template is not None:
            mix_video.wanggan_template = wanggan_template
        if use_kaipai is not None:
            mix_video.use_kaipai = use_kaipai
        if kaipai_recipe_id is not None:
            mix_video.kaipai_recipe_id = kaipai_recipe_id
        # BGM相关字段
        if bgm_enabled is not None:
            mix_video.bgm_enabled = bgm_enabled
        if bgm_path is not None:
            mix_video.bgm_path = bgm_path
        if bgm_volume is not None:
            mix_video.bgm_volume = bgm_volume
        if bgm_fade_in is not None:
            mix_video.bgm_fade_in = bgm_fade_in
        if bgm_fade_out is not None:
            mix_video.bgm_fade_out = bgm_fade_out
        if bgm_smart_duck is not None:
            mix_video.bgm_smart_duck = bgm_smart_duck
        # 封面相关字段
        if cover_enabled is not None:
            mix_video.cover_enabled = cover_enabled
        if cover_title is not None:
            mix_video.cover_title = cover_title
        if cover_position is not None:
            mix_video.cover_position = cover_position
        if cover_duration is not None:
            mix_video.cover_duration = cover_duration
        # 转场相关字段
        if transition_enabled is not None:
            mix_video.transition_enabled = transition_enabled
        if transition_type is not None:
            mix_video.transition_type = transition_type
        if transition_duration is not None:
            mix_video.transition_duration = transition_duration
        if digital_material_transition is not None:
            mix_video.digital_material_transition = digital_material_transition
        if material_material_transition is not None:
            mix_video.material_material_transition = material_material_transition
        # 特效相关字段
        if effects_enabled is not None:
            mix_video.effects_enabled = effects_enabled
        if effects_density is not None:
            mix_video.effects_density = effects_density
        if effects_random_seed is not None:
            mix_video.effects_random_seed = effects_random_seed
        if effects_config_json is not None:
            mix_video.effects_config_json = effects_config_json
        # 镜头裂纹特效相关字段
        if camera_hit_enabled is not None:
            mix_video.camera_hit_enabled = camera_hit_enabled
        if camera_hit_intensity is not None:
            mix_video.camera_hit_intensity = camera_hit_intensity
        if render_quality is not None:
            mix_video.render_quality = render_quality
        # 【新增】智能触发和氛围滤镜相关字段
        if trigger_mode is not None:
            mix_video.trigger_mode = trigger_mode
        if atmosphere_filter is not None:
            mix_video.atmosphere_filter = atmosphere_filter
        # 【新增】字幕特效相关字段
        if subtitle_effect_enabled is not None:
            mix_video.subtitle_effect_enabled = subtitle_effect_enabled
        if subtitle_effect_type is not None:
            mix_video.subtitle_effect_type = subtitle_effect_type
        mix_video.updated_time = datetime.now()
        db.commit()
        db.refresh(mix_video)
    return mix_video


def delete_grouped_mix_video(db: Session, grouped_mix_uuid: str) -> bool:
    """删除分组混剪"""
    mix_video = db.query(GroupedMixVideo).filter(GroupedMixVideo.grouped_mix_uuid == grouped_mix_uuid).first()
    if mix_video:
        # 删除成品文件
        if mix_video.output_file_path and os.path.exists(mix_video.output_file_path):
            try:
                os.remove(mix_video.output_file_path)
            except Exception as e:
                logger.warning(f"删除分组混剪文件失败: {e}")
        
        db.delete(mix_video)
        db.commit()
        return True
    return False


# Wanggan Template related functions
def get_wanggan_templates_by_user(db: Session, user_id: int, skip: int = 0, limit: int = 100, search: str = None) -> List[WangganTemplate]:
    """获取用户的网感模板列表"""
    query = db.query(WangganTemplate).filter(WangganTemplate.user_id == user_id)
    if search:
        query = query.filter(WangganTemplate.name.like(f"%{search}%"))
    return query.order_by(WangganTemplate.created_time.desc()).offset(skip).limit(limit).all()


def get_all_wanggan_templates(db: Session, skip: int = 0, limit: int = 100, search: str = None) -> List[WangganTemplate]:
    """获取所有网感模板列表（管理员用）"""
    query = db.query(WangganTemplate).join(WangganTemplate.owner)
    if search:
        query = query.filter(WangganTemplate.name.like(f"%{search}%"))
    return query.order_by(WangganTemplate.created_time.desc()).offset(skip).limit(limit).all()


def get_wanggan_templates_count_by_user(db: Session, user_id: int, search: str = None) -> int:
    """获取用户网感模板总数"""
    query = db.query(func.count(WangganTemplate.id)).filter(WangganTemplate.user_id == user_id)
    if search:
        query = query.filter(WangganTemplate.name.like(f"%{search}%"))
    return query.scalar()


def get_all_wanggan_templates_count(db: Session, search: str = None) -> int:
    """获取所有网感模板总数"""
    query = db.query(func.count(WangganTemplate.id))
    if search:
        query = query.filter(WangganTemplate.name.like(f"%{search}%"))
    return query.scalar()


def create_wanggan_template(db: Session, user_id: int, name: str, description: str = None, 
                          token_cost: str = '1.0', config: str = None, is_active: str = 'true') -> WangganTemplate:
    """创建网感模板"""
    template = WangganTemplate(
        user_id=user_id,
        name=name,
        description=description,
        token_cost=token_cost,
        config=config,
        is_active=is_active
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return template


def get_wanggan_template_by_id(db: Session, template_id: int) -> Optional[WangganTemplate]:
    """根据ID获取网感模板"""
    return db.query(WangganTemplate).filter(WangganTemplate.id == template_id).first()


def update_wanggan_template(db: Session, template_id: int, name: str = None, description: str = None,
                         token_cost: str = None, config: str = None, is_active: str = None) -> Optional[WangganTemplate]:
    """更新网感模板"""
    template = db.query(WangganTemplate).filter(WangganTemplate.id == template_id).first()
    if template:
        if name is not None:
            template.name = name
        if description is not None:
            template.description = description
        if token_cost is not None:
            template.token_cost = token_cost
        if config is not None:
            template.config = config
        if is_active is not None:
            template.is_active = is_active
        template.updated_time = datetime.now()
        db.commit()
        db.refresh(template)
    return template


def delete_wanggan_template(db: Session, template_id: int) -> bool:
    """删除网感模板"""
    template = db.query(WangganTemplate).filter(WangganTemplate.id == template_id).first()
    if template:
        db.delete(template)
        db.commit()
        return True
    return False


def get_active_wanggan_templates(db: Session) -> List[WangganTemplate]:
    """获取所有启用的网感模板"""
    return db.query(WangganTemplate).filter(WangganTemplate.is_active == 'true').order_by(WangganTemplate.created_time.desc()).all()


# Kaipai Config related functions
def get_active_kaipai_config(db: Session) -> Optional[KaipaiConfig]:
    """获取激活的开拍配置"""
    return db.query(KaipaiConfig).filter(KaipaiConfig.is_active == 'true').first()


def get_all_kaipai_configs(db: Session) -> List[KaipaiConfig]:
    """获取所有开拍配置"""
    return db.query(KaipaiConfig).order_by(KaipaiConfig.created_time.desc()).all()


def create_kaipai_config(db: Session, access_token: str, mt_web_access_token: str, description: str = None) -> KaipaiConfig:
    """创建开拍配置"""
    # 停用所有现有配置
    db.query(KaipaiConfig).update({'is_active': 'false'})
    
    config = KaipaiConfig(
        access_token=access_token,
        mt_web_access_token=mt_web_access_token,
        description=description,
        is_active='true'
    )
    db.add(config)
    db.commit()
    db.refresh(config)
    return config


def update_kaipai_config(db: Session, config_id: int, access_token: str = None, 
                        mt_web_access_token: str = None, description: str = None, 
                        is_active: str = None) -> Optional[KaipaiConfig]:
    """更新开拍配置"""
    config = db.query(KaipaiConfig).filter(KaipaiConfig.id == config_id).first()
    if config:
        if access_token is not None:
            config.access_token = access_token
        if mt_web_access_token is not None:
            config.mt_web_access_token = mt_web_access_token
        if description is not None:
            config.description = description
        if is_active is not None:
            if is_active == 'true':
                # 停用所有其他配置
                db.query(KaipaiConfig).filter(KaipaiConfig.id != config_id).update({'is_active': 'false'})
            config.is_active = is_active
        config.updated_time = datetime.now()
        db.commit()
        db.refresh(config)
    return config


def delete_kaipai_config(db: Session, config_id: int) -> bool:
    """删除开拍配置"""
    config = db.query(KaipaiConfig).filter(KaipaiConfig.id == config_id).first()
    if config:
        db.delete(config)
        db.commit()
        return True
    return False


# Kaipai Recipe related functions
def get_kaipai_recipes(db: Session, skip: int = 0, limit: int = 100) -> List[KaipaiRecipe]:
    """获取开拍模板列表"""
    return db.query(KaipaiRecipe).order_by(KaipaiRecipe.created_time.desc()).offset(skip).limit(limit).all()


def get_kaipai_recipe_count(db: Session) -> int:
    """获取开拍模板总数"""
    return db.query(func.count(KaipaiRecipe.id)).scalar()


def get_kaipai_recipe_by_id(db: Session, recipe_id: str) -> Optional[KaipaiRecipe]:
    """根据recipe_id获取开拍模板"""
    return db.query(KaipaiRecipe).filter(KaipaiRecipe.recipe_id == recipe_id).first()


def create_or_update_kaipai_recipe(db: Session, recipe_data: dict) -> KaipaiRecipe:
    """创建或更新开拍模板"""
    recipe_id = str(recipe_data.get('recipe_id'))
    existing_recipe = get_kaipai_recipe_by_id(db, recipe_id)
    
    theme_color_list = recipe_data.get('theme_color_list')
    theme_color_json = json.dumps(theme_color_list, ensure_ascii=False) if theme_color_list else None
    
    # 保存其他扩展数据
    ext_data = {
        'minversion': recipe_data.get('minversion'),
        'maxversion': recipe_data.get('maxversion'),
        'ref_subtitle_id': recipe_data.get('ref_subtitle_id')
    }
    ext_data_json = json.dumps(ext_data, ensure_ascii=False)
    
    if existing_recipe:
        # 更新现有记录
        existing_recipe.recipe_name = recipe_data.get('name')
        existing_recipe.thumbnail = recipe_data.get('thumbnail')
        existing_recipe.change_vertical_thumbnail = recipe_data.get('change_vertical_thumbnail')
        existing_recipe.dynamic_thumbnail = recipe_data.get('dynamic_thumbnail')
        existing_recipe.recipe_type = recipe_data.get('type')
        existing_recipe.pay_type = recipe_data.get('pay_type')
        existing_recipe.is_fill_light = recipe_data.get('is_fill_light', 0)
        existing_recipe.is_cutout = recipe_data.get('is_cutout', 0)
        existing_recipe.theme_color_list = theme_color_json
        existing_recipe.ext_data = ext_data_json
        existing_recipe.updated_time = datetime.now()
        db.commit()
        db.refresh(existing_recipe)
        existing_recipe._was_updated = True  # 标记为更新操作
        return existing_recipe
    else:
        # 创建新记录
        recipe = KaipaiRecipe(
            recipe_id=recipe_id,
            recipe_name=recipe_data.get('name'),
            thumbnail=recipe_data.get('thumbnail'),
            change_vertical_thumbnail=recipe_data.get('change_vertical_thumbnail'),
            dynamic_thumbnail=recipe_data.get('dynamic_thumbnail'),
            recipe_type=recipe_data.get('type'),
            pay_type=recipe_data.get('pay_type'),
            is_fill_light=recipe_data.get('is_fill_light', 0),
            is_cutout=recipe_data.get('is_cutout', 0),
            theme_color_list=theme_color_json,
            ext_data=ext_data_json
        )
        db.add(recipe)
        db.commit()
        db.refresh(recipe)
        return recipe


# GroupedMixKaipaiTask related functions
def create_grouped_mix_kaipai_task(db: Session, grouped_mix_uuid: str, recipe_id: str) -> GroupedMixKaipaiTask:
    """创建分组混剪开拍任务"""
    task = GroupedMixKaipaiTask(
        grouped_mix_uuid=grouped_mix_uuid,
        recipe_id=recipe_id
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def get_grouped_mix_kaipai_task(db: Session, grouped_mix_uuid: str) -> Optional[GroupedMixKaipaiTask]:
    """获取分组混剪开拍任务"""
    return db.query(GroupedMixKaipaiTask).filter(GroupedMixKaipaiTask.grouped_mix_uuid == grouped_mix_uuid).first()


def update_grouped_mix_kaipai_task(db: Session, grouped_mix_uuid: str, **kwargs) -> Optional[GroupedMixKaipaiTask]:
    """更新分组混剪开拍任务"""
    task = get_grouped_mix_kaipai_task(db, grouped_mix_uuid)
    if task:
        for key, value in kwargs.items():
            if hasattr(task, key) and value is not None:
                setattr(task, key, value)
        task.updated_time = datetime.now()
        db.commit()
        db.refresh(task)
    return task


# BatchProcess related functions
def create_batch_process(db: Session, user_id: int, materials_path: str, articles_path: str,
                        group_uuid: str, batch_id: str = None, digital_human_count: int = 1,
                        digital_human_order: str = 'sequential', voice_model_uuid: str = None,
                        model_uuid: str = None, material_ratio: str = '0.5',
                        material_order: str = 'sequential') -> BatchProcess:
    """创建批量处理任务"""
    batch = BatchProcess(
        user_id=user_id,
        materials_path=materials_path,
        articles_path=articles_path,
        group_uuid=group_uuid,
        digital_human_count=digital_human_count,
        digital_human_order=digital_human_order,
        voice_model_uuid=voice_model_uuid,
        model_uuid=model_uuid,
        material_ratio=material_ratio,
        material_order=material_order
    )
    # 如果提供了batch_id，则使用提供的值
    if batch_id:
        batch.batch_id = batch_id
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return batch


def get_batch_process_by_id(db: Session, batch_id: str) -> Optional[BatchProcess]:
    """根据batch_id获取批量处理任务"""
    return db.query(BatchProcess).filter(BatchProcess.batch_id == batch_id).first()


def get_batch_processes_by_user(db: Session, user_id: int, skip: int = 0, limit: int = 20) -> List[BatchProcess]:
    """获取用户的批量处理任务列表"""
    return db.query(BatchProcess).filter(BatchProcess.user_id == user_id).order_by(BatchProcess.created_time.desc()).offset(skip).limit(limit).all()


def get_all_batch_processes(db: Session, skip: int = 0, limit: int = 20) -> List[BatchProcess]:
    """获取所有批量处理任务列表（管理员用）"""
    from sqlalchemy.orm import joinedload
    return db.query(BatchProcess).options(joinedload(BatchProcess.owner)).order_by(BatchProcess.created_time.desc()).offset(skip).limit(limit).all()


def get_batch_processes_count_by_user(db: Session, user_id: int) -> int:
    """获取用户批量处理任务总数"""
    return db.query(BatchProcess).filter(BatchProcess.user_id == user_id).count()


def get_all_batch_processes_count(db: Session) -> int:
    """获取所有批量处理任务总数"""
    return db.query(BatchProcess).count()


def update_batch_process(db: Session, batch_id: str, **kwargs) -> Optional[BatchProcess]:
    """更新批量处理任务"""
    batch = get_batch_process_by_id(db, batch_id)
    if batch:
        for key, value in kwargs.items():
            if hasattr(batch, key) and value is not None:
                setattr(batch, key, value)
        batch.updated_time = datetime.now()
        db.commit()
        db.refresh(batch)
    return batch


def delete_batch_process(db: Session, batch_id: str) -> bool:
    """删除批量处理任务"""
    batch = get_batch_process_by_id(db, batch_id)
    if batch:
        db.delete(batch)
        db.commit()
        return True
    return False


# ============================================================================
# EncodingStats CRUD 函数 - 编码统计管理
# ============================================================================

def create_encoding_stat(db: Session, task_uuid: str = None, task_type: str = 'video',
                         encoder_type: str = 'nvenc', encoder_name: str = 'h264_nvenc',
                         was_fallback: bool = False, fallback_reason: str = None,
                         gpu_memory_before: int = None, gpu_memory_after: int = None,
                         encoding_duration: int = None, video_duration: int = None,
                         output_size: int = None, resolution: str = None,
                         fps: int = None, bitrate: str = None,
                         success: bool = True, error_message: str = None) -> EncodingStats:
    """创建编码统计记录"""
    stat = EncodingStats(
        task_uuid=task_uuid,
        task_type=task_type,
        encoder_type=encoder_type,
        encoder_name=encoder_name,
        was_fallback=1 if was_fallback else 0,
        fallback_reason=fallback_reason,
        gpu_memory_before=gpu_memory_before,
        gpu_memory_after=gpu_memory_after,
        encoding_duration=encoding_duration,
        video_duration=video_duration,
        output_size=output_size,
        resolution=resolution,
        fps=fps,
        bitrate=bitrate,
        success=1 if success else 0,
        error_message=error_message
    )
    db.add(stat)
    db.commit()
    db.refresh(stat)
    return stat


def get_encoding_stats(db: Session, skip: int = 0, limit: int = 50) -> List[EncodingStats]:
    """获取编码统计记录列表"""
    return db.query(EncodingStats).order_by(desc(EncodingStats.created_time)).offset(skip).limit(limit).all()


def get_encoding_stats_count(db: Session) -> int:
    """获取编码统计记录总数"""
    return db.query(EncodingStats).count()


def get_encoding_stats_summary(db: Session, days: int = 7) -> dict:
    """获取编码统计摘要（过去N天）"""
    from datetime import timedelta
    since = datetime.now() - timedelta(days=days)

    # 查询统计数据
    total = db.query(EncodingStats).filter(EncodingStats.created_time >= since).count()
    nvenc_count = db.query(EncodingStats).filter(
        EncodingStats.created_time >= since,
        EncodingStats.encoder_type == 'nvenc'
    ).count()
    fallback_count = db.query(EncodingStats).filter(
        EncodingStats.created_time >= since,
        EncodingStats.was_fallback == 1
    ).count()
    success_count = db.query(EncodingStats).filter(
        EncodingStats.created_time >= since,
        EncodingStats.success == 1
    ).count()
    failed_count = db.query(EncodingStats).filter(
        EncodingStats.created_time >= since,
        EncodingStats.success == 0
    ).count()

    # 计算平均编码时间
    from sqlalchemy import func as sql_func
    avg_duration = db.query(sql_func.avg(EncodingStats.encoding_duration)).filter(
        EncodingStats.created_time >= since,
        EncodingStats.encoding_duration.isnot(None)
    ).scalar() or 0

    return {
        'total': total,
        'nvenc_count': nvenc_count,
        'cpu_count': total - nvenc_count,
        'fallback_count': fallback_count,
        'fallback_rate': round(fallback_count / total * 100, 2) if total > 0 else 0,
        'success_count': success_count,
        'failed_count': failed_count,
        'success_rate': round(success_count / total * 100, 2) if total > 0 else 0,
        'avg_duration': round(avg_duration, 1),
        'days': days
    }


def get_recent_fallbacks(db: Session, limit: int = 10) -> List[EncodingStats]:
    """获取最近的降级编码记录"""
    return db.query(EncodingStats).filter(
        EncodingStats.was_fallback == 1
    ).order_by(desc(EncodingStats.created_time)).limit(limit).all()


def delete_old_encoding_stats(db: Session, days: int = 30) -> int:
    """删除N天前的编码统计记录"""
    from datetime import timedelta
    cutoff = datetime.now() - timedelta(days=days)
    deleted = db.query(EncodingStats).filter(EncodingStats.created_time < cutoff).delete()
    db.commit()
    return deleted
