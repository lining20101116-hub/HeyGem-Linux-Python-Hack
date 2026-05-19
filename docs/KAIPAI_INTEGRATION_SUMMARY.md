# 开拍模板集成功能实现总结

## 概述

本次更新实现了开拍（Kaipai）模板系统的完整集成，允许用户在分组混剪功能中使用开拍模板对视频进行后期处理，增强视频效果。

## 实现的功能

### 1. 数据库模型

新增了以下数据库表：

#### `kaipai_configs` - 开拍配置表
- 存储开拍API的认证信息（access_token, mt_web_access_token）
- 支持多配置管理，但同时只能有一个激活配置
- 字段：
  - `id`: 主键
  - `access_token`: 访问令牌
  - `mt_web_access_token`: Web访问令牌
  - `is_active`: 是否激活
  - `description`: 配置描述
  - `created_time`: 创建时间
  - `updated_time`: 更新时间

#### `kaipai_recipes` - 开拍模板表
- 存储从开拍API同步的模板列表
- 支持增量更新，避免重复数据
- 字段：
  - `id`: 主键
  - `recipe_id`: 开拍配方ID（唯一）
  - `recipe_name`: 配方名称
  - `thumbnail`: 缩略图URL
  - `change_vertical_thumbnail`: 竖版缩略图URL
  - `dynamic_thumbnail`: 动态缩略图URL
  - `recipe_type`: 类型
  - `pay_type`: 付费类型
  - `is_fill_light`: 是否补光
  - `is_cutout`: 是否抠图
  - `theme_color_list`: 主题颜色列表（JSON）
  - `ext_data`: 扩展数据（JSON）
  - `created_time`: 创建时间
  - `updated_time`: 更新时间

#### `grouped_mix_kaipai_tasks` - 开拍任务表
- 跟踪每个分组混剪的开拍处理状态
- 记录整个工作流的关键ID
- 字段：
  - `id`: 主键
  - `grouped_mix_uuid`: 关联的分组混剪UUID
  - `recipe_id`: 使用的开拍配方ID
  - `upload_record_id`: 上传后的记录ID
  - `formula_task_id`: 制作任务ID
  - `export_task_id`: 导出任务ID
  - `kaipai_result_url`: 开拍成品URL
  - `status`: 任务状态（pending, uploading, processing, exporting, completed, failed）
  - `error_reason`: 失败原因
  - `created_time`: 创建时间
  - `updated_time`: 更新时间

#### 扩展 `grouped_mix_videos` 表
新增字段：
- `use_kaipai`: 是否使用开拍模板（true/false）
- `kaipai_recipe_id`: 开拍模板ID

### 2. 开拍配置管理API (`/api/kaipai/configs`)

#### 接口列表：

- `GET /api/kaipai/configs` - 获取所有开拍配置（管理员）
- `GET /api/kaipai/configs/active` - 获取当前激活的配置
- `POST /api/kaipai/configs` - 创建新配置（管理员）
- `PUT /api/kaipai/configs/{config_id}` - 更新配置（管理员）
- `DELETE /api/kaipai/configs/{config_id}` - 删除配置（管理员）

### 3. 开拍模板API (`/api/kaipai/recipes`)

#### 接口列表：

- `GET /api/kaipai/recipes` - 获取开拍模板列表
  - 支持分页
  - 返回模板的完整信息，包括主题颜色列表
- `POST /api/kaipai/recipes/sync` - 手动触发模板同步（管理员）

### 4. 开拍模板同步服务

**文件**: `kaipai_sync_service.py`

功能：
- 应用启动时立即同步一次
- 每小时自动同步一次
- 增量更新：新模板会添加，已存在的模板会更新
- 自动过滤重复数据

实现：
- 后台线程运行，不阻塞主应用
- 使用数据库事务确保数据一致性
- 详细的日志记录

### 5. 开拍工作流处理器

**文件**: `kaipai_workflow.py`

实现了完整的开拍处理流程：

#### 步骤1: 获取上传签名
- 调用 `kaipai/sign_api.py`
- 获取上传所需的签名参数

#### 步骤2: 获取上传策略
- 调用 `kaipai/policy_api.py`
- 获取文件上传策略和Token

#### 步骤3: 上传视频
- 调用 `kaipai/upload_api.py`
- 支持大文件分块上传
- 小于5MB的文件直接上传

#### 步骤4: 提交视频
- 调用 `kaipai/submit_api.py`
- 提交视频并获取record_id
- 轮询等待视频处理完成

#### 步骤5: 应用配方
- 调用 `kaipai/formula_api.py`
- 应用选择的开拍模板

#### 步骤6: 导出视频
- 调用 `kaipai/export_api.py`
- 提交导出任务

#### 步骤7: 下载结果
- 调用 `kaipai/export_result_api.py`
- 轮询等待导出完成
- 下载最终处理后的视频

### 6. 集成到分组混剪流程

**文件**: `grouped_mix_management.py`

修改点：
- 在分组混剪视频合成完成后
- 检查 `use_kaipai` 标志
- 如果启用，调用开拍工作流处理器
- 将开拍处理后的视频作为最终成品
- 如果开拍处理失败，保留原始混剪视频

流程：
```
分组混剪合成 -> 
  ├─ use_kaipai == false -> 完成（使用原始混剪）
  └─ use_kaipai == true -> 开拍处理 -> 
      ├─ 成功 -> 完成（使用开拍输出）
      └─ 失败 -> 完成（使用原始混剪，记录错误）
```

### 7. API更新

#### 创建分组混剪接口更新
新增请求参数：
- `use_kaipai`: 是否使用开拍模板（可选，默认false）
- `kaipai_recipe_id`: 开拍模板ID（可选）

#### 分组混剪列表接口
返回数据增加：
- `use_kaipai`: 是否使用开拍
- `kaipai_recipe_id`: 使用的开拍模板ID

### 8. 应用启动集成

**文件**: `main.py`

修改：
- 导入开拍相关模块
- 在应用启动时启动开拍模板同步服务
- 注册开拍API路由

## 使用说明

### 1. 配置开拍认证

管理员需要先配置开拍的认证信息：

```bash
POST /api/kaipai/configs
{
  "access_token": "your_access_token",
  "mt_web_access_token": "your_mt_web_access_token",
  "description": "主要配置"
}
```

### 2. 查看开拍模板

配置完成后，系统会自动同步开拍模板：

```bash
GET /api/kaipai/recipes?skip=0&limit=20
```

返回的每个模板包含：
- `recipe_id`: 模板ID
- `recipe_name`: 模板名称
- `thumbnail`: 缩略图
- `theme_color_list`: 可用的主题颜色

### 3. 创建使用开拍的分组混剪

在创建分组混剪时，指定开拍参数：

```bash
POST /api/grouped_mix_videos
{
  "name": "测试混剪",
  "grouped_task_uuid": "xxx",
  "material_group_uuid": "yyy",
  "material_order": "sequential",
  "material_ratio": "0.5",
  "use_kaipai": "true",
  "kaipai_recipe_id": "1740454785515255"
}
```

### 4. 开始合成

提交合成请求后，系统将：
1. 先完成普通的分组混剪
2. 然后自动调用开拍工作流
3. 最终输出经过开拍处理的视频

### 5. 监控处理状态

可以通过以下方式监控：
- 分组混剪状态（`status`字段）
- 开拍任务状态（查询`grouped_mix_kaipai_tasks`表）
- 错误信息（`error_reason`字段）

## 技术特点

### 1. 健壮性
- 完整的错误处理机制
- 开拍处理失败不影响原始混剪
- 详细的日志记录

### 2. 可维护性
- 模块化设计，各组件独立
- 清晰的工作流步骤划分
- 统一的数据库操作函数

### 3. 可扩展性
- 支持添加更多开拍参数
- 易于添加新的处理步骤
- 配置和数据分离

### 4. 性能
- 后台异步处理
- 轮询机制避免阻塞
- 合理的超时和重试策略

## 文件清单

### 新增文件：
1. `/api/kaipai_api.py` - 开拍配置和模板API
2. `/kaipai_sync_service.py` - 模板同步服务
3. `/kaipai_workflow.py` - 开拍工作流处理器
4. `/kaipai/export_result_api.py` - 导出结果查询API

### 修改文件：
1. `/database.py` - 新增数据库模型和操作函数
2. `/main.py` - 集成开拍服务和路由
3. `/api/group_api.py` - 更新分组混剪创建接口
4. `/grouped_mix_management.py` - 集成开拍处理流程

### 已存在的Kaipai文件：
1. `/kaipai/recipe_list_api.py` - 模板列表API
2. `/kaipai/sign_api.py` - 签名API
3. `/kaipai/policy_api.py` - 上传策略API
4. `/kaipai/upload_api.py` - 文件上传API
5. `/kaipai/submit_api.py` - 视频提交API
6. `/kaipai/formula_api.py` - 配方应用API
7. `/kaipai/export_api.py` - 视频导出API

## 数据流图

```
用户创建分组混剪（选择开拍模板）
    ↓
分组混剪合成（普通流程）
    ↓
检查是否启用开拍
    ↓
开拍工作流开始
    ↓
1. 获取签名
    ↓
2. 获取上传策略
    ↓
3. 上传混剪视频
    ↓
4. 提交并等待处理
    ↓
5. 应用开拍配方
    ↓
6. 导出视频
    ↓
7. 下载最终成品
    ↓
更新状态为完成
```

## 注意事项

1. **认证配置**：必须先配置有效的开拍认证信息才能使用
2. **模板同步**：首次启动时会自动同步，可能需要几秒钟
3. **处理时间**：开拍处理需要额外的时间，具体取决于视频长度和网络状况
4. **错误恢复**：如果开拍处理失败，系统会保留原始混剪视频
5. **并发处理**：开拍工作流在后台线程中运行，不阻塞其他任务

## 未来扩展建议

1. **主题颜色选择**：允许用户选择模板的主题颜色
2. **处理进度**：实时显示开拍处理的详细进度
3. **批量处理**：支持批量应用开拍模板到多个视频
4. **模板预览**：提供模板效果预览功能
5. **本地缓存**：缓存常用模板的资源文件
6. **重试机制**：自动重试失败的开拍任务

## 维护指南

### 日志位置
- 应用日志：`log/dh.log`
- 包含开拍相关的所有操作记录

### 常见问题

1. **模板列表为空**
   - 检查开拍配置是否正确
   - 查看日志中的同步错误信息
   - 手动触发同步：`POST /api/kaipai/recipes/sync`

2. **开拍处理失败**
   - 查看 `grouped_mix_kaipai_tasks` 表的 `error_reason`
   - 检查网络连接
   - 验证认证信息是否过期

3. **处理超时**
   - 默认超时设置：上传等待5分钟，导出等待10分钟
   - 可在 `kaipai_workflow.py` 中调整

## 版本信息

- 实现日期：2025-01-22
- 版本：1.0.0
- 状态：已完成并集成

