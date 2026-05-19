# 开拍配置界面使用指南

## 📋 功能概述

开拍配置管理界面用于配置开拍API的访问凭证，并同步开拍模板到本地数据库。

## 🎯 使用流程

### 1. 添加开拍配置

**访问路径**: 管理员菜单 → 开拍配置

**操作步骤**:
1. 点击 **"添加配置"** 按钮
2. 填写以下信息：
   - **Access-Token**: 从开拍平台获取的API访问令牌
   - **__mt_web_access_token__**: 从开拍平台Cookie中获取的认证令牌
   - **配置描述**: (可选) 用于标识此配置的用途，如"生产环境"、"测试环境"等
   - **启用此配置**: 勾选后此配置将被激活使用
3. 点击 **"保存配置"**

**注意事项**:
- 只能有一个配置处于启用状态
- 启用新配置将自动禁用其他配置
- Access Token 和 MT Web Access Token 都是必填项

### 2. 同步开拍模板

**访问路径**: 管理员菜单 → 网感设置

**操作步骤**:
1. 确保已在"开拍配置"中添加并启用了有效配置
2. 在网感设置页面，点击 **"同步开拍模板"** 按钮（橙色按钮）
3. 确认同步对话框
4. 等待同步完成（系统将显示同步结果）

**同步结果**:
- 成功：显示 "同步成功！共同步 X 个开拍模板"
- 失败：显示错误原因（如：未找到激活的配置、API调用失败等）

### 3. 查看模板库

**访问路径**: 管理员菜单 → 开拍配置

**操作步骤**:
1. 点击 **"查看模板库"** 按钮
2. 查看已同步的开拍模板列表
   - 模板ID
   - 模板名称
   - 缩略图
   - 类型
   - 付费类型
   - 同步时间

**注意**: 模板库需要先进行同步才会有数据

### 4. 使用开拍模板

在创建分组混剪时，可以选择使用开拍模板：

1. 访问: 分组混剪管理 → 创建混剪
2. 勾选 **"使用开拍模板"**
3. 从下拉列表中选择已同步的开拍模板
4. 创建混剪任务

**处理流程**:
1. 先完成常规的数字人+素材混剪
2. 将混剪结果上传到开拍平台
3. 应用选定的开拍模板进行处理
4. 下载开拍处理后的最终视频

## 🎨 界面说明

### 开拍配置页面

![开拍配置页面](功能区域说明)

**页面按钮**:
- **刷新**: 重新加载配置列表
- **添加配置**: 打开新增配置对话框
- **查看模板库**: 查看已同步的开拍模板

**配置列表**:
- **ID**: 配置记录的唯一标识
- **Access Token**: API访问令牌（截断显示）
- **MT Web Access Token**: Web认证令牌（截断显示）
- **描述**: 配置说明
- **启用状态**: 
  - 🟢 已启用 - 当前激活使用的配置
  - ⚪ 未启用 - 未激活的配置
- **创建时间**: 配置添加时间
- **操作**: 
  - ✏️ 编辑 - 修改配置
  - 🗑️ 删除 - 删除配置

### 网感设置页面（同步按钮）

**同步开拍模板按钮**: 
- 位置：网感设置页面顶部，搜索框和刷新按钮之间
- 颜色：橙色（警示色）
- 图标：云下载图标
- 功能：触发开拍模板同步操作

## ⚙️ API端点

### 配置管理
- `GET /api/kaipai/configs` - 获取所有配置
- `GET /api/kaipai/configs/active` - 获取激活的配置
- `POST /api/kaipai/configs` - 创建配置
- `PUT /api/kaipai/configs/{id}` - 更新配置
- `DELETE /api/kaipai/configs/{id}` - 删除配置

### 模板管理
- `GET /api/kaipai/recipes` - 获取模板列表
- `POST /api/kaipai/recipes/sync` - 同步模板

## 🔧 技术细节

### 数据库表

**kaipai_configs** - 开拍配置表
```sql
- id: INT (主键)
- access_token: TEXT (Access-Token)
- mt_web_access_token: TEXT (__mt_web_access_token__)
- is_active: ENUM('true', 'false') (是否启用)
- description: VARCHAR(500) (配置描述)
- created_time: DATETIME (创建时间)
- updated_time: DATETIME (更新时间)
```

**kaipai_recipes** - 开拍模板表
```sql
- id: INT (主键)
- recipe_id: VARCHAR(100) (开拍配方ID，唯一)
- recipe_name: VARCHAR(200) (配方名称)
- thumbnail: VARCHAR(500) (缩略图URL)
- change_vertical_thumbnail: VARCHAR(500) (竖版缩略图)
- dynamic_thumbnail: VARCHAR(500) (动态缩略图)
- recipe_type: INT (类型)
- pay_type: INT (付费类型: 0=免费, 1=付费)
- is_fill_light: INT (是否补光)
- is_cutout: INT (是否抠图)
- theme_color_list: TEXT (主题颜色，JSON格式)
- ext_data: TEXT (扩展数据，JSON格式)
- created_time: DATETIME (创建时间)
- updated_time: DATETIME (更新时间)
```

### 同步服务

**自动同步**:
- 应用启动时自动执行一次
- 后台定时任务（如果配置）

**手动同步**:
- 通过网感设置页面的"同步开拍模板"按钮触发
- API: `POST /api/kaipai/recipes/sync`

## 🐛 常见问题

### Q1: 点击同步按钮提示"未找到激活的开拍配置"？
**A**: 请先在"开拍配置"页面添加配置并勾选"启用此配置"。

### Q2: 同步失败提示API调用错误？
**A**: 检查以下几点：
1. Access Token 和 MT Web Access Token 是否正确
2. Token 是否已过期
3. 网络连接是否正常
4. 开拍平台服务是否正常

### Q3: 如何获取Access Token？
**A**: 
1. 登录开拍平台
2. 打开浏览器开发者工具(F12)
3. 切换到Network标签
4. 刷新页面或执行操作
5. 找到请求头中的`Access-Token`字段

### Q4: 如何获取__mt_web_access_token__？
**A**:
1. 登录开拍平台
2. 打开浏览器开发者工具(F12)
3. 切换到Application/存储 → Cookies
4. 找到`__mt_web_access_token__`字段并复制其值

### Q5: 同步后模板库是空的？
**A**: 可能的原因：
1. 同步未成功完成
2. 开拍平台返回的模板列表为空
3. 数据库写入失败（查看日志）

### Q6: 可以添加多个配置吗？
**A**: 可以，但只能启用一个。多个配置用于在不同环境（测试/生产）或账号之间切换。

## 📊 操作记录

系统会记录以下操作日志：
- 配置的创建、更新、删除
- 模板同步的触发和结果
- API调用的成功/失败

可在服务器日志中查看详细信息。

## 🔗 相关文档

- [KAIPAI_INTEGRATION_SUMMARY.md](./KAIPAI_INTEGRATION_SUMMARY.md) - 开拍集成技术文档
- [AUTO_LOGIN_REDIRECT.md](./AUTO_LOGIN_REDIRECT.md) - 自动登录重定向
- [PAGE_REDIRECT_ON_UNAUTHORIZED.md](./PAGE_REDIRECT_ON_UNAUTHORIZED.md) - 页面未授权重定向

## 🎉 更新日志

**v1.0.0** (2025-10-23)
- ✅ 创建开拍配置管理界面
- ✅ 在网感设置添加同步按钮
- ✅ 实现手动触发模板同步
- ✅ 添加模板库查看功能
- ✅ 在导航菜单添加"开拍配置"入口

