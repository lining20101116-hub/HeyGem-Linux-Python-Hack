# 开拍导出Resources提取完善

## 更新时间
2025-10-23

## 问题描述

步骤6导出时返回"Invalid parameter"错误，经检查发现resources提取不完整：
- fonts=0
- materials=0
- customs=2

## 根本原因

resources的提取逻辑不完善，只从`material_list`提取了部分资源，但实际上还需要从`formula`本身提取更多信息。

## Resources结构

### 完整的resources应包含4类资源：

```json
{
  "fonts": [...],      // 字体文件
  "medias": [...],     // 视频/图片文件
  "materials": [...],  // 素材（字幕样式、动画等）
  "customs": [...]     // 音频文件
}
```

### 每个资源的格式

```json
// fonts
{"id": "1727590774921888", "url": "https://...", "name": "FontName"}

// medias
{"id": "17612136652674", "url": "https://..."}

// materials
{"id": "605001428", "url": "https://..."}

// customs
{"id": "17612136652685", "url": "https://..."}
```

## 资源来源

### 1. 从 material_list 提取

#### font_list → fonts
```python
for font in material_list['font_list']:
    font_id = font.get('id') or font.get('id_str', '')
    resources_data['fonts'].append({
        "id": str(font_id),
        "url": font.get('zip_url', ''),
        "name": font.get('postscript_name', '') or font.get('name', '')
    })
```

#### art_font_list → materials
```python
for material in material_list['art_font_list']:
    material_id = material.get('id') or material.get('id_str', '')
    resources_data['materials'].append({
        "id": str(material_id),
        "url": material.get('zip_url', '')
    })
```

#### text_animation_list → materials
```python
for anim in material_list['text_animation_list']:
    anim_id = anim.get('id') or anim.get('id_str', '')
    resources_data['materials'].append({
        "id": str(anim_id),
        "url": anim.get('zip_url', '')
    })
```

#### sound_effect_list → customs
```python
for sound in material_list['sound_effect_list']:
    sound_id = sound.get('id') or sound.get('id_str', '')
    resources_data['customs'].append({
        "id": str(sound_id),
        "url": sound.get('url', '')
    })
```

#### background_music_list → customs
```python
for music in material_list['background_music_list']:
    music_id = music.get('id') or music.get('id_str', '')
    resources_data['customs'].append({
        "id": str(music_id),
        "url": music.get('url', '')
    })
```

### 2. 从 formula 提取

#### bubbles → materials
每个bubble的material_id需要添加到materials：

```python
for bubble in formula_data['bubbles']:
    material_id = bubble.get('material_id')
    # 从material_list中查找对应的URL
```

#### bubble.animations → materials
动画素材也需要添加：

```python
for anim in bubble['animations']:
    if 'opening' in anim:
        opening_material_id = anim['opening'].get('material_id')
        # 从material_list.text_animation_list中查找
```

#### medias → medias
视频文件信息：

```python
for media in formula_data['medias']:
    material_library_id = media.get('material_library_id')
    resource_url = media.get('resource_url', '')
    # 处理相对路径
    if resource_url.startswith('/'):
        resource_url = f"https://action-web.meitudata.com{resource_url}"
```

#### musics → customs
音频文件信息：

```python
for music in formula_data['musics']:
    material_id = music.get('material_id')
    resource_url = music.get('resource_url', '')
    # 处理相对路径并区分不同类型
```

## URL路径处理

### 相对路径补全规则

```python
if resource_url.startswith('/'):
    if '.mp3' in resource_url or 'music' in resource_url:
        # 音乐文件
        resource_url = f"https://music.meitu.com/material{resource_url}"
    elif '.wav' in resource_url:
        # 音频文件
        resource_url = f"https://action-web.meitudata.com{resource_url}"
    else:
        # 其他文件
        resource_url = f"https://action-web.meitudata.com{resource_url}"
```

## 去重逻辑

由于资源可能在多个地方出现，需要去重：

```python
# 去重示例
existing_material_ids = {m['id'] for m in resources_data['materials']}
for item in new_items:
    item_id = str(item['id'])
    if item_id not in existing_material_ids:
        resources_data['materials'].append(item)
        existing_material_ids.add(item_id)
```

## Formula数据清理

导出的formula需要清理：

```python
export_formula = dict(formula_data)

# 移除不需要的字段
export_formula.pop('material_list', None)
export_formula.pop('status', None)

# 添加必需字段
if 'version' not in export_formula:
    export_formula['version'] = 209
if 'minimum_supported_version' not in export_formula:
    export_formula['minimum_supported_version'] = 0
if 'platform' not in export_formula:
    export_formula['platform'] = ''
if 'app_version' not in export_formula:
    export_formula['app_version'] = ''
```

## 完整提取流程

```
1. 初始化空的resources结构
   ↓
2. 从material_list提取基础资源
   - fonts, art_font_list, text_animation_list
   - sound_effect_list, background_music_list
   ↓
3. 从formula.bubbles提取素材ID
   - material_id
   - animation material_id
   ↓
4. 从formula.medias提取视频
   - material_library_id, resource_url
   ↓
5. 从formula.musics提取音频
   - material_id, resource_url
   ↓
6. 去重并处理相对路径
   ↓
7. 构建完整的payload
```

## 调试输出

增加了详细的日志输出：

```python
logger.info(f"resources包含: fonts={len(fonts)}, materials={len(materials)}, customs={len(customs)}, medias={len(medias)}")

if resources_data['fonts']:
    logger.info(f"fonts示例: {resources_data['fonts'][0]}")
if resources_data['materials']:
    logger.info(f"materials示例: {resources_data['materials'][0]}")
if resources_data['customs']:
    logger.info(f"customs示例: {resources_data['customs'][0]}")
```

## 修改的文件

**`test_kaipai_workflow.py`**:
- ✅ 增强font_list提取逻辑（添加id_str支持）
- ✅ 增强art_font_list提取逻辑
- ✅ 新增text_animation_list提取
- ✅ 新增sound_effect_list提取
- ✅ 增强background_music_list提取
- ✅ 新增bubbles素材提取
- ✅ 新增bubble.animations提取
- ✅ 新增medias提取
- ✅ 新增musics提取（带去重）
- ✅ 添加相对路径处理
- ✅ 添加formula数据清理
- ✅ 添加调试日志输出

**修改行数**: ~100行

## 验证方法

运行测试后检查日志：

```bash
python test_kaipai_workflow.py

# 应该看到
resources包含: fonts=2, materials=4, customs=3, medias=1
fonts示例: {'id': '1727590774921888', 'url': '...', 'name': '...'}
materials示例: {'id': '605001428', 'url': '...'}
customs示例: {'id': '17612136652685', 'url': '...'}
```

## 总结

### 修正内容
- ✅ 完善从material_list的资源提取
- ✅ 新增从formula的资源提取
- ✅ 添加资源去重机制
- ✅ 处理相对路径URL
- ✅ 清理formula数据
- ✅ 添加详细调试日志

### 关键改进
1. **双重来源**: 同时从material_list和formula提取
2. **完整覆盖**: 覆盖所有4类资源
3. **路径处理**: 正确补全相对路径
4. **数据清理**: 移除不需要的字段
5. **去重机制**: 避免重复资源

## 参考文档

- `docs/开拍data.md` 第98行 - 导出请求resources结构
- `docs/开拍data.md` 第77行 - formula_data结构

## 更新日志

**2025-10-23**
- ✅ 识别resources提取不完整问题
- ✅ 完善提取逻辑
- ✅ 添加双重来源提取
- ✅ 添加去重和路径处理
- ✅ 语法检查通过

