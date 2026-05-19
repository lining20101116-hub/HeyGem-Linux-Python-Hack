# 分组任务合成功能说明

## 概述

分组任务合成功能是一个独立的合成流程，与普通任务合成流程完全分离。该功能允许用户将文案拆分为多个片段，使用分组中的多个数字人按指定顺序进行视频合成，最终生成一个统一的视频文件。

## 功能特点

✅ **独立流程**: 与普通任务合成流程完全分离  
✅ **智能拆分**: 支持按换行符、标点符号自动拆分文案  
✅ **多数字人**: 支持使用分组中的多个数字人  
✅ **灵活顺序**: 支持顺序、倒序、随机、自定义四种数字人出镜顺序  
✅ **批量处理**: 批量调用音频合成和视频生成接口  
✅ **进度追踪**: 提供详细的处理进度和状态信息  
✅ **自动合并**: 自动将多个数字人视频按顺序合并为一个文件  
✅ **扩展记录**: 详细记录每个片段的处理信息到ext_json字段  

## 系统架构

### 核心组件

1. **GroupedTaskManager (分组任务管理器)**
   - 继承自BaseTaskManager
   - 负责分组任务的队列管理和状态追踪
   - 使用Redis存储任务数据

2. **GroupedTaskProcessor (分组任务处理器)**
   - 负责分组任务的具体处理逻辑
   - 支持多线程并发处理
   - 实现完整的合成流程

3. **API接口**
   - 合成启动接口: `POST /api/grouped_tasks/{uuid}/synthesis`
   - 进度查询接口: `GET /api/grouped_tasks/{uuid}/progress`
   - 视频下载接口: `GET /api/grouped_tasks/{uuid}/download`

### 处理流程

```
开始 → 文案拆分 → 确定数字人顺序 → 批量音频生成 → 批量视频生成 → 视频合并 → 完成
```

## 详细流程

### 1. 文案拆分 (Content Splitting)

文案拆分算法会智能地将原始文案拆分为指定数量的片段：

1. **首先按换行符拆分**
2. **如果片段不够，按标点符号拆分**
   - 支持中文标点：`。！？；，`
   - 支持英文标点：`.!?;,`
3. **如果仍不够，对长句子进行拆分**
4. **确保返回指定数量的片段**

**示例**:
```python
原文案: """大家好，我是AI数字人！
今天给大家介绍产品。
这个产品功能强大。
希望大家喜欢！"""

拆分为4个片段:
- 片段1: "大家好，我是AI数字人！"
- 片段2: "今天给大家介绍产品。"
- 片段3: "这个产品功能强大。"
- 片段4: "希望大家喜欢！"
```

### 2. 数字人顺序确定

支持四种数字人出镜顺序：

- **sequential (顺序)**: 按order_index顺序
- **reverse (倒序)**: 按order_index倒序
- **random (随机)**: 随机选择并打乱顺序
- **custom (自定义)**: 按custom_order字段指定的顺序

**示例**:
```json
{
  "digital_human_order": "custom",
  "custom_order": "2,1,3"  // 第2个、第1个、第3个数字人的顺序
}
```

### 3. 批量音频生成

为每个文案片段生成对应的音频文件：

1. 调用GPT-SoVITS API生成音频
2. 每个片段使用相同的声音模型
3. 音频文件保存到临时目录
4. 支持并发处理提高效率

### 4. 批量视频生成

为每个音频片段生成对应的数字人视频：

1. 根据数字人顺序分配视频模型
2. 调用视频合成器进行处理
3. 如果数字人数量少于片段数量，循环使用数字人
4. 记录每个视频的详细信息

### 5. 视频合并

将所有数字人视频按顺序合并为一个文件：

1. 创建视频列表文件
2. 使用FFmpeg的concat功能合并
3. 保持原始画质，不重新编码
4. 生成最终的统一视频文件

## API接口说明

### 1. 启动合成

**接口**: `POST /api/grouped_tasks/{grouped_task_uuid}/synthesis`

**权限**: 需要登录，只能操作自己的任务（管理员可操作所有任务）

**功能**: 启动分组任务的合成处理

**响应示例**:
```json
{
  "code": 200,
  "msg": "分组任务合成已启动，请稍后查看进度",
  "data": {
    "grouped_task_uuid": "uuid-here",
    "status": "processing",
    "message": "任务已加入队列，正在后台处理中"
  }
}
```

### 2. 查询进度

**接口**: `GET /api/grouped_tasks/{grouped_task_uuid}/progress`

**权限**: 需要登录，只能查看自己的任务

**功能**: 获取分组任务的详细处理进度

**响应示例**:
```json
{
  "code": 200,
  "data": {
    "grouped_task_uuid": "uuid-here",
    "status": "processing",
    "current_step": "video_generation",
    "progress": 75,
    "segments_count": 4,
    "audio_tasks_count": 4,
    "video_tasks_count": 2,
    "error_reason": null,
    "created_at": 1640995200,
    "updated_at": 1640995800
  }
}
```

**处理步骤说明**:
- `content_splitting`: 文案拆分中
- `digital_humans_ordering`: 确定数字人顺序中
- `audio_generation`: 音频生成中
- `video_generation`: 视频生成中
- `video_merging`: 视频合并中
- `finalizing`: 最终处理中
- `completed`: 处理完成

### 3. 下载视频

**接口**: `GET /api/grouped_tasks/{grouped_task_uuid}/download`

**权限**: 需要登录，只能下载自己的任务

**功能**: 下载合成完成的视频文件

**响应**: 直接返回MP4文件流

## 数据库字段说明

### GroupedTask 表的关键字段

- `content`: 原始文案内容
- `digital_human_count`: 使用的数字人个数
- `digital_human_order`: 数字人出镜顺序 (sequential/reverse/random/custom)
- `custom_order`: 自定义顺序 (如 "1,3,2")
- `ext_json`: 扩展JSON字段，存储详细的处理信息
- `download_url`: 下载链接
- `status`: 任务状态 (new/processing/completed/failed)

### ext_json 字段结构

```json
{
  "segments": ["片段1", "片段2", "片段3"],
  "digital_humans_order": [
    {
      "digital_human_uuid": "uuid1",
      "model_name": "数字人1"
    }
  ],
  "video_info_list": [
    {
      "segment_index": 0,
      "segment_text": "片段内容",
      "digital_human_uuid": "uuid1",
      "digital_human_name": "数字人1",
      "video_path": "/path/to/video.mp4",
      "audio_path": "/path/to/audio.wav",
      "duration": 3.5
    }
  ],
  "final_video_path": "/path/to/final.mp4",
  "processing_time": 1640995800,
  "total_segments": 3,
  "total_duration": 10.5
}
```

## 使用示例

### 1. 创建分组任务

```bash
# 假设已有分组和数字人数据
curl -X POST "http://localhost:8000/api/grouped_tasks" \
  -H "Authorization: Bearer your-token" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "产品介绍视频",
    "group_uuid": "group-uuid-here",
    "model_uuid": "voice-model-uuid",
    "content": "大家好！今天给大家介绍我们的新产品。这个产品功能强大，操作简单。希望大家喜欢！",
    "digital_human_count": 3,
    "digital_human_order": "sequential"
  }'
```

### 2. 启动合成

```bash
curl -X POST "http://localhost:8000/api/grouped_tasks/{uuid}/synthesis" \
  -H "Authorization: Bearer your-token"
```

### 3. 查询进度

```bash
curl -X GET "http://localhost:8000/api/grouped_tasks/{uuid}/progress" \
  -H "Authorization: Bearer your-token"
```

### 4. 下载视频

```bash
curl -X GET "http://localhost:8000/api/grouped_tasks/{uuid}/download" \
  -H "Authorization: Bearer your-token" \
  -o final_video.mp4
```

## 部署和配置

### 1. 依赖服务

- **Redis**: 用于任务队列管理
- **MySQL**: 用于数据存储
- **GPT-SoVITS**: 用于音频生成 (http://localhost:11996/tts_url)
- **FFmpeg**: 用于视频处理和合并

### 2. 配置检查

运行测试脚本检查所有依赖：

```bash
python test_grouped_task_synthesis.py
```

### 3. 启动服务

确保以下服务正在运行：
- Redis服务器
- MySQL数据库
- GPT-SoVITS音频生成服务
- 主应用服务器

## 监控和故障排除

### 1. 日志监控

关键日志位置：
- 应用日志: 查看分组任务处理日志
- Redis日志: 查看任务队列状态
- 音频生成日志: 查看GPT-SoVITS调用日志

### 2. 常见问题

**问题**: 音频生成失败
**解决**: 检查GPT-SoVITS服务是否运行，模型文件是否存在

**问题**: 视频合并失败
**解决**: 检查FFmpeg是否安装，视频文件是否存在

**问题**: 任务卡住不动
**解决**: 检查Redis连接，重启分组任务处理器

### 3. 性能优化

- 调整并发线程数量
- 优化音频生成API调用频率
- 配置合适的Redis内存限制
- 定期清理临时文件

## 扩展性

### 1. 支持更多音频生成模型

可以在`generate_audio_for_segment`方法中添加对其他TTS模型的支持。

### 2. 支持更多视频合成效果

可以在视频生成阶段添加更多的视频效果和处理选项。

### 3. 支持更多文案拆分策略

可以在`split_content_into_segments`方法中实现更智能的拆分算法。

## 版本信息

- **版本**: 1.0.0
- **创建日期**: 2025-09-23
- **作者**: AI Assistant
- **依赖**: HeyGem-Linux-Python-Hack 主项目 