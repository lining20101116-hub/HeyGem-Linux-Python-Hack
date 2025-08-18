import os
import re
from flask import Flask, request, send_file
import posixpath

app = Flask(__name__)

# 基础存储路径
BASE_STORAGE_PATH = "/mnt/d/index-tts-vllm/data"
os.makedirs(BASE_STORAGE_PATH, exist_ok=True)


def validate_filepath(filepath):
    """验证并清理文件路径，防止路径穿越攻击，同时支持中文和特殊字符"""
    # 标准化路径
    normalized = posixpath.normpath(filepath)

    # 防止路径穿越攻击
    if normalized.startswith('..') or normalized == '.':
        return None

    # 允许中文和常见特殊字符，但禁止危险字符
    # 禁止的字符: \ : * ? " < > | 和 ASCII控制字符(0-31)
    if re.search(r'[\\:*?"<>|\x00-\x1F]', normalized):
        return None

    return normalized


def get_full_path(relative_path):
    """获取安全的完整文件路径"""
    safe_path = validate_filepath(relative_path)
    if not safe_path:
        return None

    # 构建完整路径
    full_path = os.path.join(BASE_STORAGE_PATH, safe_path)

    # 确保路径在基础目录内
    if not os.path.abspath(full_path).startswith(os.path.abspath(BASE_STORAGE_PATH)):
        return None

    return full_path


@app.route('/upload/<path:filepath>', methods=['POST'])
def upload_file(filepath):
    """文件上传接口"""
    print(f"上传路径：{filepath}")
    if 'file' not in request.files:
        return {"status": "error", "message": "No file part"}, 400

    file = request.files['file']
    if file.filename == '':
        return {"status": "error", "message": "No selected file"}, 400

    # 验证文件路径
    full_path = get_full_path(filepath)
    if not full_path:
        return {"status": "error", "message": "Invalid file path"}, 400

    # 创建目录
    os.makedirs(os.path.dirname(full_path), exist_ok=True)

    try:
        # 直接保存文件
        file.save(full_path)
        return {"status": "success", "message": "File uploaded successfully", "path": filepath}, 200
    except Exception as e:
        return {"status": "error", "message": str(e)}, 500


@app.route('/download/<path:filepath>', methods=['GET'])
def download_file(filepath):
    """文件下载接口"""
    print(f"下载路径：」{filepath}")
    # 验证文件路径
    full_path = get_full_path(filepath)
    if not full_path:
        return {"status": "error", "message": "Invalid file path"}, 400

    # 检查文件是否存在
    if not os.path.exists(full_path):
        return {"status": "error", "message": "File not found"}, 404

    if not os.path.isfile(full_path):
        return {"status": "error", "message": "Path is not a file"}, 400

    # 发送文件
    return send_file(
        full_path,
        as_attachment=True,
        download_name=os.path.basename(full_path)
    )


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, threaded=True)


# python -m uvicorn file_server:app --host 0.0.0.0 --port 5000 --workers 8