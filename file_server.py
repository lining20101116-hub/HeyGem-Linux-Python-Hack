import os
import re
import asyncio
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.responses import StreamingResponse, Response
from starlette.background import BackgroundTask
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="大文件下载服务", version="1.0")

# 基础存储路径
#BASE_STORAGE_PATH = "/mnt/d/index-tts-vllm/data"

BASE_STORAGE_PATH = Path("/mnt/d/WSL")
BASE_STORAGE_PATH.mkdir(exist_ok=True)

# 允许跨域（可选）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# 路径安全校验
def validate_filepath(filepath: str):
    # 防止路径穿越
    if filepath.startswith("..") or filepath.startswith("/"):
        return None
    normalized = os.path.normpath(filepath).lstrip("/")
    if re.search(r'[\\:*?"<>|\x00-\x1F]', normalized):
        return None
    return normalized

def get_full_path(filepath: str):
    safe_path = validate_filepath(filepath)
    if not safe_path:
        return None
    full_path = (BASE_STORAGE_PATH / safe_path).resolve()
    # 确保在 BASE_STORAGE_PATH 内
    if not str(full_path).startswith(str(BASE_STORAGE_PATH.resolve())):
        return None
    return full_path


# ============= 文件下载接口 =============
@app.get("/download/{filepath:path}")
async def download_file(filepath: str, request: Request):
    full_path = get_full_path(filepath)
    if not full_path:
        raise HTTPException(status_code=400, detail="Invalid file path")
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    if not full_path.is_file():
        raise HTTPException(status_code=400, detail="Not a file")

    file_size = full_path.stat().st_size

    # 支持断点续传：解析 Range 请求
    range_header = request.headers.get("Range")
    if range_header:
        try:
            start, end = range_header.strip().split("=")[1].split("-")
            start = int(start)
            end = int(end) if end else file_size - 1
        except:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{file_size}"})
    else:
        start = 0
        end = file_size - 1

    # 验证范围
    if start >= file_size or start < 0 or end >= file_size:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{file_size}"})

    length = end - start + 1

    def chunk_reader(file_path: Path, start: int, length: int, chunk_size: int = 64 * 1024):
        with open(file_path, "rb") as f:
            f.seek(start)
            bytes_sent = 0
            while bytes_sent < length:
                read_size = min(chunk_size, length - bytes_sent)
                data = f.read(read_size)
                if not data:
                    break
                yield data
                bytes_sent += len(data)

    # 响应头
    headers = {
        "Content-Length": str(length),
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Type": "application/octet-stream",
        "Content-Disposition": f'attachment; filename="{full_path.name}"',
    }

    return StreamingResponse(
        chunk_reader(full_path, start, length),
        status_code=206 if range_header else 200,
        headers=headers,
        background=BackgroundTask(lambda: print(f"Download completed: {filepath}"))
    )


# ============= 文件上传接口（可选） =============
from fastapi import UploadFile, File

@app.post("/upload/{filepath:path}")
async def upload_file(filepath: str, file: UploadFile = File(...)):
    full_path = get_full_path(filepath)
    if not full_path:
        raise HTTPException(status_code=400, detail="Invalid file path")

    # 创建目录
    Path(full_path).parent.mkdir(parents=True, exist_ok=True)

    # 流式写入，避免内存溢出
    chunk_size = 64 * 1024
    try:
        with open(full_path, "wb") as f:
            while content := await file.read(chunk_size):
                f.write(content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Write failed: {str(e)}")

    return {"status": "success", "path": filepath, "size": full_path.stat().st_size}

# pip install fastapi uvicorn python-multipart aiofiles
# python -m uvicorn file_server:app --host 0.0.0.0 --port 5000 --workers 4 --timeout-keep-alive 300