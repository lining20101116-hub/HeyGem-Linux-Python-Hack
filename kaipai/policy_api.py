import requests
from typing import Dict, Any, Optional
import json
def make_meitu_request(params: Optional[Dict[str, str]] = None, 
                         headers: Optional[Dict[str, str]] = None) -> Optional[Dict[str, Any]]:
    """
    发起美拍上传策略请求（更灵活版本）
    
    Args:
        params: 请求参数字典
        headers: 请求头字典
        
    Returns:
        响应JSON数据或None
    """
    # 默认参数
    default_params = {
        'app': 'action-common',
        'count': '1',
        'sig': 'f06e1512d78a311a492e0b0746b083f8',
        'sigTime': '1756275453',
        'sigVersion': '1.2',
        'suffix': 'mp4',
        'type': 'web_video',
        'version': '2'
    }
    
    # 默认请求头
    default_headers = {
        'Accept': '*/*',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Connection': 'keep-alive',
        'Origin': 'https://www.kaipai.com',
        'Referer': 'https://www.kaipai.com/',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'cross-site',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
        'sec-ch-ua': '"Not;A=Brand";v="99", "Google Chrome";v="139", "Chromium";v="139"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"macOS"'
    }
    
    # 合并参数和请求头
    final_params = {**default_params, **(params or {})}
    final_headers = {**default_headers, **(headers or {})}
    
    url = 'https://strategy.app.meitudata.com/upload/policy'
    
    try:
        response = requests.get(url, params=final_params, headers=final_headers, timeout=30)
        response.raise_for_status()
        result=response.json()
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return result
    except Exception as e:
        print(f"发起美拍上传策略请求请求错误: {e}")
        return None

# 使用示例
if __name__ == "__main__":

    
    # 自定义参数
    custom_params = {
        'count': '1',
        'sig': '10b64058509eb552d4f2f11569ae8a6a',
        'sigTime':1756451160

    }
    make_meitu_request(custom_params)

    """
    [
  {
    "mtyun": {
      "token": "QCLO8M6CDWR6SHZCRXHX:iyyUW_altl9r-tqWB7l_3ITh928=:eyJzY29wZSI6ImFjdGlvbi1jb21tb246d2ViX3ZpZGVvLzY4YjE1Njk2NzRjY2Jvem5lbzJmYjgzNTk1Lm1wNCIsImRlYWRsaW5lIjoxNzU2NTEyNTAyLCJpbnNlcnRPbmx5IjoxLCJjYWxsYmFja1VybCI6Imh0dHBzOi8vc3RyYXRlZ3kuYXBwLm1laXR1ZGF0YS5jb20vdXBsb2FkL2NhbGxiYWNrIiwiY2FsbGJhY2tCb2R5IjoiZG9tYWluPWh0dHBzOi8vYWN0aW9uLXdlYi5tZWl0dWRhdGEuY29tXHUwMDI2bmV3S2V5PSQoa2V5KVx1MDAyNmtleT13ZWJfdmlkZW8vNjhiMTU2OTY3NGNjYm96bmVvMmZiODM1OTUubXA0XHUwMDI2dHlwZT13ZWJfdmlkZW9cdTAwMjZhcHBLZXk9YWN0aW9uLWNvbW1vblx1MDAyNnNlY3JldD1cdTAwMjZzdG9yYWdlPW10eXVuXHUwMDI2ZnNpemU9JChmc2l6ZSlcdTAwMjZtaW1lVHlwZT0kKG1pbWVUeXBlKVx1MDAyNmJ1Y2tldD0kKGJ1Y2tldClcdTAwMjZldGFnPSQoZXRhZylcdTAwMjZzaWduPWI3NTM1ODU0M2YyMzE3OTVmNjVmYmU0Y2E1M2RhNjYwIiwiZnNpemVMaW1pdCI6NTM2ODcwOTEyMCwiZGV0ZWN0TWltZSI6MSwibWltZUxpbWl0IjoidmlkZW8vKjthcHBsaWNhdGlvbi9vY3RldC1zdHJlYW0iLCJkZWxldGVBZnRlckRheXMiOjF9",
      "key": "web_video/68b1569674ccbozneo2fb83595.mp4",
      "data": "https://action-web.meitudata.com/web_video/68b1569674ccbozneo2fb83595.mp4",
      "bucket": "action-common",
      "url": "https://upmt.meitudata.com",
      "backup_url": "https://upmt.meitudata.com",
      "fop_url": "",
      "fsizeLimit": 5368709120,
      "quic_url": "",
      "quic_idle_timeout": 0,
      "quic_crypto_timeout": 0,
      "ttl": 60000,
      "access_url": "",
      "chunk_size": 2097152,
      "connect_timeout": 10,
      "socket_timeout": 40,
      "thread_num": 4,
      "block_size": 0,
      "retry_strategy": null,
      "threshold_size": 0
    },
    "order": [
      "mtyun"
    ]
  }
]
"""