# 开拍导出调试分析

## 更新时间
2025-10-23

## 问题描述

开拍导出API返回"Invalid parameter"错误，需要对比成功示例找出差异。

## 成功示例分析

### 成功的导出请求结构

```json
{
  "record_id": 1846771822505274,
  "formula": "{\"version\":209,\"minimum_supported_version\":0,\"platform\":\"\",\"app_version\":\"\",\"canvas_ratio\":0,\"canvas_size_width\":1080,\"canvas_size_height\":1920,\"canvas_apply_all\":false,\"filter_apply_all\":false,\"transition_apply_all\":false,\"color_apply_all\":false,\"opening_animation_apply_all\":false,\"ending_animation_apply_all\":false,\"group_animation_apply_all\":false,\"topic_material_id\":0,\"arkernel_bundle_path\":\"\",\"timeline_duration\":0,\"timeline_mode\":0,\"transition_start_percent\":0,\"medias\":[{\"duration\":3864,\"in_Xduration\":0,\"out_Xduration\":0,\"file_start_time\":0,\"resource_type\":2,\"origin_volume\":0,\"locked\":false,\"resource_url\":\"https://action-web.meitudata.com/web_editor/68fa112a457921711nPgz4nHuh4961.mp4\",\"frame_rate\":-1,\"auto_fill\":false,\"material_library_id\":17612189542824,\"alpha\":1,\"edit\":{\"background_color\":\"#00000000\",\"background_blur\":false,\"center_x\":0.5,\"center_y\":0.5,\"fill_mode\":0,\"width\":1080,\"height\":1920,\"rotate\":0,\"scale_slider_value\":0,\"deformation\":true,\"flip\":0,\"visible\":true},\"speed\":{\"change_speed_mode\":1,\"value\":1,\"curve_speed_timings\":[],\"curve_speed_values\":[],\"voice_mode\":0}}],\"bubbles\":[{\"start_time\":320,\"end_time\":2540,\"classify_id\":0,\"category_id\":0,\"type\":1,\"material_id\":605149480,\"cloud_key\":\"\",\"level\":-1,\"formula_zorder\":-1,\"modelFamily\":\"bubble\",\"modelType\":20003,\"track_id\":-1078638536,\"animation_text_diff\":false,\"alpha\":1,\"global_color\":\"#00000000\",\"mixed_mode\":1,\"text_behind_human\":false,\"view_info\":{...},\"animations\":[...]}],\"musics\":[...]}",
  "export_ratio_type": 2,
  "canvas_size_height": 1920,
  "canvas_size_width": 1080,
  "resources": {
    "fonts": [...],
    "medias": [...],
    "materials": [...],
    "customs": [...]
  },
  "duration": 3864
}
```

### 关键字段分析

#### 1. formula结构
- **version**: 209 (整数)
- **canvas_ratio**: 0
- **canvas_apply_all**: false
- **filter_apply_all**: false
- **transition_apply_all**: false
- **color_apply_all**: false
- **opening_animation_apply_all**: false
- **ending_animation_apply_all**: false
- **group_animation_apply_all**: false
- **topic_material_id**: 0
- **arkernel_bundle_path**: ""
- **timeline_duration**: 0
- **timeline_mode**: 0
- **transition_start_percent**: 0

#### 2. medias结构
```json
{
  "duration": 3864,
  "in_Xduration": 0,
  "out_Xduration": 0,
  "file_start_time": 0,
  "resource_type": 2,
  "origin_volume": 0,
  "locked": false,
  "resource_url": "https://action-web.meitudata.com/web_editor/68fa112a457921711nPgz4nHuh4961.mp4",
  "frame_rate": -1,
  "auto_fill": false,
  "material_library_id": 17612189542824,
  "alpha": 1,
  "edit": {
    "background_color": "#00000000",
    "background_blur": false,
    "center_x": 0.5,
    "center_y": 0.5,
    "fill_mode": 0,
    "width": 1080,
    "height": 1920,
    "rotate": 0,
    "scale_slider_value": 0,
    "deformation": true,
    "flip": 0,
    "visible": true
  },
  "speed": {
    "change_speed_mode": 1,
    "value": 1,
    "curve_speed_timings": [],
    "curve_speed_values": [],
    "voice_mode": 0
  }
}
```

#### 3. bubbles结构
```json
{
  "start_time": 320,
  "end_time": 2540,
  "classify_id": 0,
  "category_id": 0,
  "type": 1,
  "material_id": 605149480,
  "cloud_key": "",
  "level": -1,
  "formula_zorder": -1,
  "modelFamily": "bubble",
  "modelType": 20003,
  "track_id": -1078638536,
  "animation_text_diff": false,
  "alpha": 1,
  "global_color": "#00000000",
  "mixed_mode": 1,
  "text_behind_human": false,
  "view_info": {...},
  "animations": [...]
}
```

#### 4. musics结构
```json
{
  "start_time": 0,
  "end_time": 3864,
  "music_volume": 1,
  "music_start_time": 0,
  "music_name": "",
  "music_type": 0,
  "resource_url": "/web_editor/68fa112b865214350wx83dtWK36026.wav",
  "material_id": 17612189542895,
  "level": 0,
  "start_time_inset": -1,
  "music_url": "",
  "rhythm_switch": false,
  "rhythm_tab": 0,
  "modelFamily": "music",
  "modelType": 4,
  "fade_in_duration": -1,
  "fade_out_duration": -1,
  "music_operation_type": 0,
  "repeat": false,
  "speed": {
    "change_speed_mode": 1,
    "value": 1,
    "curve_speed_timings": [],
    "curve_speed_values": [],
    "voice_mode": 0
  }
}
```

## 当前实现的问题

### 1. formula结构差异
- ✅ 已修正：使用扁平化结构
- ✅ 已修正：添加所有必需字段
- ✅ 已修正：medias有数据

### 2. bubbles结构差异
- ✅ 已修正：添加完整字段
- ❓ 待验证：view_info结构是否完整

### 3. musics结构差异
- ✅ 已修正：从background_music_list构建
- ❓ 待验证：字段是否完整

### 4. resources结构差异
- ✅ 已修正：fonts=2, materials=4, customs=3
- ✅ 已修正：medias有数据

## 可能的问题

1. **bubbles的view_info结构不完整**
2. **musics的字段缺失**
3. **formula中某些字段值不正确**
4. **resources中某些资源URL无效**

## 下一步调试

1. 对比完整的formula结构
2. 检查bubbles的view_info
3. 验证musics的字段完整性
4. 检查resources的URL有效性

## 调试命令

```bash
# 查看当前formula结构
cat /tmp/kaipai_export_formula_debug.json | jq .

# 对比关键字段
cat /tmp/kaipai_export_formula_debug.json | jq '.bubbles[0]'
cat /tmp/kaipai_export_formula_debug.json | jq '.musics[0]'
cat /tmp/kaipai_export_formula_debug.json | jq '.medias[0]'
```

## 参考文档

- `docs/开拍data.md` 第98行 - 成功的导出请求示例
- `/tmp/kaipai_export_formula_debug.json` - 当前生成的formula
