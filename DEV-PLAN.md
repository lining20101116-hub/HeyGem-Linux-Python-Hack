# HeyGem 视频质量优化 - 开发方案

## 项目背景

HeyGem 分组混剪输出视频存在画质模糊问题，原因：中间文件低码率(2000k)、ultrafast预设、帧率硬编码50fps、输出码率不足(4000k)。
本方案分三轮迭代，逐步提升视频输出质量。

---

## 版本基线

| 标签 | Commit | 说明 |
|------|--------|------|
| `pre-upgrade-20260519` | `8f762aa` | 升级前快照 |
| `v1.0-quality-fix` | `b20ec1c` | 第一轮：编码质量+FPS自动化 |
| `v1.1-hd-resolution` | `c35ae0d` | 第二轮：高清分辨率模式 |
| `v1.2-api-sync` | `4837927` | 第二轮：API路由+管理后台同步 |
| `v1.3-backup` | `bcd20be` | 全量备份，含所有未提交改动 |
| `pre-4k-optimization` | `bcd20be` | 第三轮优化前基线 |
| `phase1.5-lanczos` | `280be08` | 第三轮：Phase 1 + 1.5 完成 |
| `phase2-smart-material-scaling` | `669e138` | 第三轮：Phase 2 素材智能缩放 |
| `phase2-smart-material-scaling-v2.1` | `0394019` | 第三轮：Phase 2 v2.1 收紧默认放大上限至1.5x |
| `phase2.1-audio-warning-fix` | `93f90e2` | 第三轮：Phase 2.1-A 素材音频 warning 修复 |
| `phase2.2-frontend-video-quality-settings` | `52aa527` | 第三轮：Phase 2.2 前端视频质量配置面板 |

---

## 第一轮：编码质量 + FPS 自动化 [已完成]

### 问题定位
- 素材背景 `material_background.mp4` 码率仅 2000k，preset=ultrafast
- 最终输出码率 4000k，preset=ultrafast
- 帧率硬编码 50fps，数字人实际 25fps，导致无效倍帧

### 修改文件
| 文件 | 改动 |
|------|------|
| `config/config.ini` | 新增 `[VIDEO_QUALITY]` 配置节(6个参数) |
| `config_manager.py` | 新增 `get_video_quality_config()` |
| `grouped_mix_management.py` | FPS自动检测 + 配置化编码参数(5处write_videofile) |
| `process_video.py` | VideoMerger 新增 output_bitrate/output_preset 参数(3处write_videofile) |

### 配置项
```ini
[VIDEO_QUALITY]
fps_mode = auto          # auto=跟随数字人, fixed=使用fixed_fps
fixed_fps = 25
intermediate_bitrate = 8000k
intermediate_preset = medium
output_bitrate = 8000k
output_preset = medium
```

### 验证状态
- [x] 代码编译通过
- [x] config_manager 单元验证通过
- [x] VideoMerger 参数检查通过
- [x] grouped_mix 函数源码检查通过
- [ ] 端到端合成任务验证（需前端创建任务）

---

## 第二轮：高清分辨率模式 [已完成]

### 目标
支持配置输出分辨率（auto/720p/1080p/2k/4k/custom），让本地 merge 阶段即可输出高清。

### 修改文件
| 文件 | 改动 |
|------|------|
| `config/config.ini` | 新增 resolution_mode, custom_width, custom_height |
| `config_manager.py` | 新增 RESOLUTION_PRESETS 字典 + 解析逻辑 |
| `grouped_mix_management.py` | 读取 target_resolution 并传给 merge_digital_with_material() |
| `api/system_api.py` | 新增 VideoQualityConfigRequest + POST /api/video_quality_config + GET 响应扩展 |
| `templates/admin_video_settings.html` | 新增"混剪视频质量配置"卡片(分辨率/帧率/码率/预设) + JS读写 |

### 分辨率预设
| 模式 | 分辨率 (宽x高) |
|------|---------------|
| auto | 跟随数字人原始 |
| 720p | 720x1280 |
| 1080p | 1080x1920 |
| 2k | 1440x2560 |
| 4k | 2160x3840 |
| custom | 自定义 |

### API 路由
| 端点 | 方法 | 作用 | config.ini 节 |
|------|------|------|-------------|
| `/api/video_output_config` | GET | 返回全部配置(含video_quality) | VIDEO_OUTPUT+VIDEO_SYNTHESIS+VIDEO_QUALITY |
| `/api/video_output_config` | POST | 保存视频输出参数 | VIDEO_OUTPUT |
| `/api/video_synthesis_config` | POST | 保存合成性能参数 | VIDEO_SYNTHESIS |
| `/api/video_quality_config` | POST | 保存混剪质量参数 | VIDEO_QUALITY |

### 验证状态
- [x] RESOLUTION_PRESETS 4种预设全部测试通过
- [x] custom 模式测试通过
- [x] auto 模式正确返回 None
- [x] grouped_mix 传递链验证通过
- [x] API端点注册确认（main.py:614 system_router）
- [x] 管理后台UI渲染正常
- [x] 保存配置API返回200

---

## 第三轮：高清布局优化 [进行中]

### 目标
针对 4K 输出场景优化布局策略和编码参数。

### 待办事项
- [x] 4K 码率自动适配（Phase 1, commit 02b730e）— config_manager.py 自适应码率下限保护，4K 输出 45000kbps
- [x] 数字人高质量缩放（Phase 1.5, commit 280be08）— process_video.py LANCZOS4 替代双线性插值
- [x] 素材视频智能缩放策略（Phase 2, commit 669e138 + fix）— LANCZOS4放大/AREA缩小 + 放大倍率上限1.5x保护（v2.1收紧默认值）
- [x] 素材音频 warning 修复（Phase 2.1-A, commit 82251dc）— 素材片段始终 audio=False，消除 MoviePy reader stdout 错误
- [x] 前端视频质量配置面板（Phase 2.2, commit 52aa527）— material_scale_quality + material_max_upscale_ratio 暴露到管理后台
- [ ] MoviePy 最后一帧 warning（Phase 2.1-B, 待观察）— 本轮未复现，若再次稳定复现再修复 end_time 安全边界
- [ ] 超分辨率增强（可选，集成 Real-ESRGAN 对数字人做超分）
- [ ] 编码器自动选择（4K 场景自动切换到 HEVC/H.265）— 当前约束：暂不引入
- [ ] 渲染性能优化（4K 视频内存占用大，需要分段处理）— 当前约束：暂不做
- [ ] 端到端测试：720p/1080p/4k 三种模式对比测试

### 风险评估
| 风险 | 影响 | 缓解措施 |
|------|------|----------|
| 4K 处理内存不足 | OOM 崩溃 | 分段渲染 + GPU 显存监控 |
| 低分辨率素材拉伸 | 画面模糊 | 检测素材分辨率，低于输出时警告 |
| 编码时间过长 | 任务超时 | 动态调整 worker_timeout |
| 磁盘空间不足 | 中间文件过大 | 4K 中间文件自动清理 |

---

## 回滚方案

### 按标签回滚
```bash
# 回滚到任意版本
git checkout v1.0-quality-fix      # 回到第一轮
git checkout v1.1-hd-resolution    # 回到第二轮(无API)
git checkout v1.2-api-sync         # 回到第二轮(含API)
git checkout v1.3-backup           # 全量备份点

# 强制回滚（丢弃后续改动）
git reset --hard <tag_name>
```

### 仅回滚配置
```bash
# 恢复默认配置（不改代码）
# config.ini 中将 resolution_mode 改为 auto 即可回到原始行为
# fps_mode = auto, resolution_mode = auto 等价于改动前的行为
```

---

## 文件变更清单

### 核心改动（视频质量相关）
- `config/config.ini` - VIDEO_QUALITY 配置节
- `config_manager.py` - get_video_quality_config() + RESOLUTION_PRESETS
- `grouped_mix_management.py` - FPS自动检测 + 配置化编码 + target_resolution
- `process_video.py` - VideoMerger output_bitrate/output_preset
- `api/system_api.py` - VideoQualityConfigRequest + API端点
- `templates/admin_video_settings.html` - 混剪质量配置UI

### 配置兼容性
所有新配置项都有安全默认值，`resolution_mode=auto` + `fps_mode=auto` 等价于改动前的行为。
删除 `[VIDEO_QUALITY]` 整个配置节也不会导致服务报错。
