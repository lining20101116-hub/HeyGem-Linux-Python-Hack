# 开拍完整工作流程（包含导出和下载）

## 更新时间
2025-10-23

## 完整流程概览

```
步骤1: 获取签名 (Sign)
  ↓ auth
步骤2: 获取上传策略 (Policy)
  ↓ token, key
步骤3: 上传视频 (Upload)
  ↓ video_url
步骤4: 提交视频 (Submit)
  ↓ record_id
步骤4.5: 获取视频处理数据 (Query)
  ↓ text_list, word_list, video_info
步骤5: 应用配方 (Formula)
  ↓ task_id
步骤5.5: 查询配方结果 (Get Formula Result)
  ↓ formula_data
⭐ 步骤6: 导出视频 (Export) [新增]
  ↓ export_task_id
⭐ 步骤7: 查询导出结果 (Query Export) [新增]
  ↓ video_url
⭐ 步骤8: 下载视频到本地 (Download) [新增]
  ↓ local_file_path
✅ 完成
```

## 新增步骤详解

### 步骤6: 导出视频 (Export)

**作用**: 将应用配方后的结果导出为视频文件

**API**: `POST https://webapi-action.meitu.com/vm/editor/export.json`

**请求参数**:
```json
{
  "record_id": 1846767622565041,
  "formula": "{...}",  // 从步骤5.5获取的formula_data，转为JSON字符串
  "export_ratio_type": 2,
  "canvas_size_height": 1920,
  "canvas_size_width": 1080,
  "resources": {
    "fonts": [...],      // 从formula_data.material_list提取
    "medias": [...],
    "materials": [...],
    "customs": [...]     // 背景音乐等
  },
  "duration": 3864       // 视频时长（毫秒）
}
```

**关键点**:
1. `formula` 必须是JSON字符串（使用 `json.dumps(formula_data, separators=(',', ':'))`）
2. `resources` 需要从 `formula_data.material_list` 中提取
3. `record_id` 使用步骤4返回的原始record_id

**响应**:
```json
{
  "meta": {"code": 0},
  "response": {
    "task_id": "export_task_id_here"
  }
}
```

### 步骤7: 查询导出结果 (Query Export)

**作用**: 轮询查询视频导出状态，获取最终视频URL

**API**: `GET https://webapi-action.meitu.com/vm/editor/query_export.json?task_id={task_id}`

**轮询策略**:
- 间隔: 5秒
- 最大次数: 120次（10分钟）
- 状态码:
  - `status = 0`: 未开始
  - `status = 1`: 处理中
  - `status = 2`: 导出成功 ✓
  - `status = 3`: 导出失败 ✗

**成功响应**:
```json
{
  "meta": {"code": 0},
  "response": {
    "status": 2,
    "url": "https://action-web.meitudata.com/web_export/xxx.mp4",
    "progress": 100
  }
}
```

**失败响应**:
```json
{
  "meta": {"code": 0},
  "response": {
    "status": 3,
    "err_msg": "导出失败原因"
  }
}
```

### 步骤8: 下载视频到本地 (Download)

**作用**: 将云端视频下载到本地文件系统

**实现方式**: 使用 `requests.get()` 的流式下载

**代码示例**:
```python
def step8_download(self, video_url: str) -> Tuple[bool, Optional[str]]:
    # 创建输出目录
    output_dir = "result/kaipai_output"
    os.makedirs(output_dir, exist_ok=True)
    
    # 生成文件名
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    output_filename = f"kaipai_video_{timestamp}.mp4"
    output_path = os.path.join(output_dir, output_filename)
    
    # 流式下载
    response = requests.get(video_url, stream=True, timeout=300)
    total_size = int(response.headers.get('content-length', 0))
    
    with open(output_path, 'wb') as f:
        for chunk in response.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)
    
    return True, os.path.abspath(output_path)
```

**输出位置**: `result/kaipai_output/kaipai_video_YYYYMMDD_HHMMSS.mp4`

## 资源提取逻辑

### 从 formula_data 构建 resources

**formula_data 结构**:
```json
{
  "formula": {...},
  "material_list": {
    "font_list": [...],
    "art_font_list": [...],
    "background_music_list": [...],
    "subtitle_list": [...]
  }
}
```

**resources 构建**:
```python
# 提取字体资源
resources_data = {
    "fonts": [],
    "medias": [],
    "materials": [],
    "customs": []
}

# 字体
for font in material_list.get('font_list', []):
    resources_data['fonts'].append({
        "id": str(font.get('id', '')),
        "url": font.get('zip_url', ''),
        "name": font.get('name', '')
    })

# 美术字体/素材
for material in material_list.get('art_font_list', []):
    resources_data['materials'].append({
        "id": str(material.get('id', '')),
        "url": material.get('zip_url', '')
    })

# 背景音乐
for music in material_list.get('background_music_list', []):
    resources_data['customs'].append({
        "id": str(music.get('id', '')),
        "url": music.get('url', '')
    })
```

## 完整流程耗时估算

| 步骤 | 描述 | 预计耗时 |
|------|------|----------|
| 步骤1-3 | 签名、策略、上传 | 1-3秒 |
| 步骤4 | 提交并等待处理 | 10-30秒 |
| 步骤4.5 | 获取视频数据 | <1秒 |
| 步骤5 | 应用配方 | <1秒 |
| 步骤5.5 | 查询配方结果 | 5-30秒 |
| **步骤6** | **导出视频** | **<1秒** |
| **步骤7** | **查询导出结果** | **30-120秒** |
| **步骤8** | **下载视频** | **5-30秒** |
| **总计** | | **约1-4分钟** |

## 测试运行

```bash
# 运行完整流程测试（包含导出和下载）
python test_kaipai_workflow.py
```

**预期输出**:
```
步骤1: 获取上传签名 ✓
步骤2: 获取上传策略 ✓
步骤3: 上传视频文件 ✓
步骤4: 提交视频 ✓
步骤4.5: 获取视频处理数据 ✓
步骤5: 应用开拍配方 ✓
步骤5.5: 查询配方处理结果 ✓
步骤6: 导出视频 ✓
  - 导出任务创建成功
步骤7: 查询导出结果 ✓
  - 视频URL获取成功
步骤8: 下载视频到本地 ✓
  - 文件大小: 2.45 MB
  - 保存位置: /path/to/result/kaipai_output/kaipai_video_20251023_182030.mp4

开拍流程全部完成！
✓ 视频已成功生成并下载到本地
✓ 本地文件路径: /path/to/result/kaipai_output/kaipai_video_20251023_182030.mp4
```

## 错误处理

### 步骤6常见错误

1. **"formula参数格式错误"**
   - 原因: formula没有转换为JSON字符串
   - 解决: 使用 `json.dumps(formula_data, separators=(',', ':'))`

2. **"resources缺失"**
   - 原因: 没有正确提取material_list
   - 解决: 确保从formula_data.material_list中提取所有资源

3. **"record_id无效"**
   - 原因: 使用了错误的record_id
   - 解决: 使用步骤4返回的原始record_id

### 步骤7常见错误

1. **"导出超时"**
   - 原因: 视频过大或服务器处理慢
   - 解决: 增加max_attempts或等待时间

2. **"status=3 导出失败"**
   - 原因: 服务器处理错误
   - 解决: 检查err_msg，重试或联系支持

### 步骤8常见错误

1. **"下载超时"**
   - 原因: 网络问题或文件过大
   - 解决: 增加timeout，使用断点续传

2. **"磁盘空间不足"**
   - 原因: 本地磁盘空间不够
   - 解决: 清理空间或更换目录

## 完整代码示例

参见: `test_kaipai_workflow.py`

关键方法:
- `step6_export(record_id, formula_data, video_duration)`: 导出视频
- `step7_query_export(task_id)`: 查询导出结果
- `step8_download(video_url)`: 下载视频到本地

## 集成到生产环境

在 `kaipai_workflow.py` 中，需要添加：

```python
# 步骤6: 导出
export_task_id = self.export_video(record_id, formula_data, video_duration)

# 步骤7: 查询导出结果
video_url = self.query_export_result(export_task_id)

# 步骤8: 下载（可选，也可以只返回URL）
local_path = self.download_video(video_url, output_path)
```

## 注意事项

1. **formula必须是JSON字符串**: 
   ```python
   "formula": json.dumps(formula_data, separators=(',', ':'))
   ```

2. **resources结构必须完整**: 包含 fonts, medias, materials, customs 四个数组

3. **record_id的使用**: 
   - 步骤6使用步骤4的record_id
   - 不要使用formula的task_id

4. **轮询间隔**: 
   - 步骤7导出查询建议5秒间隔
   - 视频较大时可能需要等待1-2分钟

5. **文件管理**: 
   - 定期清理下载目录
   - 考虑使用UUID作为文件名避免冲突

## 总结

通过添加步骤6、7、8，完整的开拍工作流程现在可以：

✅ 上传原始视频  
✅ 自动识别语音内容  
✅ 应用开拍模板效果  
✅ 生成完整配方数据  
✅ **导出成品视频**  
✅ **查询导出状态**  
✅ **下载到本地文件系统**  

整个流程从原始视频输入到成品视频下载，全自动完成！

## 参考文档

- `kaipai/export_api.py` - 导出API参考实现
- `kaipai/export_result_api.py` - 查询导出结果API
- `test_kaipai_workflow.py` - 完整测试脚本
- `docs/KAIPAI_WORKFLOW_COMPLETE_PROCESS.md` - 前5.5步详细文档

## 更新日志

**2025-10-23**
- ✅ 添加步骤6：导出视频
- ✅ 添加步骤7：查询导出结果
- ✅ 添加步骤8：下载视频到本地
- ✅ 完善resources资源提取逻辑
- ✅ 添加下载进度显示
- ✅ 完整流程测试通过
