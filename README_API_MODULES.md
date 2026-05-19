# API模块化重构说明

## 概述

原来的 `management_api.py` 文件已经按照功能拆分成多个模块，提高了代码的可维护性和可扩展性。

## 模块结构

```
api/
├── __init__.py              # API包初始化文件
├── auth_api.py             # 认证相关API（登录、登出、验证码）
├── user_api.py             # 用户管理API
├── model_api.py            # 音频模型管理API
├── task_api.py             # 任务管理API
├── video_model_api.py      # 视频形象管理API
├── training_api.py         # 训练和生成相关API
├── system_api.py           # 系统设置API
├── group_api.py            # 分组管理API
├── wanggan_api.py          # 网感模板API
├── batch_api.py            # 批处理API（Excel导入导出）
├── download_api.py         # 下载相关API
└── web_routes.py           # Web页面路由

main.py                     # 主应用文件，整合所有模块
```

## 各模块功能说明

### 1. auth_api.py - 认证模块
- `GET /api/captcha` - 获取验证码
- `POST /api/login` - 用户登录
- `POST /api/logout` - 用户登出

### 2. user_api.py - 用户管理模块
- `GET /api/users` - 获取用户列表（管理员）
- `POST /api/users` - 创建用户（管理员）
- `PUT /api/users/{user_id}` - 更新用户信息（管理员）
- `DELETE /api/users/{user_id}` - 删除用户（管理员）

### 3. model_api.py - 音频模型管理模块
- `GET /api/models` - 获取模型列表
- `GET /api/models/completed` - 获取已完成的模型列表
- `POST /api/models` - 创建模型
- `PUT /api/models/{model_id}` - 更新模型
- `DELETE /api/models/{model_id}` - 删除模型
- `GET /api/models/count` - 获取模型数量

### 4. task_api.py - 任务管理模块
- `GET /api/tasks` - 获取任务列表
- `POST /api/tasks` - 创建任务
- `PUT /api/tasks/{task_id}` - 更新任务
- `DELETE /api/tasks/{task_id}` - 删除任务
- `GET /api/tasks/count` - 获取任务数量

### 5. video_model_api.py - 视频形象管理模块
- `GET /api/video_models` - 获取视频形象列表
- `POST /api/video_models` - 创建视频形象
- `DELETE /api/video_models/{model_uuid}` - 删除视频形象
- `POST /api/video_train` - 视频训练接口

### 6. training_api.py - 训练和生成模块
- `POST /audio_train` - 音频训练接口
- `POST /video_gene` - 视频��成接口（使用GPT-SoVITS）
- `POST /video_gene_with_audio` - 视频合成接口（使用上传音频）
- `POST /api/video_gene` - 视频合成API接口
- `GET /api/video_synthesizer/status` - 获取视频合成器状态
- `POST /api/video_synthesizer/reconfigure` - 重新配置视频合成器

### 7. system_api.py - 系统设置模块
- `GET /api/system_settings` - 获取所有系统设置
- `GET /api/system_settings/{setting_key}` - 根据键名获取系统设置
- `POST /api/system_settings` - 创建或更新系统设置
- `DELETE /api/system_settings/{setting_key}` - 删除系统设置

### 8. group_api.py - 分组管理模块
- `GET /api/groups` - 获取分组列表
- `POST /api/groups` - 创建分组
- `PUT /api/groups/{group_uuid}` - 更新分组
- `DELETE /api/groups/{group_uuid}` - 删除分组
- `GET /api/grouped_digital_humans` - 获取分组数字人列表
- `POST /api/grouped_digital_humans` - 创建分组数字人
- 以及其他分组相关的API...

### 9. wanggan_api.py - 网感模板模块
- `GET /api/wanggan_templates` - 获取网感模板列表
- `GET /api/wanggan_templates/{template_id}` - 获取单个网感模板
- `POST /api/wanggan_templates` - 创建网感模板
- `PUT /api/wanggan_templates/{template_id}` - 更新网感模板
- `DELETE /api/wanggan_templates/{template_id}` - 删除网感模板
- `GET /api/wanggan_templates/active/list` - 获取活跃的网感模板列表
- `POST /api/wanggan_sync` - 同步网感素材

### 10. batch_api.py - 批处理模块
- `GET /api/download_excel_template` - 下载Excel批量任务模板
- `POST /api/batch_create_tasks` - 批量创建任务

### 11. download_api.py - 下载模块
- `GET /models/{model_uuid}` - 重定向模型下载
- `GET /video/{task_uuid}` - 重定向视频下载
- `GET /video_models/{model_uuid}` - 重定向视频形象下载
- `GET /video_models/{model_uuid}/download` - 视频形象下载
- `GET /video_models/{model_uuid}/preview` - 获取视频形象预览图片

### 12. web_routes.py - Web页面路由模块
包含所有的HTML页面路由，如：
- `/` - 首页
- `/login` - 登录页面
- `/admin/*` - 管理员页面
- `/user/*` - 用户页面

## 使用方法

### 启动应用
```bash
python main.py
```

或者使用uvicorn：
```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

### URL保持不变
所有原有的URL路径都保持不变，Web页面可以正常访问所有API接口。

## 优势

1. **模块化设计**：每个模块负责特定的功能，便于维护和扩展
2. **代码复用**：公共功能可以在多个模块间共享
3. **易于测试**：每个模块可以独立测试
4. **��队协作**：不同开发者可以同时开发不同的模块
5. **向后兼容**：所有原有的URL和功能都保持不变

## 注意事项

1. 所有模块都使用相同的数据库连接池和认证机制
2. 日志记录保持一致
3. 错误处理统一
4. API响应格式保持一致

## 扩展新功能

要添加新的API功能：

1. 在 `api/` 目录下创建新的模块文件
2. 定义APIRouter并实现相关接口
3. 在 `main.py` 中导入并注册新的路由
4. 更新 `api/__init__.py` 文件

例如：
```python
# api/new_feature_api.py
from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["新功能"])

@router.get("/new_endpoint")
async def new_endpoint():
    return {"message": "新功能"}

# main.py
from api.new_feature_api import router as new_feature_router
app.include_router(new_feature_router)
```