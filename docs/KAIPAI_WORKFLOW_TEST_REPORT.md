# 开拍流程测试报告

## 测试日期
2025-10-23

## 测试目的
验证完整的开拍视频处理流程，使用测试视频：
- 文件：`result/grouped_mix/e58f199c-4986-4b4c-ac2a-27ac2dfc9992/final_output.mp4`
- 数据库模板ID：`1740048719723189`
- 开拍模板ID：`WSEC0021`

## 测试结果概览

| 步骤 | 状态 | 说明 |
|------|------|------|
| 1. 获取上传签名 | ✅ 成功 | API返回正常 |
| 2. 获取上传策略 | ✅ 成功 | 修正API地址后成功 |
| 3. 上传视频文件 | ✅ 成功 | 1.86MB视频上传完成 |
| 4. 提交视频 | ❌ 失败 | 返回错误：请上传有效视频 (code=10101) |
| 5. 应用配方 | ⏸️ 未测试 | 因步骤4失败而中断 |
| 6. 导出视频 | ⏸️ 未测试 | 因步骤4失败而中断 |
| 7. 下载结果 | ⏸️ 未测试 | 因步骤4失败而中断 |

## 详细测试结果

### ✅ 步骤1：获取上传签名

**API端点**：`https://webapi-action.meitu.com/uploader/sign.json`

**请求方法**：POST

**请求payload**：
```json
{
  "app": "action-common",
  "type": "web_video",
  "count": 1,
  "suffix": "mp4"
}
```

**响应结果**：
```json
{
  "meta": {
    "code": 0,
    "msg": "",
    "error": ""
  },
  "response": {
    "access_token": "...",
    "params": {
      "app": "action-common",
      "type": "web_video",
      "count": 1,
      "sig": "62eee12f1a878a333f708171c2309536",
      "sigTime": 1761205756,
      "sigVersion": "1.2",
      "suffix": "mp4"
    }
  }
}
```

**结论**：✅ 成功

---

### ✅ 步骤2：获取上传策略

**API端点**：`https://strategy.app.meitudata.com/upload/policy`

**请求方法**：GET (重要：原来使用的POST方法会返回"接口不存在"错误)

**请求参数**：
```json
{
  "app": "action-common",
  "type": "web_video",
  "count": 1,
  "suffix": "mp4",
  "sig": "62eee12f1a878a333f708171c2309536",
  "sigTime": 1761205756,
  "sigVersion": "1.2",
  "version": "2"
}
```

**响应结果**：
```json
[
  {
    "mtyun": {
      "token": "...",
      "key": "web_video/68f9ddfcb226bcp2lfbjc12283.mp4",
      "data": "https://action-web.meitudata.com/web_video/68f9ddfcb226bcp2lfbjc12283.mp4",
      "url": "https://upmt.meitudata.com",
      ...
    },
    "order": ["mtyun"]
  }
]
```

**结论**：✅ 成功

**重要发现**：
- 正确的API是 `https://strategy.app.meitudata.com/upload/policy`
- 使用GET请求，参数通过query string传递
- 响应是数组格式，不是带meta的对象

---

### ✅ 步骤3：上传视频文件

**API端点**：`https://upmt.meitudata.com`

**请求方法**：POST (multipart/form-data)

**上传数据**：
- token: (从策略中获取)
- key: `web_video/68f9ddfcb226bcp2lfbjc12283.mp4`
- file: (视频文件数据)

**响应结果**：
```json
{
  "data": "https://action-web.meitudata.com/web_video/68f9ddfcb226bcp2lfbjc12283.mp4",
  "etag": "FhKOubFstt1BTm4Q6YWa0hi2l6Zj",
  "fsize": "1951886",
  "mimeType": "video/quicktime",
  "storage": "mtyun",
  "type": "web_video",
  "url": "https://action-web.meitudata.com/web_video/68f9ddfcb226bcp2lfbjc12283.mp4?e=1761209357&token=..."
}
```

**结论**：✅ 成功

**视频信息**：
- 文件大小：1.86 MB
- 编码：H.264 / AAC
- 分辨率：720x1280
- 帧率：25fps
- 时长：3.84秒

---

### ❌ 步骤4：提交视频

**API端点**：`https://webapi-action.meitu.com/vm/editor/submit.json`

**请求方法**：POST

**尝试的payload格式**：

1. 使用key（带前缀"/"）：
```json
{
  "source": "/web_video/68f9ddfcb226bcp2lfbjc12283.mp4",
  "from": "web_editor"
}
```

2. 使用key（不带前缀）：
```json
{
  "source": "web_video/68f9ddfcb226bcp2lfbjc12283.mp4",
  "from": "web_editor"
}
```

3. 使用完整URL：
```json
{
  "source": "https://action-web.meitudata.com/web_video/68f9ddfcb226bcp2lfbjc12283.mp4",
  "from": "web_editor"
}
```

**所有尝试的响应结果**：
```json
{
  "meta": {
    "code": 10101,
    "msg": "请上传有效视频。",
    "error": "",
    "request_uri": "/vm/editor/submit.json",
    "reqid": "..."
  }
}
```

**结论**：❌ 失败

**错误代码**：10101 - 请上传有效视频

**已尝试的解决方案**：
1. ✅ 修改source格式（带/不带前缀）
2. ✅ 使用完整URL代替key
3. ✅ 添加延迟等待服务端处理（3秒）
4. ❌ 仍然失败

**可能的原因分析**：
1. 视频编码不被接受（但视频是标准H.264/AAC格式）
2. 视频时长限制（3.84秒可能太短？）
3. 视频分辨率要求（720x1280是常见的竖屏分辨率）
4. 需要先进行转码或预处理
5. API可能要求特定的视频来源或标识
6. 可能需要额外的认证或参数

---

## 问题与建议

### 当前阻塞点

步骤4的"请上传有效视频"错误阻塞了整个流程测试。

### 可能的解决方向

1. **检查视频要求**
   - 联系开拍平台获取视频规格要求
   - 尝试使用其他格式/编码的测试视频
   - 尝试不同的视频时长和分辨率

2. **API参数补充**
   - 检查是否缺少必要的认证参数
   - 尝试添加其他可能的字段（如width, height, duration等）

3. **替代方案**
   - 如果submit步骤确实有问题，考虑是否可以跳过这一步
   - 研究是否有其他提交方式

4. **参考实现**
   - 查看`kaipai_workflow.py`中的实际实现
   - 对比测试脚本和实际代码的差异

### 测试脚本位置

`/mnt/public/HeyGem-Linux-Python-Hack/test_kaipai_workflow.py`

### 运行命令

```bash
cd /mnt/public/HeyGem-Linux-Python-Hack
python test_kaipai_workflow.py
```

---

## 修正的API信息

基于测试结果，我们修正了以下API信息：

### 上传策略API

- ❌ 错误：`https://webapi-action.meitu.com/uploader/policy.json` (POST)
- ✅ 正确：`https://strategy.app.meitudata.com/upload/policy` (GET)

这是一个关键的修正，原来的实现可能也有同样的问题。

---

## 下一步建议

1. **紧急**：修正 `kaipai_workflow.py` 中的策略API地址
2. **紧急**：检查步骤4的实际实现，看是否有其他参数或逻辑
3. **中等**：测试不同格式的视频文件
4. **低优先级**：如果问题无法解决，考虑是否可以使用其他视频处理服务

---

## 总结

- ✅ 前3步测试成功，API调用正常
- ❌ 步骤4遇到阻塞，错误代码10101
- 📝 发现并修正了策略API的地址和请求方法
- 🔍 需要进一步研究步骤4的具体要求

