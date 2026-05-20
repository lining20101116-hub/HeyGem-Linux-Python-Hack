
[![License](https://img.shields.io/badge/License-View%20License-blue.svg)](https://github.com/GuijiAI/HeyGem.ai/blob/main/LICENSE)
![Python](https://img.shields.io/badge/Python-3.8-blue.svg)
![Linux](https://img.shields.io/badge/OS-Linux-brightgreen.svg)

**[中文](#chinese-version)** | **[English](README_en.md)**

---

<a name="chinese-version"></a>

# HeyGem-Linux-Python-Hack

## 项目简介

[HeyGem-Linux-Python-Hack] 是一个基于 Python 的数字人项目，它从 [HeyGem.ai](https://github.com/GuijiAI/HeyGem.ai) 中提取出来，它能够直接在 Linux 系统上运行，摆脱了对 Docker 和 Windows 系统的依赖。我们的目标是提供一个更易于部署和使用的数字人解决方案。

**如果你觉得这个项目对你有帮助，欢迎给我们 Star！**  
**如果运行过程中遇到问题，在查阅已有 Issue 后，在查阅 Google/baidu/ai 后，欢迎提交 Issues！**

## 主要特性

* 无需 Docker: 直接在 Linux 系统上运行，简化部署流程。
* 无需 Windows: 完全基于 Linux 开发和测试。
* Python 驱动: 使用 Python 语言开发，易于理解和扩展。
* 开发者友好: 易于使用和扩展。
* 完全离线。  

## 开始使用

### 安装
本项目**支持且仅支持 Linux & python3.8 环境**  
请确保你的 Linux 系统上已经安装了 **Python 3.8**。然后，使用 pip 安装项目依赖项  
```bash
conda create -n heygem python=3.8 -y # 创建环境
conda activate heygem # 进入环境
python -V #查看是否为3.8版本
```
安装cuda相关配置
```bash
conda install cudatoolkit=11.8 cudnn=8.9.2 #安装cuda 11.8版本
pip install onnxruntime-gpu==1.16.0
pip3 install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
```
输入以下命令，先验证下cuda环境是否正常，没有报错信息说明没问题
```bash
python check_env/check_onnx_cuda.py
```

然后输入以下命令安装
```bash

pip install -r requirements.txt 
# 指定阿里云镜像
# pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

```

安装ffmpeg等软件依赖，输入以下命令安装 ffmpeg版本一定要高于4.0
```
sudo apt update
sudo apt install ffmpeg -y
```
### 使用
把项目克隆到本地
```bash
git clone https://gitee.com/fine2you/HeyGem-Linux-Python-Hack.git
cd HeyGem-Linux-Python-Hack
# 下载模型
bash download.sh
```
## 安装cuDNN
conda install cudnn

1. 安装 ImageMagick (最关键的一步)
您需要在您的 Linux 系统上安装 ImageMagick。根据您的发行版，使用以下命令之一：
对于 Debian / Ubuntu / 其他基于 APT 的系统：
code
Bash
sudo apt-get update
sudo apt-get install imagemagick
sudo apt-get install libcrypt-dev
sudo apt-get install html2ps

对于 CentOS / RHEL / Fedora / 其他基于 YUM/DNF 的系统：
code
Bash
sudo yum install ImageMagick
sudo yum install libxcrypt-devel
conda install -c conda-forge libxcrypt


find /usr/include -name "crypt.h"
/usr/include/crypt.h

sudo ln -s /usr/include/crypt.h /mnt/public/miniconda3/envs/heygem/include/crypt.h

sudo apt-get install wkhtmltopdf



# 或者
sudo dnf install ImageMagick
2. 修改 ImageMagick 的安全策略 (非常重要！)
安装后，默认的 ImageMagick 安全策略可能会阻止 MoviePy 工作，特别是渲染 HTML/SVG 格式的字幕。您需要编辑策略文件。
a. 找到策略文件。通常位于 /etc/ImageMagick-6/policy.xml 或 /etc/ImageMagick/policy.xml。
b. 使用文本编辑器打开它，例如 sudo nano /etc/ImageMagick-6/policy.xml。
c. 找到下面这几行，并将 rights="none" 修改为 rights="read|write"。您需要修改和 HTTPS, MVG, TEXT 相关的策略。
找到类似这样的行：
code
Xml
<policy domain="coder" rights="none" pattern="HTTPS" />
<policy domain="coder" rights="none" pattern="MVG" />
<policy domain="coder" rights="none" pattern="TEXT" />
<policy domain="path" rights="none" pattern="@*" />
将它们修改为：
code
Xml
<policy domain="coder" rights="read|write" pattern="HTTPS" />
<policy domain="coder" rights="read|write" pattern="MVG" />
<policy domain="coder" rights="read|write" pattern="TEXT" />
<policy domain="path" rights="read|write" pattern="@*" />
安全提示: 这样做会放宽 ImageMagick 的安全限制。请确保您处理的视频和文本内容是可信的。对于这个项目来说，这是安全且必要的操作。
保存文件后，无需重启服务，MoviePy 就能正常调用它了。


## mysql启动 
 [安装参考这个文件](MySQL_安装教程.md)
```bash
sudo mysqld_safe --user=mysql &
```
## redis 启动
[安装参考这个文件](REDIS_MIGRATION_README.md)
```bash
/etc/init.d/redis-server restart
```

## 安装asr环境
```bash
conda create -n py10 python=3.10 -y 
conda activate py10
pip install -r py10req.txt
```
## 启动数字人
启动前修改server.sh 替换项目目录为自己的目录和conda对应的python路径 替换这些内容
```bash
SERVICE_CMD="/root/miniconda3/envs/heygem/bin/python"
SERVICE_SCRIPT="/mnt/d/HeyGem-Linux-Python-Hack/management_api.py"
LOGFILE="/mnt/d/HeyGem-Linux-Python-Hack/log/dh.log"
SERVICE_DIR="/mnt/d/HeyGem-Linux-Python-Hack"

nohup /root/miniconda3/envs/heygem/bin/python -m uvicorn material_management:upload_app --host 0.0.0.0 --port 8882 --workers 8 >> /tmp/material_management.log 2>&1 &
echo "material_management 服务已启动 (端口: 8882)"

# 启动 download_server 服务
nohup /root/miniconda3/envs/heygem/bin/python -m uvicorn download_server:app --host 0.0.0.0 --port 8881 --workers 8 >> /tmp/download_server.log 2>&1 &
echo "download_server 服务已启动 (端口: 8881)"

sleep 2

# 启动 zm.srt_server 服务
nohup /root/miniconda3/envs/py10/bin/python -m gunicorn -w 1 -k gthread -t 3600 --threads 3 -b 0.0.0.0:8883 --timeout 3600 --log-level info zm.srt_server:app >> /tmp/srt_server.log 2>&1 &
echo "zm.srt_server 服务已启动 (端口: 8883)"
```
bash server.sh restart

## 安装tts环境
```bash
conda create -n index-tts-vllm python=3.12
conda activate index-tts-vllm
```
## tts启动命令
运行前替换/mnt/public/miniconda3/envs/index-tts-vllm/bin/python 为你本地的index-tts-vllm环境的python路径
cd  /mnt/public/index-tts-vllm && INDEXTTS_USE_CUDA_KERNEL=0 VLLM_USE_V1=0 /mnt/public/miniconda3/envs/index-tts-vllm/bin/python api_server.py --model_dir /mnt/public/index-tts-vllm/model --port 11996 --gpu_memory_utilization 0.3


