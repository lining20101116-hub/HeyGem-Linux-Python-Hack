import base64
import json
import uuid
import requests
import os
import math
import subprocess
import tempfile
import oss2
from typing import BinaryIO, Dict

class CurlUploadResponse:
    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self.text = text

    def json(self):
        return json.loads(self.text) if self.text else {}


def _post_binary_with_curl(url: str, headers: dict, data: bytes) -> CurlUploadResponse:
    with tempfile.NamedTemporaryFile(delete=False) as temp_file:
        temp_file.write(data)
        temp_path = temp_file.name

    try:
        cmd = ['curl', '-sS', '-o', '-', '-w', '\n%{http_code}', '-X', 'POST', url]
        for key, value in headers.items():
            cmd.extend(['-H', f'{key}: {value}'])
        cmd.extend(['--data-binary', f'@{temp_path}'])

        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise Exception(result.stderr.strip() or 'curl upload failed')

        if '\n' not in result.stdout:
            raise Exception('curl upload returned unexpected output')

        body, status_code = result.stdout.rsplit('\n', 1)
        return CurlUploadResponse(int(status_code.strip()), body)
    finally:
        try:
            os.remove(temp_path)
        except OSError:
            pass


def upload_file_with_oss(policy_data: Dict, file_path: str):
    credentials = policy_data.get('credentials') or {}
    access_key = credentials.get('access_key')
    secret_key = credentials.get('secret_key')
    session_token = credentials.get('session_token')
    bucket_name = policy_data.get('bucket')
    endpoint = policy_data.get('url')
    region = policy_data.get('region')
    key = policy_data.get('key')

    if region:
        endpoint = f'https://{region}.aliyuncs.com'

    if not all([access_key, secret_key, session_token, bucket_name, endpoint, key]):
        raise Exception('missing oss upload credentials')

    auth = oss2.StsAuth(access_key, secret_key, session_token)
    bucket = oss2.Bucket(auth, endpoint, bucket_name)
    result = bucket.put_object_from_file(key, file_path, headers={'Content-Type': 'video/mp4'})

    if result.status >= 300:
        raise Exception(f'oss upload failed with status {result.status}')

    return {
        'key': key,
        'url': policy_data.get('data') or policy_data.get('access_url') or f"{endpoint.rstrip('/')}/{key}"
    }


def upload_file(token: str, file_path: str, key: str, fname: str):
    """
    上传文件到美图云存储
    
    Args:
        token: 上传令牌
        file_path: 本地文件路径
        key: 存储的key
        fname: 文件名
    """
    
    # 获取文件大小
    file_size = os.path.getsize(file_path)
    
    # 如果文件小于5MB，直接上传
    if file_size <= 5 * 1024 * 1024:
        return _upload_single_file(token, file_path, key, fname)
    else:
        return _upload_chunked_file(token, file_path, key, fname, file_size)

def _upload_single_file(token: str, file_path: str, key: str, fname: str):
    """上传单个文件（小于5MB）"""
    url = "https://upmt.meitudata.com/"
    
    with open(file_path, 'rb') as f:
        files = {
            'file': (fname, f, 'application/octet-stream'),
            'token': (None, token),
            'key': (None, key),
            'fname': (None, fname)
        }
        
        headers = {
            'Accept': '*/*',
            'Accept-Encoding': 'gzip, deflate, br, zstd',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'Host': 'upmt.meitudata.com',
            'Origin': 'https://www.kaipai.com',
            'Pragma': 'no-cache',
            'Referer': 'https://www.kaipai.com/',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'cross-site',
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
            'sec-ch-ua': '"Not;A=Brand";v="99", "Google Chrome";v="139", "Chromium";v="139"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"macOS"'
        }
        
        response = requests.post(url, files=files, headers=headers)
        return response

def _upload_chunked_file(token: str, file_path: str, key: str, fname: str, file_size: int):
    """分段上传大文件"""
    chunk_size = 4 * 1024 * 1024  # 4MB
    total_chunks = math.ceil(file_size / chunk_size)
    ctx_list = []  # 用于存储每个分块的上下文信息
    
    with open(file_path, 'rb') as f:
        for chunk_index in range(total_chunks):
            # 计算当前分块的大小
            current_chunk_size = min(chunk_size, file_size - chunk_index * chunk_size)
            
            # 读取分块数据
            chunk_data = f.read(current_chunk_size)
            
            if chunk_index == 0:
                # 第一个分块，使用固定大小的URL
                url = f"https://upmt.meitudata.com/mkblk/4194304"
            else:
                # 后续分块，根据实际大小生成URL
                url = f"https://upmt.meitudata.com/mkblk/{current_chunk_size}"
            
            # 构建请求头
            headers = {
                'Authorization': f'UpToken {token}',
                'Content-Type': 'application/octet-stream',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36'
            }
            
            # 上传分块
            response = _post_binary_with_curl(url, headers, chunk_data)
            
            if response.status_code != 200:
                raise Exception(f"分块 {chunk_index + 1}/{total_chunks} 上传失败: {response.text}")
            
            # 保存分块上下文信息（根据实际API响应结构调整）
            ctx = response.json().get('ctx') if response.json() else None
            ctx_list.append(ctx)
            
            print(f"已上传分块 {chunk_index + 1}/{total_chunks}")
    
    # 所有分块上传完成后，进行文件合成
    return _make_file(token, key, ctx_list, file_size, fname)

def _make_file(token: str, key: str, ctx_list: list, file_size: int, fname: str):
    """合成文件"""
    # 对key和fname进行base64编码
    key_base64 = base64.b64encode(key.encode('utf-8')).decode('utf-8')
    fname_base64 = base64.b64encode(fname.encode('utf-8')).decode('utf-8')
    
    # 构建URL
    url = f"https://upmt.meitudata.com/mkfile/{file_size}/key/{key_base64}/mimeType/dmlkZW8vbXA0/fname/{fname_base64}"
    
    # 构建请求头
    headers = {
        'Authorization': f'UpToken {token}',
        'Content-Type': 'text/plain',
        'Accept': '*/*',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Cache-Control': 'no-cache',
        'Connection': 'keep-alive',
        'Origin': 'https://www.kaipai.com',
        'Pragma': 'no-cache',
        'Referer': 'https://www.kaipai.com/',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'cross-site',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
        'sec-ch-ua': '"Not;A=Brand";v="99", "Google Chrome";v="139", "Chromium";v="139"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"macOS"'
    }
    
    # 构建请求体：ctx_list用逗号连接
    request_body = ','.join(ctx_list)
    
    # 发送请求
    response = requests.post(url, data=request_body, headers=headers)
    return response
# 使用示例
if __name__ == "__main__":
    # 参数示例
    token = "QCLO8M6CDWR6SHZCRXHX:1qm83fMRDg7SlAyaRjQ9ltydTdw=:eyJzY29wZSI6ImFjdGlvbi1jb21tb246d2ViX3ZpZGVvLzY4YjE1ZDE1N2M4YzhnMDByczFibjgxNDY3Lm1wNCIsImRlYWRsaW5lIjoxNzU2NTE0MTY1LCJpbnNlcnRPbmx5IjoxLCJjYWxsYmFja1VybCI6Imh0dHBzOi8vc3RyYXRlZ3kuYXBwLm1laXR1ZGF0YS5jb20vdXBsb2FkL2NhbGxiYWNrIiwiY2FsbGJhY2tCb2R5IjoiZG9tYWluPWh0dHBzOi8vYWN0aW9uLXdlYi5tZWl0dWRhdGEuY29tXHUwMDI2bmV3S2V5PSQoa2V5KVx1MDAyNmtleT13ZWJfdmlkZW8vNjhiMTVkMTU3YzhjOGcwMHJzMWJuODE0NjcubXA0XHUwMDI2dHlwZT13ZWJfdmlkZW9cdTAwMjZhcHBLZXk9YWN0aW9uLWNvbW1vblx1MDAyNnNlY3JldD1cdTAwMjZzdG9yYWdlPW10eXVuXHUwMDI2ZnNpemU9JChmc2l6ZSlcdTAwMjZtaW1lVHlwZT0kKG1pbWVUeXBlKVx1MDAyNmJ1Y2tldD0kKGJ1Y2tldClcdTAwMjZldGFnPSQoZXRhZylcdTAwMjZzaWduPWE3NmEyM2EyZjk3ZmVlMzcxN2MxOTRjZWFmZmE2MWQ2IiwiZnNpemVMaW1pdCI6NTM2ODcwOTEyMCwiZGV0ZWN0TWltZSI6MSwibWltZUxpbWl0IjoidmlkZW8vKjthcHBsaWNhdGlvbi9vY3RldC1zdHJlYW0iLCJkZWxldGVBZnRlckRheXMiOjF9"
    file_path = "/Users/wangbin/Downloads/成品.mp4"
    key = "web_video/68b15d157c8c8g00rs1bn81467.mp4"
    fname = str(uuid.uuid4())
    
    try:
        response = upload_file(token, file_path, key, fname)
        print(f"上传完成，状态码: {response.status_code}")
        print(f"响应内容: {response.text}")
    except Exception as e:
        print(f"上传失败: {e}")