# 开拍完整流程文档

## 概述

本文档详细描述了开拍（Kaipai）视频处理的完整流程，包含所有必需的API调用、请求参数和响应数据。

## 完整流程步骤

### 步骤1: 获取签名（Sign）

**接口**: `https://strategy.app.meitudata.com/upload/sign`

**方法**: GET

**参数**:
```json
{
  "type": "video",
  "scene": "web_editor"
}
```

**响应**:
```json
{
  "meta": {"code": 0},
  "response": {
    "auth": "SIGN_VALUE"
  }
}
```

---

### 步骤2: 获取上传策略（Policy）

**接口**: `https://strategy.app.meitudata.com/upload/policy`

**方法**: GET

**参数**:
```json
{
  "auth": "SIGN_VALUE",
  "type": "video"
}
```

**响应**:
```json
{
  "meta": {"code": 0},
  "response": {
    "token": "UPLOAD_TOKEN",
    "key": "FILE_KEY"
  }
}
```

---

### 步骤3: 上传视频（Upload）

**接口**: `http://upload.meitudata.com/api/upload/qiniu`

**方法**: POST (multipart/form-data)

**参数**:
```
- token: UPLOAD_TOKEN
- key: FILE_KEY
- file: 视频文件
```

**响应**:
```json
{
  "data": "https://action-web.meitudata.com/web_video/xxx.mp4"
}
```

---

### 步骤4: 提交视频（Submit）

**接口**: `https://webapi-action.meitu.com/vm/editor/submit.json`

**方法**: POST

**Headers**:
```
Access-Token: YOUR_ACCESS_TOKEN
Content-Type: application/json
Cookie: __mt_web_access_token__=xxx; __mt_web_client_id__=xxx; __mt_uid__=xxx
```

**请求体**:
```json
{
  "url": "https://action-web.meitudata.com/web_video/xxx.mp4",
  "file_name": "mixed_video",
  "from": "web_editor"
}
```

**响应**:
```json
{
  "meta": {"code": 0},
  "response": {
    "record_id": 1846766370825661
  }
}
```

---

### 步骤4.5: 查询视频处理状态并获取音频识别数据（Query）

**接口**: `https://webapi-action.meitu.com/vm/editor/query.json`

**方法**: GET

**参数**:
```
?record_id=1846766370825661
```

**轮询策略**: 每5秒查询一次，直到 `init_status == 2`（处理完成）

**完整响应示例**:
```json
{
  "meta": {"code": 0},
  "response": {
    "record_id": 1846766370825661,
    "file_name": "video_name",
    "duration": 3.864,
    "init_status": 2,  // 0=未开始, 1=处理中, 2=完成, 3=失败
    "media_info": {
      "width": 720,
      "height": 1280,
      "duration": 3.864
    },
    "audio_recognizer_data": {
      "recognizer_result": {
        "text": "你好你是谁,你想干啥。",
        "word_list": [
          {
            "word": "你好你是谁",
            "start_time": 320,
            "end_time": 2540,
            "w_list": [
              {"word": "你", "start_time": 320, "end_time": 520, "speaker": "1"},
              {"word": "好", "start_time": 520, "end_time": 840, "speaker": "1"},
              {"word": "你", "start_time": 1520, "end_time": 1800, "speaker": "1"},
              {"word": "是", "start_time": 1800, "end_time": 2000, "speaker": "1"},
              {"word": "谁", "start_time": 2000, "end_time": 2540, "speaker": "1"}
            ],
            "speaker": "1"
          },
          {
            "word": "你想干啥",
            "start_time": 2800,
            "end_time": 3857,
            "w_list": [
              {"word": "你", "start_time": 2800, "end_time": 3000, "speaker": "1"},
              {"word": "想", "start_time": 3000, "end_time": 3160, "speaker": "1"},
              {"word": "干", "start_time": 3160, "end_time": 3360, "speaker": "1"},
              {"word": "啥", "start_time": 3360, "end_time": 3857, "speaker": "1"}
            ],
            "speaker": "1"
          }
        ]
      }
    }
  }
}
```

**数据处理**:
从 `audio_recognizer_data.recognizer_result` 中提取：
- `text`: 完整文本
- `word_list`: 分句的词语列表（包含时间轴信息）

将 `word_list` 转换为 `text` 数组（用于步骤5）:
```javascript
text_list = []
for item in word_list:
    text_list.append({
        "start": item["start_time"],
        "end": item["end_time"],
        "text": item["word"],
        "type": 0
    })
```

---

### 步骤5: 应用开拍配方（Formula）

**接口**: `https://webapi-action.meitu.com/vg/smart_edit_recipe/formula.json`

**方法**: POST

**Headers**:
```
Access-Token: YOUR_ACCESS_TOKEN
Content-Type: application/json
Cookie: __mt_web_access_token__=xxx; __mt_web_client_id__=xxx; __mt_uid__=xxx
```

**请求体**:
```json
{
  "recipe_id": 1739532475852190,
  "from": "web_editor",
  "text": [
    {"start": 320, "end": 2540, "text": "你好你是谁", "type": 0},
    {"start": 2800, "end": 3857, "text": "你想干啥", "type": 0}
  ],
  "word_list": [
    {
      "word": "你好你是谁",
      "start_time": 320,
      "end_time": 2540,
      "index": 0,
      "w_list": [
        {"word": "你", "start_time": 320, "end_time": 520, "speaker": ""},
        {"word": "好", "start_time": 520, "end_time": 840, "speaker": ""},
        {"word": "你", "start_time": 1520, "end_time": 1800, "speaker": ""},
        {"word": "是", "start_time": 1800, "end_time": 2000, "speaker": ""},
        {"word": "谁", "start_time": 2000, "end_time": 2540, "speaker": ""}
      ],
      "speaker": ""
    },
    {
      "word": "你想干啥",
      "start_time": 2800,
      "end_time": 3857,
      "index": 1,
      "w_list": [
        {"word": "你", "start_time": 2800, "end_time": 3000, "speaker": ""},
        {"word": "想", "start_time": 3000, "end_time": 3160, "speaker": ""},
        {"word": "干", "start_time": 3160, "end_time": 3360, "speaker": ""},
        {"word": "啥", "start_time": 3360, "end_time": 3857, "speaker": ""}
      ],
      "speaker": ""
    }
  ],
  "video_width": 1080,
  "video_height": 1920,
  "source_video_width": 720,
  "source_video_height": 1280,
  "video_duration": 3864,
  "switch_info": {
    "title": 1,
    "music": 1,
    "sound": 1
  }
}
```

**关键参数说明**:
- `recipe_id`: 开拍模板ID（从开拍模板列表获取）
- `text`: 从步骤4.5的 `word_list` 转换而来
- `word_list`: 直接使用步骤4.5获取的 `word_list`
- `video_width`/`video_height`: 目标视频尺寸（通常是1080x1920）
- `source_video_width`/`source_video_height`: 原视频尺寸（从步骤4.5的 `media_info` 获取）
- `video_duration`: 视频时长（毫秒），从步骤4.5获取并转换（秒 * 1000）

**响应**:
```json
{
  "meta": {"code": 0},
  "response": {
    "task_id": "55eb6cf1-d0ac-48f5-af45-b21454ba141e"
  }
}
```

---

### 步骤5.5: 查询配方处理结果（Get Formula Result）

**接口**: `https://webapi-action.meitu.com/vg/smart_edit_recipe/get_formula_result.json`

**方法**: GET

**参数**:
```
?task_id=55eb6cf1-d0ac-48f5-af45-b21454ba141e
```

**轮询策略**: 每5秒查询一次，直到 `status == 1`（处理完成）

**响应**:
```json
{
  "meta": {"code": 0},
  "response": {
    "formula": {
      "version": "",
      "background_effect": {...},
      "base_art_font": {...},
      "base_font": {...},
      "title_list": [...],
      "keyword_list": [...],
      "background_music_list": [...],
      "subtitle": [...],
      "canvas_size_height": 1920,
      "canvas_size_width": 1080,
      "material_list": {...}
    },
    "status": 1  // 0=处理中, 1=完成
  }
}
```

---

## 数据流转关系

```mermaid
graph TD
    A[步骤1: 获取签名] -->|auth| B[步骤2: 获取上传策略]
    B -->|token, key| C[步骤3: 上传视频]
    C -->|video_url| D[步骤4: 提交视频]
    D -->|record_id| E[步骤4.5: 查询视频数据]
    E -->|text_list, word_list, video_info| F[步骤5: 应用配方]
    F -->|task_id| G[步骤5.5: 查询配方结果]
    G -->|formula_data| H[完成]
```

## 关键注意事项

### 1. 音频识别数据的重要性
步骤4.5获取的音频识别数据（`text` 和 `word_list`）是步骤5的必需参数。这些数据包含：
- 视频中的语音内容
- 每个词语的时间轴信息
- 用于生成字幕和同步特效

### 2. 时间单位
- `audio_recognizer_data` 中的时间单位是**毫秒**
- `video_duration` 也是**毫秒**
- 所有时间轴信息必须保持一致

### 3. 视频尺寸
- `source_video_width/height`: 原始上传视频的尺寸
- `video_width/height`: 目标输出视频的尺寸（通常是1080x1920）

### 4. 轮询机制
两个步骤需要轮询：
- **步骤4.5**: 等待视频处理和音频识别完成
- **步骤5.5**: 等待配方应用完成

### 5. 认证信息
需要提供两个token：
- `Access-Token`: HTTP Header
- `__mt_web_access_token__`: Cookie

## 测试脚本使用

```bash
# 运行完整流程测试
python test_kaipai_workflow.py

# 测试将：
# 1. 上传指定的视频文件
# 2. 等待视频处理和音频识别
# 3. 应用指定的开拍模板
# 4. 获取最终的配方数据
```

## 错误处理

### 常见错误

1. **"请上传有效视频"**
   - 原因：步骤4的payload中缺少 `file_name` 参数
   - 解决：确保payload包含 `url` 和 `file_name`

2. **"接口不存在"**
   - 原因：API URL或方法错误
   - 解决：检查URL是否正确，GET/POST方法是否正确

3. **配方应用失败**
   - 原因：缺少音频识别数据或参数格式错误
   - 解决：确保从步骤4.5获取完整的 `text_list` 和 `word_list`

4. **视频处理超时**
   - 原因：视频过大或服务器处理缓慢
   - 解决：增加轮询次数和等待时间

## 后续步骤（待完善）

根据业务需求，可能还需要：
- 步骤6: 导出视频（export）
- 步骤7: 查询导出状态
- 步骤8: 下载最终视频

这些步骤的具体API和参数需要根据实际使用场景进一步确认。

## 更新日志

**2025-10-23**
- ✅ 添加步骤4.5：获取视频处理数据（音频识别数据）
- ✅ 更新步骤5：使用完整的视频数据和音频识别数据
- ✅ 添加步骤5.5：查询配方处理结果
- ✅ 完善所有API的请求参数和响应格式
- ✅ 添加数据流转关系图
- ✅ 补充关键注意事项

## 参考文档

- `docs/开拍data.md`: 原始API抓包数据
- `test_kaipai_workflow.py`: 完整的测试脚本实现
- `kaipai_workflow.py`: 生产环境的工作流实现

