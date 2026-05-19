import requests
import time
from typing import Optional, Dict, Any, Union

class MeituAPI:
    def __init__(self, base_cookies: Optional[Dict] = None):
        """
        初始化美图API客户端
        
        Args:
            base_cookies: 基础cookie配置
        """
        self.base_headers = {
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'Origin': 'https://www.kaipai.com',
            'Pragma': 'no-cache',
            'Referer': 'https://www.kaipai.com/',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'cross-site',
            'Sec-Fetch-Storage-Access': 'active',
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
            'sec-ch-ua': '"Not;A=Brand";v="99", "Google Chrome";v="139", "Chromium";v="139"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"macOS"'
        }
        
        self.base_cookies = base_cookies or {
            '__mt_web_client_id__': '1189857564',
            '__mt_web_login__': '1756449240',
            '__mt_uid__': '1649919611'
        }
    
    def get_formula_result(self, task_id: str, access_token: str, mt_web_access_token: str) -> Optional[Dict[Any, Any]]:
        """
        获取公式结果（单次请求）
        
        Args:
            task_id: 任务ID
            access_token: Access-Token
            mt_web_access_token: __mt_web_access_token__ cookie值
            
        Returns:
            API响应数据或None
        """
        url = "https://webapi-action.meitu.com/vg/smart_edit_recipe/get_formula_result.json"
        
        params = {'task_id': task_id}
        
        headers = self.base_headers.copy()
        headers['Access-Token'] = access_token
        
        cookies = self.base_cookies.copy()
        cookies['__mt_web_access_token__'] = mt_web_access_token
        
        try:
            response = requests.get(
                url, 
                params=params, 
                headers=headers, 
                cookies=cookies, 
                timeout=30
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"请求失败: {e}")
            return None
        except ValueError as e:
            print(f"JSON解析失败: {e}")
            return None
    
    def poll_formula_result(self, task_id: str, access_token: str, mt_web_access_token: str, 
                           max_attempts: int = 60, interval: float = 2.0) -> Optional[Dict[Any, Any]]:
        """
        轮询获取公式结果，直到任务完成或超时
        
        Args:
            task_id: 任务ID
            access_token: Access-Token
            mt_web_access_token: __mt_web_access_token__ cookie值
            max_attempts: 最大轮询次数，默认60次（约2分钟）
            interval: 轮询间隔时间（秒），默认2秒
            
        Returns:
            成功后的完整响应数据，或None（如果超时或失败）
        """
        print(f"开始轮询任务 {task_id}...")
        
        for attempt in range(1, max_attempts + 1):
            print(f"第 {attempt} 次尝试查询任务状态...")
            
            result = self.get_formula_result(task_id, access_token, mt_web_access_token)
            
            if result is None:
                print("请求失败，等待重试...")
                time.sleep(interval)
                continue
            
            # 检查响应中的meta code
            meta_code = result.get('meta', {}).get('code')
            
            if meta_code == 0:
                print("任务执行成功！")
                return result
            
            elif meta_code == 90001:
                print("任务执行中，继续等待...")
                # 可以在这里添加进度显示或其他状态信息
                
            else:
                error_msg = result.get('meta', {}).get('msg', '未知错误')
                error_detail = result.get('meta', {}).get('error', '')
                print(f"任务执行失败: {error_msg} - {error_detail}")
                return None
            
            # 如果不是最后一次尝试，等待指定间隔
            if attempt < max_attempts:
                time.sleep(interval)
        
        print(f"轮询超时，已达到最大尝试次数 {max_attempts} 次")
        return None

    def is_task_completed(self, result: Dict[Any, Any]) -> bool:
        """
        检查任务是否完成
        
        Args:
            result: API响应数据
            
        Returns:
            bool: 任务是否完成
        """
        meta_code = result.get('meta', {}).get('code')
        return meta_code == 0
    
    def is_task_in_progress(self, result: Dict[Any, Any]) -> bool:
        """
        检查任务是否正在执行中
        
        Args:
            result: API响应数据
            
        Returns:
            bool: 任务是否正在执行中
        """
        meta_code = result.get('meta', {}).get('code')
        return meta_code == 90001

# 使用示例
if __name__ == "__main__":
    # 创建API客户端实例
    meitu_api = MeituAPI()
    
    # 参数示例 - 实际使用时需要替换为真实的值
    task_id = "66ae7b85-f3f7-485b-a77e-eb6aa283dd57"
    access_token = "_v2NjI1N2M2N2IjMTc2NDIyNTIzOSMxMDQ4NjI3MyMyMyMyM2I3YjkzNDdjNTQ5YjRiOGFiOWViNTgwMDY1ZTcwMWVjI0hVQVdFSV9DTE9VRCNCSl9IVyM2OGIxNDlkNw=="
    mt_web_access_token = "S-9uT7Ph6J4GV_vygvJZuMF0oYtiGDUounozV6JzuRgwx9yekE3sra3v0F0U3B_iq-xgkiY1il9pvf4F7gFoT8kUoC9eOZsND1R8pDPoR7ZvAzM9ZLMcKOe9ZW14tdQxgXoAIiXM8h3JWzPQZda_TVHxZm8GemskM5uQGUJ7LScvx9sbvQp_Vs85xjEwP2P_R6WJ4QoWbFhTMecP9gP7GA%3D%3D"
    
    # 方式1: 单次请求
    print("=== 单次请求 ===")
    result = meitu_api.get_formula_result(task_id, access_token, mt_web_access_token)
    if result:
        if meitu_api.is_task_completed(result):
            print("任务已完成:", result)
        elif meitu_api.is_task_in_progress(result):
            print("任务执行中")
        else:
            print("任务状态未知")
    else:
        print("请求失败")
    
    # 方式2: 轮询请求（推荐）
    print("\n=== 轮询请求 ===")
    final_result = meitu_api.poll_formula_result(
        task_id, 
        access_token, 
        mt_web_access_token,
        max_attempts=30,  # 最多尝试30次
        interval=3.0      # 每次间隔3秒
    )
    
    if final_result:
        print("轮询成功，获取到完整结果")
        # 这里可以处理成功后的数据
        formula = final_result.get('response', {}).get('formula', {})
        status = final_result.get('response', {}).get('status')
        print(f"任务状态: {status}")
        print(f"公式版本: {formula.get('version')}")
        print(f"画布尺寸: {formula.get('canvas_size_width')}x{formula.get('canvas_size_height')}")
    else:
        print("轮询失败或超时")