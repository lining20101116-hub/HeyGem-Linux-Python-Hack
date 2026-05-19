# 分组混剪逻辑修复

## 问题描述

原始代码从分组任务的 `ext_json` 中的 `video_info_list` 获取各个数字人视频分片：
```python
video_info_list = [
  {
    "video_path": "result/95cab2e3-2af1-409e-84e6-f16aab105259_video_seg_0.mp4",
    ...
  },
  ...
]
```

但这些分片文件可能已经被清理，导致错误：
```
WARNING: 数字人视频文件不存在: result/95cab2e3-2af1-409e-84e6-f16aab105259_video_seg_0.mp4
```

## 解决方案

使用 `ext_json` 中的 **`final_video_path`** - 这是已经合成完整的数字人视频：
```json
{
  "final_video_path": "data/grouped_tasks/95cab2e3-2af1-409e-84e6-f16aab105259/95cab2e3-2af1-409e-84e6-f16aab105259_final.mp4"
}
```

## 修改内容

### 1. 获取数字人视频（行124-151）

**修改前**:
```python
digital_human_videos = []  # 多个视频片段
for video_info in video_info_list:
    video_path = video_info.get('video_path')  # 分片路径
    if video_path and os.path.exists(video_path):
        digital_human_videos.append(...)
```

**修改后**:
```python
digital_human_video_path = None  # 单个完整视频
digital_human_video_path = ext_data.get('final_video_path')
if digital_human_video_path and os.path.exists(digital_human_video_path):
    logger.info(f"找到已合成的数字人视频: {digital_human_video_path}")
```

### 2. 混剪逻辑（行303-401）

**修改前**:
- 循环每个数字人视频片段
- 每个片段与对应的素材片段混剪
- 最后拼接所有混剪结果

**修改后**:
- 循环使用素材片段，创建与数字人视频等长的素材背景
- 将完整的数字人视频与素材背景混剪一次
- 直接得到最终结果

## 新的混剪流程

```
1. 获取完整数字人视频
   ├─ 从 ext_json.final_video_path 获取
   └─ 例如: data/grouped_tasks/xxx/xxx_final.mp4

2. 素材拆分为2秒片段
   ├─ 素材1 → 片段1.1, 1.2, 1.3...
   ├─ 素材2 → 片段2.1, 2.2, 2.3...
   └─ 按指定顺序排列所有片段

3. 创建素材背景视频
   ├─ 获取数字人视频时长 (例如: 3.78秒)
   ├─ 循环使用素材片段直到达到该时长
   │   片段1.1 (2秒) → 片段1.2 (1.78秒截取)
   └─ 生成: material_background.mp4

4. 混剪合成
   ├─ 数字人视频 (3.78秒，带音频)
   ├─ 素材背景 (3.78秒，无音频)
   └─ 混剪 → final_output.mp4

5. 保存结果
   ├─ 移动到: result/grouped_mix/{uuid}/final_output.mp4
   └─ 清理临时文件

6. (可选) 开拍模板处理
   └─ 如果选择了网感模板，继续执行开拍工作流
```

## 代码对比

### 原逻辑
```
多个数字人视频片段 (1-2秒)
   ↓
片段1 + 素材片段1 → 混剪结果1
片段2 + 素材片段2 → 混剪结果2
片段3 + 素材片段3 → 混剪结果3
   ↓
拼接所有混剪结果 → 最终视频
```

### 新逻辑
```
1个完整数字人视频 (3-5秒)
   ↓
素材片段1 + 素材片段2 + ... → 素材背景视频 (与数字人等长)
   ↓
数字人视频 + 素材背景 → 最终视频 (一次混剪)
```

## 优势

1. **更稳定**: 使用已保存的完整视频，不依赖临时分片
2. **更简洁**: 只需一次混剪，而不是多次混剪+拼接
3. **音频连贯**: 保持数字人视频的完整音频
4. **性能更好**: 减少文件操作和视频处理次数

## 文件路径参考

下载接口: `GET /api/grouped_tasks/{grouped_task_uuid}/download`

返回文件路径来自: `ext_json.final_video_path`

示例:
- 分组任务UUID: `95cab2e3-2af1-409e-84e6-f16aab105259`
- 最终视频: `data/grouped_tasks/95cab2e3-2af1-409e-84e6-f16aab105259/95cab2e3-2af1-409e-84e6-f16aab105259_final.mp4`

## 测试验证

```bash
# 1. 查看分组任务的ext_json
cd /mnt/public/HeyGem-Linux-Python-Hack && python -c "
from database import SessionLocal, GroupedTask
import json
db = SessionLocal()
task = db.query(GroupedTask).filter(
    GroupedTask.grouped_task_uuid == '95cab2e3-2af1-409e-84e6-f16aab105259'
).first()
if task and task.ext_json:
    data = json.loads(task.ext_json)
    print('final_video_path:', data.get('final_video_path'))
db.close()
"

# 2. 验证文件存在
ls -lh data/grouped_tasks/95cab2e3-2af1-409e-84e6-f16aab105259/*.mp4

# 3. 创建分组混剪并观察日志
# 应该看到: "找到已合成的数字人视频: data/grouped_tasks/xxx/xxx_final.mp4"
```

## 修改文件

- `grouped_mix_management.py` (行124-151, 303-420)

## 相关文档

- 分组任务下载接口: `api/group_api.py` (行770-820)
- 分组任务处理: `grouped_task_processor.py`

