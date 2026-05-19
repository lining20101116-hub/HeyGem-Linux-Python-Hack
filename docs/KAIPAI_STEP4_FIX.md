# 开拍步骤4修复文档

## 问题描述

在测试开拍流程时，步骤4（提交视频）一直失败，返回错误代码 `10101: 请上传有效视频`。

## 根本原因

提交视频API的请求参数格式错误。

### 错误的参数格式

```json
{
  "source": "/web_video/xxx.mp4",
  "from": "web_editor"
}
```

或

```json
{
  "source": "web_video/xxx.mp4",
  "from": "web_editor"
}
```

### 正确的参数格式

```json
{
  "url": "https://action-web.meitudata.com/web_video/xxx.mp4",
  "file_name": "mixed_video",
  "from": "web_editor"
}
```

## 关键发现

1. **字段名变更**：从 `source` 改为 `url`
2. **新增字段**：必须包含 `file_name` 参数
3. **值的格式**：必须使用完整的URL，而不是key路径

## 修复内容

### 1. 修复 `kaipai_workflow.py`

#### 修改步骤3：返回完整的视频数据

**修改前**：
```python
def step3_upload(self, video_path: str, policy_data: Dict) -> Tuple[bool, Optional[str]]:
    # ...上传逻辑...
    logger.info(f"视频上传成功, key: {key}")
    return True, key  # 只返回key
```

**修改后**：
```python
def step3_upload(self, video_path: str, policy_data: Dict) -> Tuple[bool, Optional[Dict]]:
    # ...上传逻辑...
    # 解析上传响应获取URL
    upload_result = response.json()
    video_url = upload_result.get('data') or upload_result.get('url')
    
    logger.info(f"视频上传成功")
    logger.info(f"  key: {key}")
    logger.info(f"  url: {video_url}")
    
    return True, {"key": key, "url": video_url}  # 返回完整数据
```

#### 修改步骤4：使用正确的参数格式

**修改前**：
```python
def step4_submit(self, video_key: str) -> Tuple[bool, Optional[str]]:
    payload = {
        "source": "/" + video_key,
        "from": "web_editor"
    }
```

**修改后**：
```python
def step4_submit(self, video_data: Dict) -> Tuple[bool, Optional[str]]:
    # 使用正确的参数格式：url 和 file_name
    video_url = video_data['url']
    payload = {
        "url": video_url,
        "file_name": "mixed_video",
        "from": "web_editor"
    }
```

#### 修改execute方法：更新参数传递

**修改前**：
```python
success, video_key = self.step3_upload(video_path, policy_data)
# ...
success, record_id = self.step4_submit(video_key)
```

**修改后**：
```python
success, video_data = self.step3_upload(video_path, policy_data)
# ...
success, record_id = self.step4_submit(video_data)
```

### 2. 更新 `test_kaipai_workflow.py`

测试脚本中也应用了相同的修复。

## 测试结果

### 修复前
```
响应状态码: 200
响应内容: {
  "meta": {
    "code": 10101,
    "msg": "请上传有效视频。"
  }
}
```

### 修复后
```
响应状态码: 200
响应内容: {
  "meta": {
    "code": 0,
    "msg": "",
    "error": ""
  },
  "response": {
    "record_id": 1846760672857571
  }
}
```

✅ **成功获取 record_id！**

## API参数说明

### 提交视频API

**端点**：`https://webapi-action.meitu.com/vm/editor/submit.json`

**方法**：POST

**请求头**：
```javascript
{
  'Accept': 'application/json, text/plain, */*',
  'Access-Token': '<access_token>',
  'Content-Type': 'application/json',
  'Origin': 'https://www.kaipai.com',
  'Referer': 'https://www.kaipai.com/'
}
```

**Cookies**：
```javascript
{
  '__mt_web_client_id__': '<client_id>',
  '__mt_uid__': '<uid>',
  '__mt_web_access_token__': '<web_access_token>'
}
```

**请求体**：
```json
{
  "url": "https://action-web.meitudata.com/web_video/xxx.mp4",
  "file_name": "mixed_video",
  "from": "web_editor"
}
```

**响应**（成功）：
```json
{
  "meta": {
    "code": 0,
    "msg": "",
    "error": ""
  },
  "response": {
    "record_id": 1846760672857571
  }
}
```

## 影响范围

- ✅ `kaipai_workflow.py` - 主要工作流文件
- ✅ `test_kaipai_workflow.py` - 测试脚本
- ✅ 所有使用开拍流程的功能（分组混剪等）

## 后续步骤

虽然步骤4已经成功，但测试显示视频处理时间可能较长（超过5分钟）。建议：

1. **增加超时时间**：从60次（5分钟）增加到120次（10分钟）
2. **优化日志输出**：只在关键节点打印日志，避免日志过多
3. **添加容错机制**：即使等待超时，也应该保存record_id继续后续步骤

已在测试脚本中实现这些优化。

## 验证方法

运行测试脚本：
```bash
cd /mnt/public/HeyGem-Linux-Python-Hack
python test_kaipai_workflow.py
```

或通过API触发分组混剪合成并选择开拍模板：
```bash
curl -X POST "http://localhost:8880/api/grouped_mix_videos/{uuid}/synthesize" \
  -H "Cookie: access_token=YOUR_TOKEN"
```

## 总结

- ✅ 问题已修复
- ✅ 参数格式已更正
- ✅ 测试验证通过
- ✅ 代码已更新

开拍流程的步骤1-4现在可以正常工作！🎉

