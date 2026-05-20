# 修复分组混剪API返回开拍信息

## 问题
访问 `http://localhost:8880/api/grouped_mix_videos?skip=0&limit=20` 没有返回开拍模板相关信息（`use_kaipai` 和 `kaipai_recipe_id` 字段）。

## 修复日期
2025-10-23

## 修复内容

### 1. 后端API修复 (`api/group_api.py`)

**问题位置**：`GET /api/grouped_mix_videos` 接口

**修复前**：
```python
return {
    "code": 200,
    "data": [
        {
            "id": gmv.id,
            "name": gmv.name,
            # ... 其他字段
            "wanggan_template": gmv.wanggan_template,
            "status": gmv.status,
            # 缺少 use_kaipai 和 kaipai_recipe_id
        }
        for gmv in grouped_mix_videos
    ]
}
```

**修复后**：
```python
return {
    "code": 200,
    "data": [
        {
            "id": gmv.id,
            "name": gmv.name,
            # ... 其他字段
            "wanggan_template": gmv.wanggan_template,
            "use_kaipai": gmv.use_kaipai,          # ✅ 新增
            "kaipai_recipe_id": gmv.kaipai_recipe_id,  # ✅ 新增
            "status": gmv.status,
        }
        for gmv in grouped_mix_videos
    ]
}
```

### 2. 前端显示优化

#### 2.1 新增辅助函数 (`templates/user_grouped_mix_videos.html` 和 `templates/admin_grouped_mix_videos.html`)

```javascript
function getKaipaiTemplateName(kaipaiRecipeId) {
    if (!kaipaiRecipeId) return '-';
    const template = wangganTemplates.find(t => t.recipe_id === kaipaiRecipeId);
    return template ? template.recipe_name : kaipaiRecipeId;
}
```

**功能说明**：
- 根据 `kaipai_recipe_id` 查找对应的模板名称
- 如果未设置模板ID，返回 '-'
- 如果找到模板，返回模板名称
- 如果找不到模板（可能模板已被删除），返回模板ID

#### 2.2 更新表格显示

**修复前**：
```javascript
<td>${video.wanggan_template || '-'}</td>
```

**修复后**：
```javascript
<td>${getKaipaiTemplateName(video.kaipai_recipe_id)}</td>
```

#### 2.3 更新详情对话框

**修复前**：
```javascript
<p><strong>网感模板：</strong>${video.wanggan_template || '未使用'}</p>
```

**修复后**：
```javascript
<p><strong>网感模板：</strong>${getKaipaiTemplateName(video.kaipai_recipe_id) === '-' ? '未使用' : getKaipaiTemplateName(video.kaipai_recipe_id)}</p>
```

## 效果

### API返回示例

**修复后的API响应**：
```json
{
    "code": 200,
    "data": [
        {
            "id": 1,
            "name": "测试混剪",
            "grouped_mix_uuid": "xxx-xxx-xxx",
            "grouped_task_uuid": "task-uuid",
            "grouped_task_name": "分组任务1",
            "material_group_uuid": "material-uuid",
            "material_group_name": "素材分组1",
            "material_order": "sequential",
            "custom_material_order": null,
            "material_ratio": "0.7",
            "wanggan_template": null,
            "use_kaipai": "true",
            "kaipai_recipe_id": "recipe123",
            "status": "new",
            "output_file_path": null,
            "error_reason": null,
            "created_time": "2025-10-23T10:00:00",
            "updated_time": "2025-10-23T10:00:00",
            "owner": null
        }
    ],
    "pagination": {
        "total": 1,
        "skip": 0,
        "limit": 20,
        "has_more": false
    }
}
```

### 前端显示效果

- ✅ 表格中的"网感模板"列现在显示实际的模板名称（如"城市街景"）而不是空值
- ✅ 详情对话框正确显示模板名称或"未使用"
- ✅ 编辑对话框正确预选当前使用的模板

## 相关字段说明

| 字段名 | 类型 | 说明 | 示例值 |
|--------|------|------|--------|
| `wanggan_template` | string/null | 旧字段，保留兼容性 | null |
| `use_kaipai` | string | 是否使用开拍模板 | "true" / "false" |
| `kaipai_recipe_id` | string/null | 开拍模板ID | "recipe123" |

## 数据流程

```
1. 用户访问分组混剪列表页面
   ↓
2. 前端调用 GET /api/grouped_mix_videos
   ↓
3. 后端返回包含 use_kaipai 和 kaipai_recipe_id 的数据
   ↓
4. 前端根据 kaipai_recipe_id 查找模板名称
   ↓
5. 显示模板名称或"-"（未使用）
```

## 测试验证

### 1. API测试
```bash
# 获取分组混剪列表
curl -X GET "http://localhost:8880/api/grouped_mix_videos?skip=0&limit=20" \
  -H "Cookie: access_token=YOUR_TOKEN"

# 验证响应中包含以下字段：
# - use_kaipai
# - kaipai_recipe_id
```

### 2. 前端测试
1. 访问 `http://localhost:8880/user/grouped_mix_videos`
2. 查看表格中的"网感模板"列
3. 应该显示：
   - 实际模板名称（如"城市街景"）
   - 或 "-"（表示未使用模板）

### 3. 编辑测试
1. 点击"编辑"按钮
2. 网感模板下拉框应该正确预选当前使用的模板
3. 修改模板后保存
4. 列表应该更新显示新的模板名称

## 相关文件

### 修改的文件
- ✅ `api/group_api.py` - 添加 API 返回字段
- ✅ `templates/user_grouped_mix_videos.html` - 添加模板名称查找函数和更新显示
- ✅ `templates/admin_grouped_mix_videos.html` - 同步用户页面修改

### 相关文档
- `docs/GROUPED_MIX_EDIT_FEATURE.md` - 编辑功能文档
- `docs/KAIPAI_INTEGRATION_SUMMARY.md` - 开拍集成总览
- `docs/KAIPAI_UI_GUIDE.md` - 开拍UI使用指南

## 总结

✅ **问题已修复**：
1. API现在返回完整的开拍模板信息（`use_kaipai` 和 `kaipai_recipe_id`）
2. 前端正确显示开拍模板名称
3. 编辑功能正确处理模板选择

✅ **向后兼容**：
- 保留了 `wanggan_template` 字段以保持向后兼容
- 新代码优先使用 `kaipai_recipe_id` 字段

✅ **用户体验**：
- 用户可以清楚地看到每个混剪任务使用的模板
- 模板显示为可读的名称而不是ID
- 未使用模板时显示"-"而不是空白或null

