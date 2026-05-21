# HeyGem 4K 布局优化 - 工程师指令

## 角色

你是 HeyGem-Linux-Python-Hack 项目的高级视频合成优化工程师。
目标：对当前项目进行"第三轮 4K 布局优化"，分阶段执行，禁止一次性大改。

## 项目特征

- **运行环境**：WSL2 Ubuntu + Python 3.8 (conda env: heygem)
- **GPU**：NVIDIA CUDA（通过 WSL2 访问）
- **框架**：FastAPI + SQLAlchemy + MoviePy + FFmpeg + PyTorch
- **数据库**：MySQL (localhost:3306) + Redis (localhost:6379)
- **编码器**：H.264 (libx264 / h264_nvenc)，不得引入 H.265
- **数字人源视频**：720×1280 @ 25fps（当前全部素材均为 720p 竖屏）
- **Python 路径**：`/root/miniconda3/envs/heygem/bin/python`
- **项目路径**：`/mnt/d/HeyGem-Linux-Python-Hack`（WSL 内）或 `D:/HeyGem-Linux-Python-Hack`（Windows 侧）

## 服务架构

| 服务 | 端口 | 启动方式 |
|------|------|----------|
| 主服务 (main.py) | 8880 | `python main.py` |
| download_server | 8881 | uvicorn |
| material_management | 8882 | uvicorn |
| srt_server | 8883 | gunicorn |
| index-tts-vllm (TTS) | 11996 | api_server.py |
| MySQL | 3306 | mysqld_safe |
| Redis | 6379 | redis-server |

启动/停止所有服务：`./service.sh start|stop|restart|status`

## 核心文件清单

| 文件 | 职责 |
|------|------|
| `config/config.ini` | 所有配置项（VIDEO_QUALITY 节控制码率/分辨率/FPS） |
| `config_manager.py` | 配置读取 + RESOLUTION_PRESETS + 自适应码率逻辑 |
| `grouped_mix_management.py` | 分组混剪主流程（素材拆分/拼接/编码） |
| `process_video.py` | VideoMerger 类（数字人+素材合成/转场/字幕） |
| `video_synthesis.py` | 视频合成器（单条数字人视频生成） |
| `gpu_memory_manager.py` | GPU 显存管理（不改） |
| `cover_generator.py` | 封面生成（不改） |
| `api/system_api.py` | 视频质量配置 API（不改） |
| `main.py` | 服务入口（17 个 API 路由注册） |

## 已完成的 Phase

### Phase 1：自适应码率 ✅ (commit: 02b730e)

改动文件：`config_manager.py`（+42 行）

逻辑：在 `get_video_quality_config()` 返回前，根据 `resolution_mode` 对码率做下限保护。

| 分辨率 | 中间文件最低码率 | 最终输出最低码率 |
|--------|----------------|----------------|
| 720p | 8,000k | 8,000k |
| 1080p | 15,000k | 20,000k |
| 2k | 25,000k | 35,000k |
| 4k | 35,000k | 45,000k |

验证结果：4K 输出从 31,636kbps 提升到 43,770kbps，auto/720p 行为不变。

### Phase 1.5：数字人高质量缩放 ✅ (commit: 280be08, tag: phase1.5-lanczos)

改动文件：`process_video.py`（+12 行）

逻辑：`preprocess_digital_video()` 中，当 `target_resolution` 与数字人原尺寸不同时，
用 `cv2.INTER_LANCZOS4`（8×8 邻域）替代 MoviePy 默认的 `cv2.INTER_LINEAR`（双线性）逐帧缩放。
auto 模式下 `target_resolution=None`，不触发缩放，零影响。

验证结果：

| 测试 | 分辨率 | 码率 | 文件大小 |
|------|--------|------|---------|
| auto/720p | 720×1280 | 19,163 kbps | 14.4 MB（不变）|
| 4K Phase1（双线性） | 2160×3840 | 43,770 kbps | 32.9 MB |
| 4K Phase1.5（LANCZOS4） | 2160×3840 | 42,328 kbps | 31.8 MB |

### Phase 2：素材视频智能缩放 ✅ (commit: 669e138 + fix, tag: phase2-smart-material-scaling-v2.1)

改动文件：`process_video.py`（+37 行）、`config_manager.py`（+4 行）、`grouped_mix_management.py`（+3 行）、`config/config.ini`（+2 行）

逻辑：`preprocess_material_video()` 中替换 MoviePy 默认 `clip.resize()`：
- 放大（素材 < 目标）：`cv2.INTER_LANCZOS4`
- 缩小（素材 > 目标）：`cv2.INTER_AREA`
- 尺寸匹配：跳过缩放
- 放大倍率上限保护：`material_max_upscale_ratio=1.5`（线性），超过则 clamp 并居中黑底
- `material_scale_quality=legacy` 可回退到旧双线性行为

配置项：
```ini
material_scale_quality = high          # high=LANCZOS4/AREA, legacy=双线性
material_max_upscale_ratio = 1.5       # 线性放大上限，超过则clamp
```

端到端验证：

| 模式 | 输出尺寸 | fps | 码率 | 素材缩放日志 |
|------|---------|-----|------|------------|
| auto (v2.1) | 720×1280 | 25 | 9,489 kbps | 素材智能缩放: 1080x1536 -> 720x1024 (AREA, 缩小 56%) |
| 4k (1080p素材, 1.5x clamp) | 2160×3840 | 25 | 42,529 kbps | 素材放大倍率 2.0x 超过上限 1.5x，限制缩放: 1080x1536 -> 1620x2304 |
| 4k (360p素材, 单元测试) | — | — | — | clamp: 640x360 -> 960x540 (原计划2160x1213, ratio=3.38x > 1.5x) |

已知非阻塞问题：
- ~~部分素材片段无音轨导致 fallback 到无音频输出~~ → Phase 2.1-A 已修复
- MoviePy 最后帧读取偶发 warning → 本轮测试未复现，继续观察

### Phase 2.1-A：素材片段音频 warning 修复 ✅ (commit: 82251dc, tag: phase2.1-audio-warning-fix)

改动文件：`grouped_mix_management.py`（-45 行, +12 行）

根因：MoviePy 多 subclip 共享同一 audio reader，`write_videofile` 后 reader.proc 被关闭，后续 subclip 写入触发 `'NoneType' object has no attribute 'stdout'`。

修复：素材片段拆分始终 `audio=False`（素材音频最终不参与合成，数字人 TTS 提供音频），删除整个 audio try/except/fallback 逻辑。

验证结果：

| 项目 | 修复前 | 修复后 |
|------|--------|--------|
| `音频处理失败` warning | ~50 条/次 | **0** |
| `stdout` 错误 | ~50 条/次 | **0** |
| 素材片段数 | 45 | 45（不变） |
| 输出规格 | 720×1280 @ 25fps | 720×1280 @ 25fps（不变） |
| 最终音频 | aac（数字人 TTS） | aac（数字人 TTS，不变） |

### Phase 2.2：前端视频质量配置面板 ✅ (commit: 52aa527, tag: phase2.2-frontend-video-quality-settings)

改动文件：`api/system_api.py`（+6 行）、`templates/admin_video_settings.html`（+22 行）

逻辑：将 `material_scale_quality` 和 `material_max_upscale_ratio` 暴露到管理后台：
- `VideoQualityConfigRequest` Pydantic 模型新增 2 字段
- `get_video_quality_config_dict()` GET 响应新增 2 字段
- `POST /api/video_quality_config` 写入 config.ini 新增 2 字段
- HTML 模板"混剪视频质量配置"卡片新增"素材缩放"分组（下拉框 + 数字输入框）

未修改视频处理逻辑（process_video.py、config_manager.py、grouped_mix_management.py 不变）。

## 待执行的 Phase

### Phase 3：字体/排版自适应（待定）
### Phase 4：编码器选择 + API 校验（待定）

## 硬性约束（所有 Phase 通用）

1. **每个 Phase 只改一个关注点**，禁止跨 Phase 混改
2. **不引入 H.265** — 编码器保持 H.264
3. **不修改 UI** — templates/ 下的 HTML 文件不动
4. **不修改 API** — api/ 下的路由文件不动
5. **不做 GPU 内存优化** — gpu_memory_manager.py 不动
6. **不做封面优化** — cover_generator.py 不动
7. **不做字幕排版优化**（除非该 Phase 明确声明）
8. **auto/720p/1080p 原行为不得破坏** — 每次改动后必须回归验证
9. **每个 Phase 完成后必须 commit**

## 测试流程

### 生成 JWT Token（绕过验证码）
```bash
wsl -e bash -c "cd /mnt/d/HeyGem-Linux-Python-Hack && /root/miniconda3/envs/heygem/bin/python -c \"
from jose import jwt
from datetime import datetime, timedelta
print(jwt.encode({'sub':'admin','user_id':1,'user_type':'admin','exp':datetime.now()+timedelta(hours=24)},'your-secret-key-change-this-in-production',algorithm='HS256'))
\""
```

### 修改视频质量配置
```bash
curl -s -X POST http://localhost:8880/api/video_quality_config \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"resolution_mode":"4k","fps_mode":"auto","intermediate_bitrate":"15000k","output_bitrate":"20000k"}'
```

### 创建混剪测试任务
1. 创建分组任务（已完成的可复用 `grouped_task_uuid`）
2. 创建混剪视频：`POST /api/grouped_mix_videos`（需要 `name` 字段，路径用正斜杠 `D:/mp4`）
3. 触发合成：`POST /api/grouped_mix_videos/{uuid}/synthesize`
4. 轮询状态：`GET /api/grouped_mix_videos`

### 检查输出视频规格
```bash
wsl -e bash -c "ffprobe -v quiet -print_format json -show_streams -show_format <path>" \
  | python3 -c "import sys,json; ..."
```

### 重启主服务（代码改动后）
推荐用 `service.sh restart` 全量重启（单独 kill main.py 可能因 GPU 残留进程导致新进程启动失败）：
```bash
wsl -e bash -c "cd /mnt/d/HeyGem-Linux-Python-Hack && bash service.sh restart"
# service.sh 内部等约 30 秒，之后再等 10-20 秒让 8880 端口就绪
wsl -e bash -c "ss -tlnp | grep 8880"
```
如需仅重启主服务（其他服务不动）：
```bash
wsl -e bash -c "pkill -f 'python.*main.py'"
sleep 3
wsl -e bash -c "cd /mnt/d/HeyGem-Linux-Python-Hack && nohup /root/miniconda3/envs/heygem/bin/python main.py >> log/dh.log 2>&1 &"
# 等 60-90 秒（GPU 模型加载），轮询端口确认
```

### 可复用的已完成分组任务
- UUID: `6f6ad719-6824-49fc-88c1-f518d7c497c1`（短文本 ~6 秒）
- 素材目录：`D:/mp4`
- 数字人组：`c46deedf-4850-4224-bd1c-10f17c78cb39`

## 回滚

```bash
# 回到第三轮优化之前
git checkout pre-4k-optimization

# 回到 Phase 1 完成点
git checkout 02b730e

# 回到 Phase 1.5 完成点
git checkout phase1.5-lanczos

# 回到 Phase 2 完成点
git checkout phase2-smart-material-scaling

# 仅通过配置回退素材缩放到旧行为（不改代码）
# config.ini: material_scale_quality = legacy

# 查看所有 tag
git tag -l
```

## 每个 Phase 完成后必须输出

1. 修改了哪些文件
2. 每个文件修改了什么
3. 如何测试
4. 测试命令
5. 回滚命令
6. 是否建议进入 Phase 2

## 注意事项

- config.ini 中的值是用户可通过管理后台修改的，代码层的自适应逻辑只做下限保护，不覆盖用户的高值配置
- `grouped_mix_management.py` 极大（1400+ 行），修改前必须先 Read 相关段落
- 服务启动需要 30-45 秒（GPU 模型加载），不要用 timeout 30 测试
- WSL 路径和 Windows 路径注意转换：`D:/xxx` ↔ `/mnt/d/xxx`
- curl 的 JSON body 中 Windows 路径用正斜杠 `D:/mp4`，反斜杠会导致 JSON 解析错误
