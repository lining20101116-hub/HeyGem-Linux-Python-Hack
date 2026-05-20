# HeyGem Management System - 项目详细介绍

## 一、项目概述

HeyGem Management System 是一个 **AI 数字人视频批量生产管理平台**，基于 HeyGem 开源数字人引擎二次开发。系统支持用户上传真人视频训练数字人形象，输入文案后自动生成口播视频，并提供批量处理、混剪合成、素材管理等企业级功能。

### 核心能力
- **数字人训练**：上传真人视频 → 提取特征 → 注册为可复用的数字人形象
- **TTS 语音合成**：文案 → 语音音频（对接外部 TTS 服务）
- **口播视频生成**：数字人形象 + 语音 → AI 驱动的口播视频（唇形同步）
- **批量任务处理**：一段文案 × 多个数字人 → 批量生成多个视频
- **视频混剪**：数字人片段 + 素材片段 → 带转场/特效/BGM/封面的成品视频
- **多用户管理**：管理员/普通用户权限分离，用户有效期管理

### 技术栈
| 层级 | 技术 |
|------|------|
| 后端框架 | FastAPI (Python 3.8) |
| 数据库 | MySQL 8.0 + SQLAlchemy ORM |
| 缓存/队列 | Redis |
| 前端 | Jinja2 模板 + Bootstrap 5 + jQuery/Axios |
| AI 推理 | PyTorch + ONNX Runtime (GPU/CUDA) |
| 视频处理 | FFmpeg + OpenCV + MoviePy |
| 运行环境 | WSL2 (Ubuntu) on Windows，Conda 虚拟环境 |

---

## 二、系统架构

### 2.1 服务进程
```
┌──────────────────────────────────────────────────────┐
│  main.py (端口 8880) - 主管理服务                      │
│  ├── FastAPI Web 应用                                  │
│  ├── 所有 API 路由                                     │
│  ├── 后台服务：                                        │
│  │   ├── 视频合成线程池 (video_synthesis.py)            │
│  │   ├── 分组任务处理器 (grouped_task_processor.py)     │
│  │   ├── 分组混剪处理器 (grouped_mix_management.py)     │
│  │   ├── 开拍模板同步 (kaipai_sync_service.py)         │
│  │   ├── 孤儿任务巡检 (orphan_task_patrol.py)          │
│  │   ├── 素材同步服务 (material_sync_service.py)       │
│  │   ├── 定时清理服务 (scheduled_cleanup.py)           │
│  │   └── 人声分离处理 (vocal_separation_processor.py)  │
│  └── GPU 显存管理 (gpu_memory_manager.py)              │
├──────────────────────────────────────────────────────┤
│  material_management.py (端口 8882) - 素材上传服务      │
│  ├── 独立 FastAPI 实例                                 │
│  └── 处理文件上传（避免大文件阻塞主服务）                  │
├──────────────────────────────────────────────────────┤
│  download_server.py (端口 8881) - 文件下载服务           │
│  └── 静态文件服务（视频/音频/素材下载）                    │
├──────────────────────────────────────────────────────┤
│  外部依赖：                                             │
│  ├── TTS 服务 (端口 11996) - 语音合成                   │
│  ├── MySQL (端口 3306) - 数据持久化                     │
│  └── Redis (端口 6379) - 任务状态/缓存                  │
└──────────────────────────────────────────────────────┘
```

### 2.2 目录结构
```
HeyGem-Linux-Python-Hack/
├── main.py                          # 主入口，整合所有模块
├── management_api.py                # 老版主 API（部分路由仍在用）
├── database.py                      # ORM 模型 + CRUD 函数（3189行）
├── auth.py                          # JWT 认证 + 权限中间件
├── config_manager.py                # 配置管理器
├── video_synthesis.py               # 视频合成引擎（FFmpeg+GPU编码）
├── grouped_task_processor.py        # 分组任务处理器（核心业务逻辑）
├── grouped_mix_management.py        # 分组混剪管理
├── material_management.py           # 素材管理 + 上传服务
├── task_manager.py                  # Redis 任务状态管理
├── bgm_processor.py                 # BGM 背景音乐处理
├── cover_generator.py               # 封面生成器
├── wanggan_processor.py             # 网感特效处理
├── vocal_separation_processor.py    # 人声分离
├── kaipai_workflow.py               # 开拍模板工作流
├── process_video.py                 # 数字人+素材合成
│
├── api/                             # API 路由模块
│   ├── auth_api.py                  # 登录/注册/验证码
│   ├── user_api.py                  # 用户管理
│   ├── model_api.py                 # 音频模型管理
│   ├── video_model_api.py           # 视频形象管理
│   ├── task_api.py                  # 单任务管理
│   ├── group_api.py                 # 分组管理（数字人/素材/任务/混剪）
│   ├── batch_api.py                 # 批量任务 API
│   ├── python_batch_api.py          # Python 批量处理 API
│   ├── training_api.py              # 模型训练 API
│   ├── cover_api.py                 # 封面模板 API
│   ├── bgm_api.py                   # BGM 管理 API
│   ├── wanggan_api.py               # 网感模板 API
│   ├── kaipai_api.py                # 开拍模板 API
│   ├── cleanup_api.py               # 清理服务 API
│   ├── system_api.py                # 系统设置 API
│   ├── material_sync_api.py         # 素材同步 API
│   ├── vocal_separation_api.py      # 人声分离 API
│   ├── capcut_api.py                # 剪映模板 API
│   ├── download_api.py              # 下载 API
│   └── web_routes.py                # 页面路由
│
├── templates/                       # Jinja2 HTML 模板
│   ├── base.html                    # 基础布局（侧边栏导航）
│   ├── login.html                   # 登录页
│   ├── admin_*.html                 # 管理员页面（~20个）
│   ├── user_*.html                  # 用户页面（~15个）
│   └── components/                  # 可复用组件
│
├── config/
│   └── config.ini                   # 主配置文件
│
├── videos/                          # 视频形象文件存储
│   └── {model_uuid}/
│       ├── source.mp4               # 源视频
│       ├── view.png                 # 预览图
│       └── audio.mp3                # 参考音频
│
├── audio/                           # TTS 生成的音频
├── models/                          # 音频模型文件
├── result/                          # 合成结果输出
├── temp/                            # 临时文件
├── data/                            # 上传的素材文件
├── static/                          # 前端静态资源
├── font/                            # 封面字体文件
└── video_effects_system/            # 视频特效资源
```

---

## 三、数据模型（database.py）

### 3.1 核心表结构

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│    users     │     │   models     │     │ video_models │
│──────────────│     │──────────────│     │──────────────│
│ id (PK)      │←────│ user_id (FK) │     │ id (PK)      │
│ username     │     │ model_name   │     │ user_id (FK)─→│
│ nickname     │     │ model_uuid   │     │ model_name   │
│ password_hash│     │ audio_file   │     │ model_uuid   │
│ user_type    │     │ train_status │     │ train_status │
│ expire_time  │     │ download_url │     │ video_file   │
└──────────────┘     └──────────────┘     │ download_url │
       │                                   └──────────────┘
       │                                          │
       ▼                                          ▼
┌──────────────┐     ┌─────────────────────────────────────┐
│    tasks     │     │        grouped_digital_humans       │
│──────────────│     │─────────────────────────────────────│
│ id (PK)      │     │ id, user_id, name                   │
│ user_id (FK) │     │ grouped_human_uuid                  │
│ model_uuid   │     │ group_uuid → groups                 │
│ video_model  │     │ video_model_uuid → video_models     │
│ task_name    │     │ order_index, status                 │
│ content      │     └─────────────────────────────────────┘
│ task_status  │
│ task_uuid    │
└──────────────┘

┌──────────────┐     ┌─────────────────────────────────────┐
│   groups     │     │          grouped_tasks              │
│──────────────│     │─────────────────────────────────────│
│ id (PK)      │     │ id, user_id, name                   │
│ user_id (FK) │     │ grouped_task_uuid                   │
│ name         │     │ group_uuid (nullable)               │
│ group_uuid   │     │ digital_human_folder_path (nullable)│
│ category     │     │ model_uuid → models                 │
│ (digital_    │     │ content (文案)                       │
│  human |     │     │ digital_human_count                 │
│  material)   │     │ digital_human_order                 │
└──────────────┘     │ status, error_reason                │
                     │ cover_*, bgm_* (封面/BGM配置)        │
                     └─────────────────────────────────────┘

┌──────────────┐     ┌─────────────────────────────────────┐
│  materials   │     │        grouped_materials            │
│──────────────│     │─────────────────────────────────────│
│ id (PK)      │     │ id, user_id, name                   │
│ user_id (FK) │     │ grouped_material_uuid               │
│ file_name    │     │ group_uuid → groups                 │
│ file_path    │     │ material_uuid → materials           │
│ file_size    │     │ order_index                         │
│ file_type    │     └─────────────────────────────────────┘
│ material_uuid│
└──────────────┘

┌─────────────────────────────────────────────────────────┐
│              grouped_mix_videos                         │
│─────────────────────────────────────────────────────────│
│ id, user_id, name, grouped_mix_uuid                     │
│ grouped_task_uuid | digital_human_folder_path (二选一)   │
│ material_group_uuid | material_folder_path (二选一)      │
│ material_order, material_ratio                          │
│ wanggan_template, kaipai_recipe_id, use_kaipai          │
│ status (new/pending/processing/completed/failed)        │
│ output_file_path                                        │
│ bgm_*, cover_*, transition_*, effects_*, camera_hit_*   │
│ render_quality                                          │
└─────────────────────────────────────────────────────────┘

其他表：
- system_settings: 系统配置键值对
- cover_templates: 封面模板
- cover_fonts: 封面字体
- mix_videos: 单个混剪任务
- wanggan_templates: 网感模板（不再使用外部API，本地实现）
- encoding_stats: 编码统计
```

### 3.2 模型关系说明
- `users` 1→N `models`（音频模型）、`video_models`（视频形象）、`tasks`（单任务）
- `groups` 分为 `digital_human`（数字人分组）和 `material`（素材分组）两类
- `grouped_digital_humans`：将 `video_models` 关联到 `groups`，带排序
- `grouped_materials`：将 `materials` 关联到 `groups`，带排序
- `grouped_tasks`：批量任务，支持从"分组"或"本地文件夹"两种方式选择数字人
- `grouped_mix_videos`：混剪任务，数字人来源和素材来源均支持"分组"或"本地文件夹"双模式

---

## 四、核心业务流程

### 4.1 单任务生成流程
```
用户提交任务 (task_name + content + model_uuid + video_model_uuid)
    ↓
API 创建 Task 记录 (status=new)
    ↓
Task Manager (Redis) 注册任务
    ↓
TTS 服务生成音频 → audio/{task_uuid}.wav
    ↓
Video Synthesis 合成视频：
  1. 加载数字人形象 (videos/{video_model_uuid}/source.mp4)
  2. 音频驱动唇形同步 (AI 推理，GPU)
  3. FFmpeg 编码输出 → result/{task_uuid}/output.mp4
    ↓
更新 Task 状态 (status=completed, download_url=...)
```

### 4.2 分组任务（批量生成）流程
```
用户创建分组任务：
  - 选择数字人来源：分组 或 本地文件夹
  - 选择声音模型
  - 输入文案（多段，按换行分割）
  - 设置参数：数字人数量、出镜顺序、BGM、封面等
    ↓
grouped_task_processor.py 处理：
  1. 文案分段
  2. 获取数字人列表（从分组DB查询 或 扫描本地文件夹）
  3. 按顺序分配数字人到各段
  4. 逐段处理：
     a. TTS 生成音频
     b. AI 合成视频（音频 + 数字人 → 口播视频片段）
  5. FFmpeg 拼接所有片段
  6. 可选：添加封面、BGM
  7. 输出最终视频
    ↓
更新 GroupedTask 状态 + 存储结果路径
```

### 4.3 分组混剪流程
```
用户创建混剪任务：
  - 数字人来源：分组任务 或 本地文件夹
  - 素材来源：素材分组 或 本地文件夹
  - 配置：素材占比、转场效果、特效、BGM、封面、渲染质量等
    ↓
grouped_mix_management.py 处理：
  1. 获取数字人视频列表
  2. 获取素材视频列表
  3. 按比例穿插：数字人片段 ↔ 素材片段
  4. 添加转场效果（fade/dissolve/wipe/slide/zoom等）
  5. 添加网感特效（可选）
  6. 添加封面（可选）
  7. 添加 BGM（可选，支持智能闪避）
  8. FFmpeg 渲染最终视频
    ↓
输出到 result/grouped_mix/{uuid}/ 或 result/grouped_mix/{group}/{video}.mp4
```

### 4.4 Python 批量处理流程
```
用户在 Python 批量处理页面：
  - 输入 Python 脚本生成的文案列表
  - 选择数字人来源（分组 或 本地文件夹）
  - 选择声音模型
  - 设置参数
    ↓
python_batch_api.py 后台线程处理：
  - 解析文案列表
  - 为每条文案创建 GroupedTask
  - 逐个提交到 grouped_task_processor 处理
  - 实时更新进度
```

---

## 五、API 路由清单

### 5.1 认证 (auth_api.py)
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/captcha` | 获取图形验证码 |
| POST | `/api/login` | 登录（用户名+密码+验证码） |
| POST | `/api/logout` | 登出 |
| GET | `/api/me` | 获取当前用户信息 |

### 5.2 用户管理 (user_api.py)
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/users` | 用户列表（管理员） |
| POST | `/api/users` | 创建用户 |
| PUT | `/api/users/{id}` | 更新用户 |
| DELETE | `/api/users/{id}` | 删除用户 |

### 5.3 音频模型 (model_api.py)
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/models` | 模型列表 |
| POST | `/api/models` | 创建模型 |
| DELETE | `/api/models/{uuid}` | 删除模型 |
| GET | `/api/models/completed` | 已完成模型列表 |

### 5.4 视频形象 (video_model_api.py)
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/video_models` | 视频形象列表 |
| POST | `/api/video_models` | 创建视频形象 |
| PUT | `/api/video_models/{uuid}` | 更新名称 |
| DELETE | `/api/video_models/{uuid}` | 删除 |
| POST | `/api/video_train` | 上传视频训练 |
| GET | `/api/video_models/completed` | 已完成列表 |
| POST | `/api/video_models/import_folder` | 从文件夹批量导入 |

### 5.5 任务管理 (task_api.py)
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/tasks` | 任务列表 |
| POST | `/api/tasks` | 创建任务 |
| DELETE | `/api/tasks/{uuid}` | 删除任务 |
| GET | `/api/tasks/{uuid}/status` | 查询任务状态 |

### 5.6 分组管理 (group_api.py)
| 方法 | 路径 | 说明 |
|------|------|------|
| **分组** | | |
| GET | `/api/groups` | 分组列表（支持 category 筛选） |
| POST | `/api/groups` | 创建分组 |
| PUT | `/api/groups/{uuid}` | 更新分组 |
| DELETE | `/api/groups/{uuid}` | 删除分组 |
| **分组数字人** | | |
| GET | `/api/grouped_digital_humans` | 列表 |
| POST | `/api/grouped_digital_humans` | 添加数字人到分组 |
| DELETE | `/api/grouped_digital_humans/{uuid}` | 移除 |
| **分组任务** | | |
| GET | `/api/grouped_tasks` | 列表 |
| POST | `/api/grouped_tasks` | 创建分组任务 |
| PUT | `/api/grouped_tasks/{uuid}` | 更新 |
| DELETE | `/api/grouped_tasks/{uuid}` | 删除 |
| POST | `/api/grouped_tasks/{uuid}/start` | 启动处理 |
| POST | `/api/grouped_tasks/{uuid}/retry` | 重试 |
| **分组素材** | | |
| GET | `/api/grouped_materials` | 列表 |
| POST | `/api/grouped_materials` | 添加 |
| PUT | `/api/grouped_materials/{uuid}` | 更新 |
| DELETE | `/api/grouped_materials/{uuid}` | 删除 |
| POST | `/api/grouped_materials/import_folder` | 文件夹批量导入 |
| **分组混剪** | | |
| GET | `/api/grouped_mix_videos` | 列表 |
| POST | `/api/grouped_mix_videos` | 创建混剪 |
| DELETE | `/api/grouped_mix_videos/{uuid}` | 删除 |
| POST | `/api/grouped_mix_videos/{uuid}/start` | 启动混剪 |

### 5.7 批量处理 (batch_api.py + python_batch_api.py)
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/batch/process` | 批量提交任务 |
| GET | `/api/batch/status/{batch_id}` | 批次状态 |
| POST | `/api/python_batch/process` | Python 批量处理 |
| GET | `/api/python_batch/progress/{task_id}` | 进度查询 |

### 5.8 素材管理 (material_management.py + material_sync_api.py)
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/materials` | 素材列表 |
| DELETE | `/api/materials` | 批量删除 |
| POST | `/api/materials/upload`（端口8882） | 上传素材 |
| POST | `/api/materials/import_folder` | 文件夹批量导入 |
| GET | `/api/materials/sync/status` | 同步状态 |
| POST | `/api/materials/sync/scan` | 触发扫描 |

### 5.9 其他 API
| 模块 | 路径前缀 | 说明 |
|------|----------|------|
| cover_api | `/api/covers/` | 封面模板 CRUD + 预览生成 |
| bgm_api | `/api/bgm/` | BGM 库管理 + 配置 |
| wanggan_api | `/api/wanggan/` | 网感模板管理 |
| kaipai_api | `/api/kaipai/` | 开拍模板同步 + 管理 |
| cleanup_api | `/api/cleanup/` | 清理服务配置 + 执行 |
| system_api | `/api/system/` | 系统设置 + GPU 监控 + 服务控制 |
| vocal_separation | `/api/vocal/` | 人声分离处理 |
| capcut_api | `/api/capcut/` | 剪映模板管理 |
| audio_trim_api | `/api/audio_trim/` | 音频裁剪 |

---

## 六、前端页面结构

### 6.1 管理员页面 (admin_*.html)
| 页面 | 功能 |
|------|------|
| admin_dashboard | 仪表盘：统计数据、GPU 状态、服务状态 |
| admin_users | 用户管理：创建/编辑/删除/设置有效期 |
| admin_models | 音频模型管理 |
| admin_video_models | 视频形象管理 + 文件夹批量导入 |
| admin_tasks | 单任务管理 |
| admin_groups | 分组管理（数字人/素材） |
| admin_grouped_digital_humans | 分组数字人管理 |
| admin_grouped_tasks | 分组任务管理（支持本地文件夹数字人） |
| admin_grouped_materials | 分组素材管理 + 文件夹批量导入 |
| admin_grouped_mix_videos | 分组混剪管理 |
| admin_materials | 素材管理 + 上传 + 文件夹批量导入 |
| admin_mix_videos | 混剪任务管理 |
| admin_python_batch | Python 批量处理（支持本地文件夹数字人） |
| admin_bgm_settings | BGM 背景音乐配置 |
| admin_cover_settings | 封面模板管理 |
| admin_wanggan_settings | 网感模板配置 |
| admin_kaipai_settings | 开拍模板同步 |
| admin_video_settings | 视频输出配置 |
| admin_system_settings | 系统设置 |
| admin_cleanup | 清理服务 |
| admin_gpu_monitor | GPU 显存监控 |
| admin_material_sync | 素材同步服务 |

### 6.2 用户页面 (user_*.html)
与管理员页面功能对应，但：
- 只能看到自己的数据
- 没有用户管理、系统设置等管理功能
- 没有"所属用户"列显示

---

## 七、配置文件 (config/config.ini)

```ini
[SERVER]
host = 0.0.0.0
port = 8880                    # 主服务端口
workers = 1
download_base = http://localhost:8881   # 下载服务地址
upload_base = http://localhost:8882     # 上传服务地址

[DATABASE]
host = localhost
port = 3306
user = heygem_user
password = heygem_password_2024
name = heygem_management

[SESSION]
secret_key = your-secret-key-change-this-in-production
algorithm = HS256
access_token_expire_minutes = 1440   # 24小时

[PROCESSING]
max_concurrent_tasks = 3
timeout = 300

[VIDEO_SYNTHESIS]
num_workers = 1
worker_timeout = 600

[GPU_MEMORY]
enabled = true
threshold = 70                 # GPU 显存使用率阈值
monitor_interval = 30
idle_timeout = 60
model_idle_timeout = 300
cleanup_strategy = medium

[TTS]
base_url = http://localhost:11996
timeout = 120
max_retries = 3

[BGM]
library_path = /mnt/d/MP3
default_volume = 0.25
smart_duck_enabled = true      # 智能闪避（人声时自动降低BGM音量）

[MATERIALS]
base_dir = E:/shipin/sucai     # 素材根目录
auto_sync = true               # 自动同步
sync_interval = 300            # 5分钟扫描一次
smart_match = true             # 智能路径匹配

[GROUPED_MIX]
output_path_format = uuid      # uuid 或 group_video
```

---

## 八、关键技术实现细节

### 8.1 认证机制
- JWT Token 存储在 Cookie (`access_token`) 和 `localStorage`
- 支持 Bearer Token（API）和 Cookie（页面）双认证
- 图形验证码防暴力破解
- 用户有效期自动检查

### 8.2 视频合成 (video_synthesis.py)
- 使用 FFmpeg NVENC (GPU硬件加速编码) 或 libx264 (CPU) 回退
- 多线程处理队列，可配置 worker 数量
- 支持自定义分辨率、帧率(25/30/60fps)、码率
- 音视频同步校验（容差1秒内自动对齐）

### 8.3 GPU 显存管理
- 实时监控 GPU 显存使用率
- 超阈值自动清理：释放空闲模型、清空 CUDA 缓存
- 任务完成后主动释放
- 支持预加载策略（GPU预测性加载）

### 8.4 分组任务处理器 (grouped_task_processor.py)
- 支持两种数字人来源：
  - **分组模式**：从 DB 查询 GroupedDigitalHuman 列表
  - **文件夹模式**：扫描本地文件夹，每个子目录或 .mp4 文件视为一个数字人
- 数字人出镜顺序：sequential（顺序）、random（随机）、reverse（倒序）、custom（自定义）
- 文案按换行分段，每段分配一个数字人
- 重试机制：片段级别 3 次重试
- 断点续传：pending 状态任务服务重启后自动恢复

### 8.5 混剪合成 (grouped_mix_management.py)
- 支持 8 种转场效果：fade/dissolve/wipe/slide/zoom/glitch/ink_splash/glass_shatter
- 素材合成比例可调（0-1）
- 封面生成：文字叠加、自定义图片、可配置位置和时长
- BGM 智能闪避：检测人声段自动降低 BGM 音量
- MoviePy + FFmpeg 混合处理

### 8.6 路径处理
- 支持 Windows ↔ WSL 路径自动转换
- `E:\shipin\sucai` ↔ `/mnt/e/shipin/sucai` 双向兼容
- 素材同步服务支持智能路径匹配（文件移动后自动定位）

### 8.7 "本地文件夹"模式（最近升级）
以下功能已支持"从本地文件夹导入"，无需预先上传到系统：
- 分组任务：数字人来源可选本地文件夹
- Python 批量处理：数字人来源可选本地文件夹
- 分组混剪：数字人和素材来源均可选本地文件夹
- 视频形象管理：支持从文件夹批量导入
- 素材管理：支持从文件夹批量导入
- 分组素材管理：支持从文件夹批量导入到指定分组

---

## 九、数据库函数清单 (database.py 关键 CRUD)

| 函数 | 说明 |
|------|------|
| `create_user()` | 创建用户 |
| `create_model()` / `update_model_status()` | 音频模型 CRUD |
| `create_video_model()` / `update_video_model_status()` | 视频形象 CRUD |
| `create_task()` / `update_task_status()` | 任务 CRUD |
| `create_group()` / `update_group()` / `delete_group()` | 分组 CRUD |
| `create_grouped_digital_human()` | 添加数字人到分组 |
| `create_grouped_task()` / `update_grouped_task()` | 分组任务 CRUD |
| `create_material()` | 创建素材记录 |
| `create_grouped_material()` | 添加素材到分组 |
| `create_grouped_mix_video()` | 创建混剪任务 |
| `reset_processing_tasks()` | 服务重启时恢复中断的任务 |
| `init_database()` | 初始化表结构+索引+默认管理员 |

---

## 十、当前已知限制和可改进方向

### 10.1 架构层面
- **单进程架构**：所有 API + 后台任务在同一进程中，高负载时可能互相影响
- **无消息队列**：任务调度使用 Python ThreadPoolExecutor，没有独立的任务队列（如 Celery）
- **management_api.py 遗留代码**：4206 行的老版 API 文件仍有部分路由在使用，与新拆分的 api/ 模块有重叠
- **database.py 过大**：3189 行，ORM 模型和 CRUD 函数混在一起，建议拆分

### 10.2 功能层面
- **无 WebSocket 实时推送**：任务进度需要前端轮询
- **无批量操作优化**：分组任务逐个串行处理 TTS 和视频合成
- **前端模板重复**：admin 和 user 版本高度相似，未组件化
- **无操作日志**：缺少用户操作审计日志
- **无多语言支持**：仅中文界面

### 10.3 安全层面
- **配置文件明文密码**：数据库密码、JWT Secret 在 config.ini 中
- **验证码简单**：数字图形验证码，易被 OCR 破解
- **无速率限制**：API 没有请求频率限制

### 10.4 运维层面
- **无 Docker 化**：依赖手动 Conda 环境安装
- **无健康检查端点**：除 TTS 服务外，主服务缺少标准 health check
- **日志分散**：使用文件日志 + stdout，无集中日志管理

### 10.5 数据库层面
- **MySQL 枚举类型大量使用**：如 `Enum('true', 'false')`，不直观且迁移困难
- **UUID 作为关联键**：部分表使用 CHAR(36) UUID 做外键关联，性能低于 INT
- **缺少软删除**：所有删除都是物理删除

---

## 十一、技术依赖

### Python 关键包
```
fastapi, uvicorn          # Web 框架
sqlalchemy, pymysql       # ORM + MySQL 驱动
redis                     # 缓存/任务状态
pydantic                  # 数据校验
python-jose               # JWT
bcrypt, passlib            # 密码哈希
opencv-python (cv2)        # 图像处理
moviepy                   # 视频编辑
torch, onnxruntime-gpu    # AI 推理
requests                  # HTTP 客户端
pillow                    # 图像处理（封面）
jinja2                    # 模板引擎
```

### 系统依赖
```
FFmpeg (含 NVENC 支持)     # 视频编码/解码
NVIDIA GPU + CUDA          # AI 推理加速
MySQL 8.0                  # 关系数据库
Redis                      # 缓存
```

---

## 十二、启动方式

```bash
# WSL (Ubuntu-Custom) 环境
source /root/miniconda3/etc/profile.d/conda.sh
conda activate heygem
cd /mnt/d/HeyGem-Linux-Python-Hack

# 启动主服务（端口 8880）
python main.py

# 访问地址
# 管理后台: http://localhost:8880/admin/dashboard
# 用户界面: http://localhost:8880/user/dashboard
# 默认账号: admin / admin123
```

---

*文档生成时间: 2026-05-19*
*项目代码总量: ~26,000+ 行 Python + ~15,000+ 行 HTML 模板*
