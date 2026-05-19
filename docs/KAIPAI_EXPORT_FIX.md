# 开拍导出步骤修正

## 修正时间
2025-10-23

## 问题描述

步骤6（导出视频）的响应字段识别错误，使用了错误的参数名称进行步骤7查询。

## 错误分析

### 错误的实现 ❌

**步骤6响应处理**:
```python
# 错误：提取task_id
task_id = result.get('response', {}).get('task_id')
return True, str(task_id)
```

**步骤7查询URL**:
```python
# 错误：使用task_id参数
url = f"https://webapi-action.meitu.com/vm/editor/query_export.json?task_id={task_id}"
```

### 正确的实现 ✅

根据 `docs/开拍data.md` 第102-105行的实际响应：

**导出响应体**:
```json
{
  "meta": {"code": 0},
  "response": {
    "outside_task_id": "kp-1846766370825661-3-1761217641168",
    "record_id": 1846766370825661
  }
}
```

**关键发现**:
1. 响应中返回的是 `outside_task_id`，不是 `task_id`
2. `outside_task_id` 的格式是 `"kp-{record_id}-3-{timestamp}"`

## 修正方案

### 步骤6: 提取 outside_task_id

**修改前** ❌:
```python
task_id = result.get('response', {}).get('task_id')
if not task_id:
    raise Exception("未获取到task_id")
logger.info(f"✓ 导出任务创建成功, task_id: {task_id}")
return True, str(task_id)
```

**修改后** ✅:
```python
# 注意：导出返回的是outside_task_id，不是task_id
outside_task_id = result.get('response', {}).get('outside_task_id')
returned_record_id = result.get('response', {}).get('record_id')

if not outside_task_id:
    raise Exception("未获取到outside_task_id")

logger.info(f"✓ 导出任务创建成功")
logger.info(f"  outside_task_id: {outside_task_id}")
logger.info(f"  record_id: {returned_record_id}")

return True, str(outside_task_id)
```

### 步骤7: 使用 outside_task_id 查询

**修改前** ❌:
```python
def step7_query_export(self, task_id: str) -> Tuple[bool, Optional[str]]:
    url = f"https://webapi-action.meitu.com/vm/editor/query_export.json?task_id={task_id}"
```

**修改后** ✅:
```python
def step7_query_export(self, outside_task_id: str) -> Tuple[bool, Optional[str]]:
    url = f"https://webapi-action.meitu.com/vm/editor/query_export.json?outside_task_id={outside_task_id}"
```

### 主流程: 更新变量名

**修改前** ❌:
```python
success, export_task_id = self.step6_export(...)
success, video_url = self.step7_query_export(export_task_id)
```

**修改后** ✅:
```python
success, outside_task_id = self.step6_export(...)
success, video_url = self.step7_query_export(outside_task_id)
```

## 参数对比

| 步骤 | 参数名 | 类型 | 示例值 |
|------|--------|------|--------|
| 步骤5响应 | `task_id` | UUID | `"55eb6cf1-d0ac-48f5-af45-b21454ba141e"` |
| **步骤6响应** | **`outside_task_id`** | **字符串** | **`"kp-1846766370825661-3-1761217641168"`** |
| 步骤6响应 | `record_id` | 整数 | `1846766370825661` |

## outside_task_id 格式

```
kp-{record_id}-{type}-{timestamp}

例如:
kp-1846766370825661-3-1761217641168
│  │                  │ │            
│  └─ record_id       │ └─ 时间戳    
└─ 前缀 "kp"         └─ 类型标识 "3"
```

## 修改的文件

### `test_kaipai_workflow.py`

**修改内容**:
1. ✅ `step6_export()` - 修改响应提取逻辑，提取 `outside_task_id`
2. ✅ `step7_query_export()` - 修改参数名和查询URL
3. ✅ `run()` - 更新变量名 `export_task_id` → `outside_task_id`

**修改行数**: ~15行

## 验证

```bash
# 语法检查
python -m py_compile test_kaipai_workflow.py

# 运行测试
python test_kaipai_workflow.py
```

## 影响范围

- ✅ 测试脚本: `test_kaipai_workflow.py` - 已修正
- ⚠️ 生产代码: `kaipai_workflow.py` - 需要同步修正

## 后续任务

需要将此修正同步到生产代码 `kaipai_workflow.py` 中：

```python
# 在 kaipai_workflow.py 的步骤6中
# 修改提取响应字段的逻辑
outside_task_id = result.get('response', {}).get('outside_task_id')

# 在步骤7中
# 修改查询URL参数
url = f"...query_export.json?outside_task_id={outside_task_id}"
```

## 总结

### 核心修正
- ✅ 步骤6响应字段: `task_id` → `outside_task_id`
- ✅ 步骤7查询参数: `task_id` → `outside_task_id`
- ✅ 参数传递: 统一使用 `outside_task_id`

### 重要提示
导出API的响应字段与其他步骤不同：
- 步骤5（formula）返回: `task_id` (UUID格式)
- 步骤6（export）返回: `outside_task_id` (kp-xxx格式)

不要混淆这两个字段！

## 参考文档

- `docs/开拍data.md` 第79-105行 - 导出请求和响应示例
- `test_kaipai_workflow.py` - 完整实现

## 更新日志

**2025-10-23**
- ✅ 识别并修正 outside_task_id 问题
- ✅ 更新步骤6和步骤7的实现
- ✅ 更新主流程变量传递
- ✅ 语法检查通过

