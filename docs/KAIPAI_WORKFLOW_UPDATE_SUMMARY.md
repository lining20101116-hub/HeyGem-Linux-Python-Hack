# 开拍流程完善 - 更新总结

## 更新日期
2025-10-23

## 问题背景

用户反馈开拍流程的API调用不完整，缺少关键步骤和参数。根据 `docs/开拍data.md` 中的实际API抓包数据，需要完善整个流程。

## 主要问题

### 1. 缺少步骤4.5：获取视频处理数据
- **问题**：步骤4提交视频后，直接进入步骤5应用配方，但缺少音频识别数据
- **影响**：步骤5的 `text` 和 `word_list` 参数为空，导致配方应用失败

### 2. 步骤5参数不完整
- **问题**：使用简化的参数，缺少从视频处理获取的关键数据
- **影响**：配方无法正确生成字幕和特效

### 3. 步骤5 URL错误
- **问题**：使用了错误的API endpoint
- **正确**：`https://webapi-action.meitu.com/vg/smart_edit_recipe/formula.json`
- **错误**：`https://webapi-action.meitu.com/vm/editor/formula.json`

### 4. 缺少步骤5.5：查询配方处理结果
- **问题**：步骤5返回 `task_id` 后，没有查询配方是否处理完成
- **影响**：无法获知配方处理状态和结果

## 解决方案

### 1. 新增步骤4.5：获取视频处理数据

**方法**: `step4_5_get_video_data(record_id)`

**功能**:
- 调用 `/vm/editor/query.json` 查询视频处理状态
- 等待视频处理完成（`init_status == 2`）
- 提取音频识别数据：
  - `audio_recognizer_data.recognizer_result.text`
  - `audio_recognizer_data.recognizer_result.word_list`
- 提取视频信息：
  - `media_info.width/height`
  - `duration`
- 转换数据格式供步骤5使用

**关键代码**:
```python
def step4_5_get_video_data(self, record_id: str) -> Tuple[bool, Optional[Dict]]:
    """步骤4.5: 获取视频处理数据（音频识别数据和视频信息）"""
    # 查询视频处理状态
    response = requests.get(f"https://webapi-action.meitu.com/vm/editor/query.json?record_id={record_id}")
    
    # 提取音频识别数据
    audio_recognizer_data = response_data.get('audio_recognizer_data', {})
    recognizer_result = audio_recognizer_data.get('recognizer_result', {})
    text = recognizer_result.get('text', '')
    word_list = recognizer_result.get('word_list', [])
    
    # 构建text列表（用于步骤5）
    text_list = []
    for item in word_list:
        text_list.append({
            "start": item.get('start_time', 0),
            "end": item.get('end_time', 0),
            "text": item.get('word', ''),
            "type": 0
        })
    
    return True, {
        'text_list': text_list,
        'word_list': word_list,
        'video_width': video_width,
        'video_height': video_height,
        'video_duration': video_duration
    }
```

### 2. 更新步骤5：使用完整参数

**方法**: `step5_formula(video_data)`

**变更**:
- 参数从 `record_id` 改为 `video_data`（包含所有视频信息）
- 修正API URL
- 使用完整的请求参数

**完整参数**:
```json
{
  "recipe_id": "WSEC0021",
  "from": "web_editor",
  "text": [...],              // 从步骤4.5获取
  "word_list": [...],         // 从步骤4.5获取
  "video_width": 1080,        // 目标尺寸
  "video_height": 1920,       // 目标尺寸
  "source_video_width": 720,  // 原视频尺寸（从步骤4.5）
  "source_video_height": 1280,// 原视频尺寸（从步骤4.5）
  "video_duration": 3864,     // 视频时长毫秒（从步骤4.5）
  "switch_info": {
    "title": 1,
    "music": 1,
    "sound": 1
  }
}
```

### 3. 新增步骤5.5：查询配方处理结果

**方法**: `step5_5_get_formula_result(task_id)`

**功能**:
- 调用 `/vg/smart_edit_recipe/get_formula_result.json` 查询配方处理结果
- 轮询等待配方处理完成（`status == 1`）
- 返回完整的 `formula_data`

**关键代码**:
```python
def step5_5_get_formula_result(self, task_id: str) -> Tuple[bool, Optional[Dict]]:
    """步骤5.5: 查询配方处理结果"""
    url = f"https://webapi-action.meitu.com/vg/smart_edit_recipe/get_formula_result.json?task_id={task_id}"
    
    # 轮询查询配方处理结果
    max_attempts = 60  # 最多查询5分钟
    for attempt in range(max_attempts):
        response = requests.get(url, headers=headers, cookies=cookies)
        result = response.json()
        response_data = result.get('response', {})
        status = response_data.get('status', 0)
        
        if status == 1:  # 处理完成
            formula_data = response_data.get('formula', {})
            return True, formula_data
        
        time.sleep(5)
```

### 4. 更新主流程

**新的流程**:
```python
# 步骤4: 提交视频
success, record_id = self.step4_submit(video_data)

# ⭐ 步骤4.5: 获取视频处理数据（新增）
success, processed_video_data = self.step4_5_get_video_data(record_id)

# 步骤5: 应用配方（使用完整数据）
success, task_id = self.step5_formula(processed_video_data)

# ⭐ 步骤5.5: 查询配方处理结果（新增）
success, formula_data = self.step5_5_get_formula_result(task_id)
```

## 修改的文件

### 1. `test_kaipai_workflow.py`

**新增方法**:
- `step4_5_get_video_data(record_id)`: 获取视频处理数据和音频识别数据
- `step5_5_get_formula_result(task_id)`: 查询配方处理结果

**修改方法**:
- `step5_formula(video_data)`: 使用完整的视频数据作为参数
  - 修正API URL
  - 完善请求参数
  - 返回 `task_id` 而不是 `record_id`

**修改主流程**:
- `run()`: 添加步骤4.5和5.5的调用

### 2. 新增文档

**`docs/KAIPAI_WORKFLOW_COMPLETE_PROCESS.md`**:
- 详细描述完整的开拍流程
- 包含所有API的请求和响应示例
- 数据流转关系图
- 关键注意事项
- 错误处理指南

**`docs/KAIPAI_FORMULA_API_FIX.md`**:
- 记录步骤5 API URL的修正

## 数据流转图

```
步骤1: 签名
  ↓ (auth)
步骤2: 上传策略
  ↓ (token, key)
步骤3: 上传视频
  ↓ (video_url)
步骤4: 提交视频
  ↓ (record_id)
⭐ 步骤4.5: 查询视频数据（新增）
  ↓ (text_list, word_list, video_info)
步骤5: 应用配方（参数完善）
  ↓ (task_id)
⭐ 步骤5.5: 查询配方结果（新增）
  ↓ (formula_data)
完成
```

## 关键改进点

### 1. 音频识别数据的正确获取和使用
- **问题根源**：开拍需要知道视频中说了什么话，在什么时间说的
- **解决方案**：从 `query.json` 获取音频识别结果
- **用途**：用于生成同步字幕、关键词高亮、音效等

### 2. 参数的完整性
- 所有时间相关参数使用毫秒单位
- 视频尺寸区分原始尺寸和目标尺寸
- 音频识别数据格式转换正确

### 3. 轮询机制的实现
- 步骤4.5：等待视频处理和音频识别（`init_status == 2`）
- 步骤5.5：等待配方应用（`status == 1`）
- 合理的轮询间隔和超时设置

## 测试验证

### 运行测试
```bash
python test_kaipai_workflow.py
```

### 预期结果
```
步骤1: 获取签名 ✓
步骤2: 获取上传策略 ✓
步骤3: 上传视频 ✓
步骤4: 提交视频 ✓
步骤4.5: 获取视频处理数据 ✓
  - 文本识别成功
  - 提取词语列表成功
  - 视频信息获取成功
步骤5: 应用开拍配方 ✓
  - task_id 获取成功
步骤5.5: 查询配方处理结果 ✓
  - formula_data 获取成功
开拍流程完成！
```

## 后续工作

虽然核心流程已完善，但根据实际需求可能还需要：

1. **步骤6: 导出视频** - 将配方应用到视频并导出
2. **步骤7: 查询导出状态** - 等待视频导出完成
3. **步骤8: 下载最终视频** - 获取最终视频URL并下载

这些步骤的具体实现需要根据实际API文档和业务需求进一步确认。

## 总结

本次更新完善了开拍流程中最关键的部分：
1. ✅ 正确获取音频识别数据
2. ✅ 使用完整参数应用配方
3. ✅ 查询配方处理结果
4. ✅ 修正所有API URL和参数

整个流程现在能够：
- 上传视频
- 自动识别语音内容
- 应用开拍模板生成配方
- 获取完整的配方数据（包含字幕、音乐、特效等）

## 参考资料

- `docs/开拍data.md` - 原始API抓包数据
- `docs/KAIPAI_WORKFLOW_COMPLETE_PROCESS.md` - 完整流程文档
- `test_kaipai_workflow.py` - 测试脚本实现

