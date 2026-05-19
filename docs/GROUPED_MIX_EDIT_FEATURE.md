# 分组混剪编辑功能实现文档

## 概述
为分组混剪视频管理功能添加了完整的编辑能力，用户可以在视频状态为"新建"或"失败"时修改所有配置，包括网感模板的选择和保存。

## 实现日期
2025-10-23

## 修改内容

### 1. 数据库层 (`database.py`)

#### 新增函数：`update_grouped_mix_video`
```python
def update_grouped_mix_video(db: Session, grouped_mix_uuid: str, 
                            name: str = None,
                            grouped_task_uuid: str = None,
                            material_group_uuid: str = None,
                            material_order: str = None,
                            custom_material_order: str = None,
                            material_ratio: str = None,
                            wanggan_template: str = None,
                            use_kaipai: str = None,
                            kaipai_recipe_id: str = None) -> Optional[GroupedMixVideo]
```

**功能说明**：
- 支持更新分组混剪的所有字段
- 使用可选参数，只更新提供的字段
- 自动更新 `updated_time` 时间戳
- 返回更新后的对象

**支持更新的字段**：
- `name`: 混剪名称
- `grouped_task_uuid`: 分组任务UUID
- `material_group_uuid`: 素材分组UUID
- `material_order`: 素材合成顺序
- `custom_material_order`: 自定义素材顺序
- `material_ratio`: 素材占用比例
- `wanggan_template`: 网感模板（已废弃，保留兼容性）
- `use_kaipai`: 是否使用开拍模板（'true'/'false'）
- `kaipai_recipe_id`: 开拍模板ID

### 2. API层 (`api/group_api.py`)

#### 新增请求模型：`GroupedMixVideoUpdateRequest`
```python
class GroupedMixVideoUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, description="分组混剪名称")
    grouped_task_uuid: Optional[str] = Field(None, description="分组任务UUID")
    material_group_uuid: Optional[str] = Field(None, description="素材分组UUID")
    material_order: Optional[str] = Field(None, description="素材合成顺序")
    custom_material_order: Optional[str] = Field(None, description="自定义素材顺序")
    material_ratio: Optional[str] = Field(None, description="素材占用比例")
    wanggan_template: Optional[str] = Field(None, description="网感模板")
    use_kaipai: Optional[str] = Field(None, description="是否使用开拍模板")
    kaipai_recipe_id: Optional[str] = Field(None, description="开拍模板ID")
```

#### 新增API接口：`PUT /api/grouped_mix_videos/{grouped_mix_uuid}`

**功能说明**：
- 更新指定UUID的分组混剪
- 仅允许更新状态为 'new' 或 'failed' 的任务
- 自动验证权限（用户只能编辑自己的任务，管理员可以编辑所有任务）
- 验证关联资源的存在性和权限

**请求参数**：
- `grouped_mix_uuid`: 路径参数，分组混剪UUID
- `request`: 请求体，包含要更新的字段

**返回示例**：
```json
{
    "code": 200,
    "msg": "分组混剪更新成功",
    "data": {
        "id": 123,
        "grouped_mix_uuid": "xxx-xxx-xxx",
        "name": "更新后的名称",
        "grouped_task_uuid": "task-uuid",
        "material_group_uuid": "material-uuid",
        "status": "new",
        "use_kaipai": "true",
        "kaipai_recipe_id": "recipe123",
        "updated_time": "2025-10-23T14:30:00"
    }
}
```

**错误处理**：
- 404: 分组混剪不存在
- 403: 无权限操作
- 400: 只能编辑状态为'新建'或'失败'的任务
- 404: 关联的分组任务或素材分组不存在

### 3. 前端层

#### 用户页面 (`templates/user_grouped_mix_videos.html`)
#### 管理员页面 (`templates/admin_grouped_mix_videos.html`)

两个页面都进行了相同的修改：

##### 3.1 新增编辑按钮
在操作列中为状态为 'new' 或 'failed' 的任务添加编辑按钮：

```html
${video.status === 'new' || video.status === 'failed' ? `
    <button class="btn btn-sm btn-outline-warning" onclick="editGroupedMixVideo('${video.grouped_mix_uuid}')">
        <i class="bi bi-pencil"></i> 编辑
    </button>
` : ''}
```

##### 3.2 新增编辑模态框
完整的编辑表单，包含所有字段：
- 混剪名称
- 分组任务选择
- 素材分组选择
- 素材合成顺序（顺序/倒序/随机/自定义）
- 自定义素材顺序（当选择"自定义"时显示）
- 素材占用比例
- **网感模板选择**（从开拍模板API加载）

##### 3.3 JavaScript函数

**`editGroupedMixVideo(groupedMixUuid)`**
- 根据UUID查找视频数据
- 填充编辑表单的所有字段
- 特别处理网感模板下拉框，正确显示当前选中的模板
- 显示编辑模态框

**`handleEditGroupedMixVideo(e)`**
- 提交编辑表单
- 自动处理 `use_kaipai` 和 `kaipai_recipe_id` 字段
  - 如果选择了模板：`use_kaipai='true'`, 设置 `kaipai_recipe_id`
  - 如果未选择模板：`use_kaipai='false'`, `kaipai_recipe_id=null`
- 发送PUT请求到 `/api/grouped_mix_videos/{uuid}`
- 成功后刷新列表，失败时显示错误信息

**事件监听器**
- 为编辑表单的素材顺序下拉框添加change事件
- 当选择"自定义"时显示自定义顺序输入框

## 功能特点

### 1. 完整的网感模板支持
- ✅ 创建时可以选择网感模板
- ✅ 编辑时可以修改网感模板
- ✅ 网感模板选择会正确保存到数据库
- ✅ 编辑时会正确显示当前选中的模板
- ✅ 支持"不使用网感模板"选项

### 2. 权限控制
- 普通用户只能编辑自己的分组混剪
- 管理员可以编辑所有分组混剪
- 只能编辑状态为"新建"或"失败"的任务

### 3. 数据验证
- 前端表单验证（必填字段、格式验证）
- 后端API验证（资源存在性、权限检查）
- 关联资源验证（分组任务、素材分组）

### 4. 用户体验
- 编辑按钮只在可编辑的任务上显示
- 表单自动填充当前值
- 素材顺序改变时自动显示/隐藏自定义顺序输入框
- 操作成功/失败有明确的提示信息

## 测试建议

### 1. 功能测试
```bash
# 测试场景1: 创建分组混剪并选择网感模板
1. 打开 /user/grouped_mix_videos
2. 点击"创建分组混剪"
3. 填写表单，选择一个网感模板
4. 提交后验证数据库中 use_kaipai='true' 且 kaipai_recipe_id 正确

# 测试场景2: 编辑分组混剪并修改网感模板
1. 找到一个状态为"新建"的分组混剪
2. 点击"编辑"按钮
3. 修改网感模板选择
4. 提交后验证数据库中的模板ID已更新

# 测试场景3: 权限控制
1. 用普通用户登录
2. 尝试编辑其他用户的分组混剪
3. 应该返回403错误

# 测试场景4: 状态限制
1. 找到一个状态为"处理中"的分组混剪
2. 应该看不到编辑按钮
3. 如果直接调用API尝试编辑，应该返回400错误
```

### 2. 数据验证测试
```bash
# 测试必填字段
curl -X PUT http://localhost:8880/api/grouped_mix_videos/{uuid} \
  -H "Content-Type: application/json" \
  -d '{}'

# 测试网感模板更新
curl -X PUT http://localhost:8880/api/grouped_mix_videos/{uuid} \
  -H "Content-Type: application/json" \
  -d '{"use_kaipai": "true", "kaipai_recipe_id": "recipe123"}'

# 测试取消网感模板
curl -X PUT http://localhost:8880/api/grouped_mix_videos/{uuid} \
  -H "Content-Type: application/json" \
  -d '{"use_kaipai": "false", "kaipai_recipe_id": null}'
```

## 数据库Schema确认

确保数据库表 `grouped_mix_videos` 包含以下字段：
```sql
ALTER TABLE grouped_mix_videos
ADD COLUMN IF NOT EXISTS kaipai_recipe_id VARCHAR(255) NULL,
ADD COLUMN IF NOT EXISTS use_kaipai VARCHAR(10) NOT NULL DEFAULT 'false';
```

## 相关文件

### 后端
- `database.py` - 新增 `update_grouped_mix_video` 函数
- `api/group_api.py` - 新增 `GroupedMixVideoUpdateRequest` 和 PUT 接口

### 前端
- `templates/user_grouped_mix_videos.html` - 用户编辑界面
- `templates/admin_grouped_mix_videos.html` - 管理员编辑界面

### 文档
- `docs/GROUPED_MIX_EDIT_FEATURE.md` - 本文档
- `docs/KAIPAI_INTEGRATION_SUMMARY.md` - 开拍集成总览
- `docs/KAIPAI_UI_GUIDE.md` - 开拍UI使用指南

## 已知问题

无

## 未来改进

1. 考虑添加批量编辑功能
2. 考虑添加编辑历史记录
3. 考虑添加更多的验证规则（如素材比例范围检查）
4. 考虑添加编辑预览功能

## 结论

分组混剪编辑功能已完整实现，包括：
- ✅ 数据库层更新函数
- ✅ API层更新接口
- ✅ 前端编辑界面
- ✅ 网感模板的创建和编辑支持
- ✅ 权限控制和数据验证
- ✅ 用户友好的交互体验

所有修改已通过语法检查，可以进行功能测试。

