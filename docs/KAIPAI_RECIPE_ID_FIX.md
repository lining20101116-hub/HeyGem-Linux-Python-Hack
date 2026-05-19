# 开拍 recipe_id 类型修正

## 问题描述

在步骤5（应用配方）时，API返回错误：
```
"msg": "json: cannot unmarshal string into Go struct field .recipe_id of type int64"
```

## 问题原因

`recipe_id` 参数使用了字符串类型 `"WSEC0021"`，但API期望的是 **int64** 类型的数字。

## 数据说明

### WSEC0021 与 recipe_id 的关系

在开拍系统中：
- **WSEC0021**: 是模板的显示ID（字符串），用于前端展示
- **1740048719723189**: 是模板的 recipe_id（整数），用于API调用

从 `docs/开拍data.md` 可以看到正确的数据格式：

**开拍列表API响应**:
```json
{
  "id": "WSEC0021",              // 显示ID（字符串）
  "name": "轻奢白·双语",
  "recipe_id": 1740048719723189  // API使用的ID（整数）
}
```

**配方API请求**:
```json
{
  "recipe_id": 1739532475852190,  // 必须是整数
  ...
}
```

## 解决方案

### 修改前 ❌

```python
# 错误：使用字符串类型
KAIPAI_RECIPE_ID = "WSEC0021"

def __init__(self, video_path: str, recipe_id: str):
    self.recipe_id = recipe_id

payload = {
    "recipe_id": self.recipe_id,  # 会是字符串 "WSEC0021"
    ...
}
```

### 修改后 ✅

```python
# 正确：使用整数类型
KAIPAI_RECIPE_ID = 1740048719723189  # 数字类型的recipe_id (对应模板 WSEC0021)

def __init__(self, video_path: str, recipe_id: int):
    self.recipe_id = recipe_id  # recipe_id 应该是整数类型

payload = {
    "recipe_id": self.recipe_id,  # 整数 1740048719723189
    ...
}
```

## 数据库映射

在 `kaipai_recipes` 表中：
- `recipe_id` (VARCHAR): 存储的是显示ID "WSEC0021"
- `recipe_id` (数据库中需要有对应的数字字段)

实际使用时需要从显示ID映射到API的recipe_id：

```python
# 显示ID → API recipe_id 映射
RECIPE_ID_MAPPING = {
    "WSEC0021": 1740048719723189,
    "WSEC0001": 1739532475852190,
    "WSEC0002": 1719303881507640,
    # ... 其他模板
}
```

## 修改文件

**`test_kaipai_workflow.py`**:
1. ✅ 修改 `KAIPAI_RECIPE_ID` 为整数
2. ✅ 修改 `__init__` 参数类型声明

## 验证

```bash
python test_kaipai_workflow.py
```

预期步骤5的请求：
```json
{
  "recipe_id": 1740048719723189,  // 整数类型 ✓
  "from": "web_editor",
  "text": [...],
  "word_list": [...],
  ...
}
```

## 重要提示

### 在生产代码中的应用

当从数据库读取开拍模板时，需要注意：

1. **前端显示**: 使用 `id` 字段（"WSEC0021"）
2. **API调用**: 使用 `recipe_id` 字段（1740048719723189）

确保数据库中存储了两个字段：
```sql
CREATE TABLE kaipai_recipes (
  id VARCHAR(50),           -- 显示ID "WSEC0021"
  recipe_id BIGINT,         -- API使用的ID 1740048719723189
  name VARCHAR(255),
  ...
);
```

## 总结

- ✅ `recipe_id` 必须是 **int64** 类型的整数
- ✅ 不能使用显示ID（如 "WSEC0021"）
- ✅ 需要从显示ID映射到数字ID
- ✅ JSON序列化时自动保持整数类型

## 参考

- `docs/开拍data.md` - 第28行开拍列表响应体
- `docs/开拍data.md` - 第50行制作请求参数

## 更新时间

2025-10-23

