# 开拍查询状态API修正

## 问题描述

在 `kaipai/submit_api.py` 中，查询编辑器状态的API URL不正确。

## 错误的URL ❌

```python
api_url = f"https://webapi-action.meitu.com/vm/editor/query.json?record_id={record_id}"
```

## 正确的URL ✅

```python
api_url = f"https://webapi-action.meitu.com/vm/editor/status.json?record_id={record_id}"
```

## 修正内容

### 文件：`kaipai/submit_api.py`

**修改前**（第15行）：
```python
api_url = f"https://webapi-action.meitu.com/vm/editor/query.json?record_id={record_id}"
```

**修改后**（第15行）：
```python
api_url = f"https://webapi-action.meitu.com/vm/editor/status.json?record_id={record_id}"
```

## 影响范围

此修复影响以下功能：
- ✅ `kaipai_workflow.py` - 步骤4中的状态轮询
- ✅ 所有使用 `query_editor_status` 函数的代码

## 正确的API端点

**查询编辑器状态**：
- 端点：`https://webapi-action.meitu.com/vm/editor/status.json`
- 方法：GET
- 参数：`record_id`（query string）

**示例请求**：
```
GET https://webapi-action.meitu.com/vm/editor/status.json?record_id=1846760672857571
```

**响应示例**：
```json
{
  "meta": {
    "code": 0,
    "msg": ""
  },
  "response": {
    "record_id": 1846760672857571,
    "init_status": 2,
    "source": "...",
    ...
  }
}
```

## init_status 状态码

- `0`: 初始化中
- `1`: 处理中
- `2`: 处理完成 ✅
- `3`: 处理失败 ❌

## 验证

✅ 语法检查通过
✅ 与测试脚本中的URL保持一致

## 修复时间

2025-10-23

## 相关文档

- `docs/KAIPAI_STEP4_FIX.md` - 步骤4参数修复
- `docs/KAIPAI_WORKFLOW_TEST_REPORT.md` - 完整测试报告

