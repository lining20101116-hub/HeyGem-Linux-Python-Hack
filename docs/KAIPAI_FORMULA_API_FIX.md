# 开拍步骤5配方API修正

## 问题描述

在测试脚本中，步骤5（应用开拍配方）使用的API URL不正确。

## 错误的URL ❌

```python
url = "https://webapi-action.meitu.com/vm/editor/formula.json"
```

## 正确的URL ✅

```python
url = "https://webapi-action.meitu.com/vg/smart_edit_recipe/formula.json"
```

## 修正内容

### 文件：`test_kaipai_workflow.py`

**修改前**（第382行）：
```python
url = "https://webapi-action.meitu.com/vm/editor/formula.json"
```

**修改后**（第382行）：
```python
url = "https://webapi-action.meitu.com/vg/smart_edit_recipe/formula.json"
```

### 文件：`kaipai_workflow.py`

✅ 无需修改，已使用 `send_formula_request` 函数，该函数内部使用正确的URL。

## 参考实现

正确的实现在 `kaipai/formula_api.py` 中：

```python
def send_meitu_request(...):
    url = "https://webapi-action.meitu.com/vg/smart_edit_recipe/formula.json"
    # ...
```

## API端点说明

**应用开拍配方**：
- 端点：`https://webapi-action.meitu.com/vg/smart_edit_recipe/formula.json`
- 方法：POST
- Content-Type：application/json

**请求体示例**：
```json
{
  "recipe_id": "WSEC0021",
  "from": "web_editor",
  "text": [],
  "word_list": [],
  "video_width": 1080,
  "video_height": 2334,
  "source_video_width": 592,
  "source_video_height": 1280,
  "video_duration": 103638,
  "switch_info": {
    "title": 1,
    "music": 1,
    "sound": 1
  }
}
```

## 关键变更

路径从：
- `/vm/editor/formula.json` → `/vg/smart_edit_recipe/formula.json`

## 影响范围

- ✅ `test_kaipai_workflow.py` - 测试脚本步骤5
- ✅ `kaipai_workflow.py` - 已使用正确的函数，无需修改

## 验证

✅ 语法检查通过

## 修复时间

2025-10-23

## 相关文档

- `docs/KAIPAI_STEP4_FIX.md` - 步骤4参数修复
- `kaipai/formula_api.py` - 正确的API实现参考

