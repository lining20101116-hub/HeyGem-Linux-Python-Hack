#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
开拍流程测试脚本
用于验证完整的开拍视频处理流程
"""

import os
import sys
import time
import json
import requests
from typing import Tuple, Optional, Dict

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from y_utils.logger import logger
from database import get_db_session, get_active_kaipai_config

# 测试参数
TEST_VIDEO_PATH = "result/grouped_mix/e58f199c-4986-4b4c-ac2a-27ac2dfc9992/final_output.mp4"
DB_TEMPLATE_ID = "1740048719723189"
KAIPAI_RECIPE_ID = 1740048719723189  # 数字类型的recipe_id (对应模板 WSEC0021)


class KaipaiWorkflowTest:
    """开拍流程测试类"""

    def __init__(self, video_path: str, recipe_id: int, output_filename: str = None, fallback_text: str = None):
        self.video_path = video_path
        self.recipe_id = recipe_id  # recipe_id 应该是整数类型
        self.output_filename = output_filename or "kaipai_video"
        # 备用文本：当音频识别为空时使用（如任务名称、封面标题等）
        # 如果没有提供，使用output_filename作为备用
        self.fallback_text = fallback_text or output_filename or os.path.splitext(os.path.basename(video_path))[0]
        self.access_token = None
        self.mt_web_access_token = None
        self.final_output_path = None

        # 加载配置
        self._load_config()
    
    def _load_config(self):
        """从数据库加载开拍配置"""
        try:
            db = get_db_session()
            config = get_active_kaipai_config(db)  # 获取激活的配置
            db.close()
            
            if not config:
                raise Exception("未找到开拍配置，请先在管理后台配置开拍token")
            
            self.access_token = config.access_token
            self.mt_web_access_token = config.mt_web_access_token
            
            logger.info(f"✓ 配置加载成功")
            logger.info(f"  access_token: {self.access_token[:20]}...")
            logger.info(f"  mt_web_access_token: {self.mt_web_access_token[:20]}...")
            
        except Exception as e:
            logger.error(f"配置加载失败: {e}")
            raise
    
    def step1_sign(self) -> Tuple[bool, Optional[dict]]:
        """步骤1: 获取上传签名"""
        try:
            logger.info("=" * 60)
            logger.info("步骤1: 获取上传签名")
            logger.info("=" * 60)
            
            url = "https://webapi-action.meitu.com/uploader/sign.json"
            
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.access_token,
                'Content-Type': 'application/json',
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.mt_web_access_token
            }
            
            payload = {
                "app": "action-common",
                "type": "web_video",
                "count": 1,
                "suffix": "mp4"
            }
            
            logger.info(f"请求URL: {url}")
            logger.info(f"请求payload: {json.dumps(payload, indent=2)}")
            
            response = requests.post(url, headers=headers, cookies=cookies, json=payload)
            
            logger.info(f"响应状态码: {response.status_code}")
            logger.info(f"响应内容: {json.dumps(response.json(), indent=2, ensure_ascii=False)}")
            
            if response.status_code != 200:
                raise Exception(f"请求失败，状态码: {response.status_code}")
            
            result = response.json()
            
            if result.get('meta', {}).get('code') != 0:
                error_msg = result.get('meta', {}).get('error', '未知错误')
                raise Exception(f"API返回错误: {error_msg}")
            
            sign_data = result.get('response', {})
            logger.info("✓ 签名获取成功")
            
            return True, sign_data
            
        except Exception as e:
            logger.error(f"✗ 签名获取失败: {e}")
            return False, None
    
    def step2_policy(self, sign_data: dict) -> Tuple[bool, Optional[dict]]:
        """步骤2: 获取上传策略"""
        try:
            logger.info("=" * 60)
            logger.info("步骤2: 获取上传策略")
            logger.info("=" * 60)
            
            url = "https://strategy.app.meitudata.com/upload/policy"
            
            headers = {
                'Accept': '*/*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Connection': 'keep-alive',
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'Sec-Fetch-Dest': 'empty',
                'Sec-Fetch-Mode': 'cors',
                'Sec-Fetch-Site': 'cross-site',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            
            # 使用GET请求，参数在query string中
            params = {
                'app': sign_data['params']['app'],
                'type': sign_data['params']['type'],
                'count': sign_data['params']['count'],
                'suffix': sign_data['params']['suffix'],
                'sig': sign_data['params']['sig'],
                'sigTime': sign_data['params']['sigTime'],
                'sigVersion': sign_data['params']['sigVersion'],
                'version': '2'
            }
            
            logger.info(f"请求URL: {url}")
            logger.info(f"请求params: {json.dumps(params, indent=2)}")
            
            response = requests.get(url, params=params, headers=headers)
            
            logger.info(f"响应状态码: {response.status_code}")
            logger.info(f"响应内容: {json.dumps(response.json(), indent=2, ensure_ascii=False)}")
            
            if response.status_code != 200:
                raise Exception(f"请求失败，状态码: {response.status_code}")
            
            # 这个API返回的是数组，不是带meta的对象
            result = response.json()
            
            if not isinstance(result, list) or len(result) == 0:
                raise Exception("未获取到上传策略")
            
            policy_data = result[0]
            logger.info("✓ 上传策略获取成功")
            
            return True, policy_data
            
        except Exception as e:
            logger.error(f"✗ 上传策略获取失败: {e}")
            return False, None
    
    def step3_upload(self, policy_data: dict) -> Tuple[bool, Optional[str]]:
        """步骤3: 上传视频文件"""
        try:
            logger.info("=" * 60)
            logger.info("步骤3: 上传视频文件")
            logger.info("=" * 60)

            if not os.path.exists(self.video_path):
                raise Exception(f"视频文件不存在: {self.video_path}")

            file_size = os.path.getsize(self.video_path)
            logger.info(f"视频文件: {self.video_path}")
            logger.info(f"文件大小: {file_size / 1024 / 1024:.2f} MB")

            # 根据 order 字段决定使用哪种上传方式
            order = policy_data.get('order', [])
            logger.info(f"上传策略order: {order}")

            # 优先使用 oss，其次 mtyun
            if 'oss' in order and 'oss' in policy_data:
                return self._upload_via_oss(policy_data['oss'])
            elif 'mtyun' in order and 'mtyun' in policy_data:
                return self._upload_via_mtyun(policy_data['mtyun'])
            elif 'oss' in policy_data:
                return self._upload_via_oss(policy_data['oss'])
            elif 'mtyun' in policy_data:
                return self._upload_via_mtyun(policy_data['mtyun'])
            else:
                raise Exception(f"不支持的上传策略格式: {list(policy_data.keys())}")

        except Exception as e:
            logger.error(f"✗ 视频上传失败: {e}")
            return False, None

    def _upload_via_oss(self, oss_policy: dict) -> Tuple[bool, Optional[dict]]:
        """通过阿里云 OSS 上传视频"""
        try:
            logger.info("使用 OSS 方式上传...")

            credentials = oss_policy.get('credentials', {})
            access_key = credentials.get('access_key')
            secret_key = credentials.get('secret_key')
            session_token = credentials.get('session_token')

            bucket = oss_policy.get('bucket')
            region = oss_policy.get('region')
            key = oss_policy.get('key')
            data_url = oss_policy.get('data')  # 最终的视频URL

            logger.info(f"OSS bucket: {bucket}")
            logger.info(f"OSS region: {region}")
            logger.info(f"OSS key: {key}")
            logger.info(f"最终URL: {data_url}")

            # 构建 OSS 上传 URL
            upload_url = f"https://{bucket}.{region}.aliyuncs.com/{key}"

            # 读取文件内容
            with open(self.video_path, 'rb') as f:
                file_content = f.read()

            # 使用签名上传
            import hashlib
            import hmac
            import base64
            from datetime import datetime

            # GMT 格式时间
            date_str = datetime.utcnow().strftime('%a, %d %b %Y %H:%M:%S GMT')
            content_type = 'video/mp4'

            # 构建签名字符串
            string_to_sign = f"PUT\n\n{content_type}\n{date_str}\nx-oss-security-token:{session_token}\n/{bucket}/{key}"

            # 计算签名
            signature = base64.b64encode(
                hmac.new(secret_key.encode('utf-8'), string_to_sign.encode('utf-8'), hashlib.sha1).digest()
            ).decode('utf-8')

            headers = {
                'Content-Type': content_type,
                'Date': date_str,
                'Authorization': f'OSS {access_key}:{signature}',
                'x-oss-security-token': session_token
            }

            logger.info("开始上传文件到 OSS...")
            response = requests.put(upload_url, data=file_content, headers=headers, timeout=300)

            logger.info(f"响应状态码: {response.status_code}")
            if response.status_code not in [200, 204]:
                logger.info(f"响应内容: {response.text}")
                raise Exception(f"OSS上传失败，状态码: {response.status_code}")

            logger.info(f"✓ OSS视频上传成功")
            logger.info(f"  key: {key}")
            logger.info(f"  url: {data_url}")

            # 等待服务端处理上传
            logger.info("等待服务端处理上传的文件...")
            time.sleep(3)

            return True, {"key": key, "url": data_url}

        except Exception as e:
            logger.error(f"✗ OSS上传失败: {e}")
            raise

    def _upload_via_mtyun(self, mtyun_policy: dict) -> Tuple[bool, Optional[dict]]:
        """通过美图云上传视频"""
        try:
            logger.info("使用 MTYUN 方式上传...")

            upload_url = mtyun_policy.get('url')
            token = mtyun_policy.get('token')
            key = mtyun_policy.get('key')

            logger.info(f"上传URL: {upload_url}")
            logger.info(f"上传key: {key}")

            with open(self.video_path, 'rb') as f:
                files = {'file': (os.path.basename(self.video_path), f, 'video/mp4')}
                data = {
                    'token': token,
                    'key': key
                }

                logger.info("开始上传文件...")
                response = requests.post(upload_url, files=files, data=data, timeout=300)

            logger.info(f"响应状态码: {response.status_code}")
            logger.info(f"响应内容: {response.text}")

            if response.status_code != 200:
                raise Exception(f"上传失败，状态码: {response.status_code}")

            # 解析上传响应
            upload_result = response.json()
            video_url = upload_result.get('data') or upload_result.get('url')

            logger.info(f"✓ MTYUN视频上传成功")
            logger.info(f"  key: {key}")
            logger.info(f"  url: {video_url}")

            # 等待服务端处理上传
            logger.info("等待服务端处理上传的文件...")
            time.sleep(3)

            return True, {"key": key, "url": video_url}

        except Exception as e:
            logger.error(f"✗ MTYUN上传失败: {e}")
            raise
    
    def step4_submit(self, video_data: dict) -> Tuple[bool, Optional[str]]:
        """步骤4: 提交视频并获取record_id"""
        try:
            logger.info("=" * 60)
            logger.info("步骤4: 提交视频")
            logger.info("=" * 60)
            
            url = "https://webapi-action.meitu.com/vm/editor/submit.json"
            
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.access_token,
                'Content-Type': 'application/json',
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.mt_web_access_token
            }
            
            # 使用完整的URL和文件名
            video_url = video_data['url']
            payload = {
                "url": video_url,
                "file_name": self.output_filename,
                "from": "web_editor"
            }
            
            logger.info(f"请求URL: {url}")
            logger.info(f"请求payload: {json.dumps(payload, indent=2)}")
            
            response = requests.post(url, headers=headers, cookies=cookies, json=payload)
            
            logger.info(f"响应状态码: {response.status_code}")
            
            # 完整打印响应内容
            try:
                response_json = response.json()
                logger.info(f"响应内容: {json.dumps(response_json, indent=2, ensure_ascii=False)}")
            except:
                logger.info(f"响应内容(文本): {response.text}")
            
            if response.status_code != 200:
                raise Exception(f"提交失败，状态码: {response.status_code}")
            
            result = response.json()
            
            # 检查meta.code
            meta_code = result.get('meta', {}).get('code')
            logger.info(f"meta.code: {meta_code}")
            
            if meta_code != 0:
                error_msg = result.get('meta', {}).get('error', '未知错误')
                msg = result.get('meta', {}).get('msg', '')
                logger.error(f"API返回错误代码: {meta_code}")
                logger.error(f"错误信息: {error_msg}")
                logger.error(f"消息: {msg}")
                raise Exception(f"API返回错误 (code={meta_code}): {error_msg or msg}")
            
            record_id = result.get('response', {}).get('record_id')
            
            if not record_id:
                raise Exception("未获取到record_id")
            
            logger.info(f"✓ 视频提交成功, record_id: {record_id}")
            
            # 等待视频处理完成
            logger.info("等待视频处理完成...")
            logger.info("注意：视频处理可能需要较长时间，请耐心等待...")
            
            max_attempts = 120  # 增加到10分钟
            for attempt in range(max_attempts):
                time.sleep(5)
                
                success, status = self.query_status(record_id)
                
                if success:
                    if status == 'completed':
                        logger.info("✓ 视频处理完成")
                        return True, str(record_id)
                    elif status == 'failed':
                        raise Exception("视频处理失败")
                
                # 只在关键节点打印日志
                if attempt % 10 == 0 or attempt < 5:
                    logger.info(f"等待处理... ({attempt + 1}/{max_attempts}) - 已等待 {(attempt + 1) * 5} 秒")
            
            # 如果超时，仍然返回record_id，因为可能只是处理慢
            logger.warning(f"视频处理超时，但record_id已获取: {record_id}")
            logger.warning("跳过步骤5-7，直接使用record_id进行后续测试")
            return True, str(record_id)
            
        except Exception as e:
            logger.error(f"✗ 提交视频失败: {e}")
            return False, None
    
    def query_status(self, record_id: str) -> Tuple[bool, Optional[str]]:
        """查询视频处理状态"""
        try:
            url = f"https://webapi-action.meitu.com/vm/editor/query.json?record_id={record_id}"
            
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.access_token,
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.mt_web_access_token
            }
            
            response = requests.get(url, headers=headers, cookies=cookies)
            
            if response.status_code != 200:
                return False, None
            
            result = response.json()
            logger.info(f"查询上传状态响应: {result}")
            response_data = result.get('response', {})
            init_status = response_data.get('init_status', 0)
            
            if init_status == 2:  # 处理完成
                return True, 'completed'
            elif init_status == 3:  # 处理失败
                return True, 'failed'
            else:
                return True, 'processing'
            
        except Exception as e:
            logger.error(f"查询状态失败: {e}")
            return False, None
    
    def step4_5_get_video_data(self, record_id: str) -> Tuple[bool, Optional[Dict]]:
        """步骤4.5: 获取视频处理数据（音频识别数据和视频信息）"""
        try:
            logger.info("=" * 60)
            logger.info("步骤4.5: 获取视频处理数据")
            logger.info("=" * 60)
            
            url = f"https://webapi-action.meitu.com/vm/editor/query.json?record_id={record_id}"
            
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.access_token,
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.mt_web_access_token
            }
            
            logger.info(f"请求URL: {url}")
            
            response = requests.get(url, headers=headers, cookies=cookies)
            
            logger.info(f"响应状态码: {response.status_code}")
            
            if response.status_code != 200:
                raise Exception(f"查询失败，状态码: {response.status_code}")
            
            result = response.json()
            logger.info(f"响应内容: {json.dumps(result, indent=2, ensure_ascii=False)}")
            
            if result.get('meta', {}).get('code') != 0:
                error_msg = result.get('meta', {}).get('error', '未知错误')
                raise Exception(f"API返回错误: {error_msg}")
            
            response_data = result.get('response', {})
            
            # 提取音频识别数据
            audio_recognizer_data = response_data.get('audio_recognizer_data', {})
            recognizer_result = audio_recognizer_data.get('recognizer_result', {})
            
            # 提取音频URL
            audio_url = audio_recognizer_data.get('audio_url', '')
            
            text = recognizer_result.get('text', '')
            word_list = recognizer_result.get('word_list', [])

            # 提取视频信息
            media_info = response_data.get('media_info', {})
            video_width = media_info.get('width', 1080)
            video_height = media_info.get('height', 1920)
            duration = response_data.get('duration', 0)
            video_duration = int(duration * 1000)  # 转换为毫秒

            # 构建用于formula的text列表
            text_list = []
            for item in word_list:
                text_list.append({
                    "start": item.get('start_time', 0),
                    "end": item.get('end_time', 0),
                    "text": item.get('word', ''),
                    "type": 0
                })

            # 【修复】当音频识别为空时，使用备用文本（任务名称/封面标题）
            if not text.strip() and not word_list and self.fallback_text:
                logger.warning(f"音频识别结果为空，使用备用文本: {self.fallback_text}")
                text = self.fallback_text
                # 构建覆盖整个视频时长的word_list
                word_list = [{
                    'word': self.fallback_text,
                    'start_time': 0,
                    'end_time': video_duration
                }]
                # 构建对应的text_list
                text_list = [{
                    "start": 0,
                    "end": video_duration,
                    "text": self.fallback_text,
                    "type": 0
                }]
            
            # 提取source视频URL
            source = response_data.get('source', '')
            
            video_data = {
                'text': text,
                'text_list': text_list,
                'word_list': word_list,
                'video_width': video_width,
                'video_height': video_height,
                'source_video_width': video_width,
                'source_video_height': video_height,
                'video_duration': video_duration,
                'source': source,
                'audio_url': audio_url
            }
            
            logger.info(f"✓ 视频数据获取成功")
            logger.info(f"  文本: {text}")
            logger.info(f"  句子数: {len(text_list)}")
            logger.info(f"  词语数: {len(word_list)}")
            logger.info(f"  视频尺寸: {video_width}x{video_height}")
            logger.info(f"  视频时长: {video_duration}ms ({duration}s)")
            
            return True, video_data
            
        except Exception as e:
            logger.error(f"✗ 获取视频数据失败: {e}")
            return False, None
    
    def step5_formula(self, video_data: Dict) -> Tuple[bool, Optional[str]]:
        """步骤5: 应用开拍配方"""
        try:
            logger.info("=" * 60)
            logger.info("步骤5: 应用开拍配方")
            logger.info("=" * 60)
            
            url = "https://webapi-action.meitu.com/vg/smart_edit_recipe/formula.json"
            
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.access_token,
                'Content-Type': 'application/json',
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.mt_web_access_token
            }
            
            # 使用完整的视频数据构建payload
            payload = {
                "recipe_id": self.recipe_id,
                "from": "web_editor",
                "text": video_data.get('text_list', []),
                "word_list": video_data.get('word_list', []),
                "video_width": video_data.get('video_width', 1080),
                "video_height": video_data.get('video_height', 1920),
                "source_video_width": video_data.get('source_video_width', 1080),
                "source_video_height": video_data.get('source_video_height', 1920),
                "video_duration": video_data.get('video_duration', 0),
                "switch_info": {
                    "title": 1,
                    "music": 0,
                    "sound": 1
                }
            }
            
            logger.info(f"请求URL: {url}")
            logger.info(f"请求payload: {json.dumps(payload, indent=2, ensure_ascii=False)}")
            
            response = requests.post(url, headers=headers, cookies=cookies, json=payload)
            
            logger.info(f"响应状态码: {response.status_code}")
            
            try:
                response_json = response.json()
                logger.info(f"响应内容: {json.dumps(response_json, indent=2, ensure_ascii=False)}")
            except:
                logger.info(f"响应内容(文本): {response.text}")
            
            if response.status_code != 200:
                raise Exception(f"请求失败，状态码: {response.status_code}")
            
            result = response.json()
            
            if result.get('meta', {}).get('code') != 0:
                error_msg = result.get('meta', {}).get('error', '未知错误')
                msg = result.get('meta', {}).get('msg', '')
                raise Exception(f"API返回错误: {error_msg or msg}")
            
            task_id = result.get('response', {}).get('task_id')
            
            if not task_id:
                raise Exception("未获取到task_id")
            
            logger.info(f"✓ 配方应用成功, task_id: {task_id}")
            
            return True, str(task_id)
            
        except Exception as e:
            logger.error(f"✗ 配方应用失败: {e}")
            return False, None
    
    def step5_5_get_formula_result(self, task_id: str) -> Tuple[bool, Optional[Dict]]:
        """步骤5.5: 查询配方处理结果"""
        try:
            logger.info("=" * 60)
            logger.info("步骤5.5: 查询配方处理结果")
            logger.info("=" * 60)
            
            url = f"https://webapi-action.meitu.com/vg/smart_edit_recipe/get_formula_result.json?task_id={task_id}"
            
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.access_token,
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.mt_web_access_token
            }
            
            logger.info(f"请求URL: {url}")
            
            # 轮询查询配方处理结果
            max_attempts = 60  # 最多查询5分钟
            for attempt in range(max_attempts):
                if attempt > 0:
                    time.sleep(5)
                
                response = requests.get(url, headers=headers, cookies=cookies)
                
                if attempt == 0 or attempt % 6 == 0:  # 每30秒打印一次
                    logger.info(f"响应状态码: {response.status_code}")
                
                if response.status_code != 200:
                    if attempt < max_attempts - 1:
                        continue
                    raise Exception(f"查询失败，状态码: {response.status_code}")
                
                result = response.json()
                
                if result.get('meta', {}).get('code') != 0:
                    error_msg = result.get('meta', {}).get('error', '未知错误')
                    if attempt < max_attempts - 1:
                        logger.info(f"等待配方处理... ({attempt + 1}/{max_attempts})")
                        continue
                    raise Exception(f"API返回错误: {error_msg}")
                
                response_data = result.get('response', {})
                status = response_data.get('status', 0)
                
                if status == 1:  # 处理完成
                    formula_data = response_data.get('formula', {})
                    logger.info(f"✓ 配方处理完成")
                    logger.info(f"响应内容: {json.dumps(result, indent=2, ensure_ascii=False)}")
                    return True, formula_data
                
                if attempt % 6 == 0:  # 每30秒打印一次
                    logger.info(f"配方处理中... ({attempt + 1}/{max_attempts})")
            
            raise Exception("配方处理超时")
            
        except Exception as e:
            logger.error(f"✗ 查询配方结果失败: {e}")
            return False, None
    
    def step6_export(self, record_id: str, formula_data: Dict, video_duration: int) -> Tuple[bool, Optional[str]]:
        """步骤6: 导出视频"""
        try:
            logger.info("=" * 60)
            logger.info("步骤6: 导出视频")
            logger.info("=" * 60)
            
            url = "https://webapi-action.meitu.com/vm/editor/export.json"
            
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.access_token,
                'Content-Type': 'application/json',
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.mt_web_access_token
            }
            
            # 从formula_data中提取material_list作为resources
            # 注意：material_list可能在多个位置：
            # 1. 顶层formula.material_list（音效、视频效果、背景音乐等）
            # 2. subtitle[].formula.material_list（字体、美术字体、文本动画等）
            material_list = formula_data.get('material_list', {})
            
            # 同时提取subtitle中的material_list
            subtitle_material_lists = []
            if 'subtitle' in formula_data:
                for subtitle in formula_data['subtitle']:
                    if 'formula' in subtitle and 'material_list' in subtitle['formula']:
                        subtitle_material_lists.append(subtitle['formula']['material_list'])
            
            # 构建resources数据
            resources_data = {
                "fonts": [],
                "medias": [],
                "materials": [],
                "customs": []
            }
            
            # 用于去重的集合
            added_font_ids = set()
            added_material_ids = set()
            added_custom_ids = set()
            
            # 函数：从一个material_list提取资源
            def extract_from_material_list(mlist):
                # 提取字体资源
                if 'font_list' in mlist:
                    for font in mlist['font_list']:
                        font_id = font.get('id') or font.get('id_str', '')
                        font_id_str = str(font_id)
                        if font_id_str and font_id_str not in added_font_ids:
                            resources_data['fonts'].append({
                                "id": font_id_str,
                                "url": font.get('zip_url', ''),
                                "name": font.get('postscript_name', '') or font.get('name', '')
                            })
                            added_font_ids.add(font_id_str)
                
                # 提取美术字体资源到materials
                if 'art_font_list' in mlist:
                    for material in mlist['art_font_list']:
                        material_id = material.get('id') or material.get('id_str', '')
                        material_id_str = str(material_id)
                        if material_id_str and material_id_str not in added_material_ids:
                            resources_data['materials'].append({
                                "id": material_id_str,
                                "url": material.get('zip_url', '')
                            })
                            added_material_ids.add(material_id_str)
                
                # 提取文本动画资源到materials
                if 'text_animation_list' in mlist:
                    for anim in mlist['text_animation_list']:
                        anim_id = anim.get('id') or anim.get('id_str', '')
                        anim_id_str = str(anim_id)
                        if anim_id_str and anim_id_str not in added_material_ids:
                            resources_data['materials'].append({
                                "id": anim_id_str,
                                "url": anim.get('zip_url', '')
                            })
                            added_material_ids.add(anim_id_str)
                
                # 提取音效资源到customs
                if 'sound_effect_list' in mlist:
                    for sound in mlist['sound_effect_list']:
                        sound_id = sound.get('id') or sound.get('id_str', '')
                        sound_id_str = str(sound_id)
                        if sound_id_str and sound_id_str not in added_custom_ids:
                            resources_data['customs'].append({
                                "id": sound_id_str,
                                "url": sound.get('url', '')
                            })
                            added_custom_ids.add(sound_id_str)
                
                # 提取背景音乐到customs
                if 'background_music_list' in mlist:
                    for music in mlist['background_music_list']:
                        music_id = music.get('id') or music.get('id_str', '')
                        music_id_str = str(music_id)
                        if music_id_str and music_id_str not in added_custom_ids:
                            resources_data['customs'].append({
                                "id": music_id_str,
                                "url": music.get('url', '')
                            })
                            added_custom_ids.add(music_id_str)
                
                # 提取text_additional_bubble_list到materials
                if 'text_additional_bubble_list' in mlist:
                    for bubble in mlist['text_additional_bubble_list']:
                        bubble_id = bubble.get('id') or bubble.get('id_str', '')
                        bubble_id_str = str(bubble_id)
                        if bubble_id_str and bubble_id_str not in added_material_ids:
                            resources_data['materials'].append({
                                "id": bubble_id_str,
                                "url": bubble.get('zip_url', '')
                            })
                            added_material_ids.add(bubble_id_str)
                
                # 提取video_effect_list到materials
                if 'video_effect_list' in mlist:
                    for effect in mlist['video_effect_list']:
                        effect_id = effect.get('id') or effect.get('id_str', '')
                        effect_id_str = str(effect_id)
                        if effect_id_str and effect_id_str not in added_material_ids:
                            resources_data['materials'].append({
                                "id": effect_id_str,
                                "url": effect.get('zip_url', '')
                            })
                            added_material_ids.add(effect_id_str)
            
            # 先从subtitle中的material_list提取（包含字体等）
            for sub_mlist in subtitle_material_lists:
                extract_from_material_list(sub_mlist)
            
            # 再从顶层material_list提取（包含音效、背景音乐等）
            extract_from_material_list(material_list)
            
            # 从formula中提取medias信息
            if 'medias' in formula_data and formula_data['medias']:
                for media in formula_data['medias']:
                    material_library_id = media.get('material_library_id')
                    resource_url = media.get('resource_url', '')
                    if material_library_id and resource_url:
                        # 如果resource_url是相对路径，需要补全
                        if resource_url.startswith('/'):
                            resource_url = f"https://action-web.meitudata.com{resource_url}"
                        resources_data['medias'].append({
                            "id": str(material_library_id),
                            "url": resource_url
                        })
            
            # 获取画布尺寸
            canvas_width = formula_data.get('canvas_size_width', 1080)
            canvas_height = formula_data.get('canvas_size_height', 1920)
            
            # 根据开拍data.md中的成功示例，需要构建扁平化的formula结构
            # 而不是使用嵌套的subtitle结构
            
            # 构建扁平化的formula
            export_formula = {
                "version": 209,
                "minimum_supported_version": 0,
                "platform": "",
                "app_version": "",
                "canvas_ratio": 0,
                "canvas_size_width": canvas_width,
                "canvas_size_height": canvas_height,
                "canvas_apply_all": False,
                "filter_apply_all": False,
                "transition_apply_all": False,
                "color_apply_all": False,
                "opening_animation_apply_all": False,
                "ending_animation_apply_all": False,
                "group_animation_apply_all": False,
                "topic_material_id": 0,
                "arkernel_bundle_path": "",
                "timeline_duration": 0,
                "timeline_mode": 0,
                "transition_start_percent": 0,
                "medias": [],
                "bubbles": [],
                "musics": []
            }
            
            # 从步骤4.5获取的视频数据中构建medias信息
            # 使用步骤4.5中获取的source视频URL
            source_video_url = self.video_data.get('source', '') if hasattr(self, 'video_data') else ''
            logger.info(f"source_video_url: {source_video_url}")
            if source_video_url:
                # 生成一个material_library_id（使用record_id的一部分）
                material_library_id = int(str(record_id)[-10:]) if record_id else 0
                
                export_formula['medias'].append({
                    "duration": video_duration,
                    "in_Xduration": 0,
                    "out_Xduration": 0,
                    "file_start_time": 0,
                    "resource_type": 2,
                    "origin_volume": 0,
                    "locked": False,
                    "resource_url": source_video_url,
                    "frame_rate": -1,
                    "auto_fill": False,
                    "material_library_id": material_library_id,
                    "alpha": 1,
                    "edit": {
                        "background_color": "#00000000",
                        "background_blur": False,
                        "center_x": 0.5,
                        "center_y": 0.5,
                        "fill_mode": 0,
                        "width": canvas_width,
                        "height": canvas_height,
                        "rotate": 0,
                        "scale_slider_value": 0,
                        "deformation": True,
                        "flip": 0,
                        "visible": True
                    },
                    "speed": {
                        "change_speed_mode": 1,
                        "value": 1,
                        "curve_speed_timings": [],
                        "curve_speed_values": [],
                        "voice_mode": 0
                    }
                })
            
            # 从subtitle中提取bubbles信息
            logger.info(f"检查subtitle字段: {'subtitle' in formula_data}")
            if 'subtitle' in formula_data:
                logger.info(f"subtitle数量: {len(formula_data['subtitle']) if formula_data['subtitle'] else 0}")
            else:
                logger.info("formula_data中没有subtitle字段")
                
            if 'subtitle' in formula_data and formula_data['subtitle']:
                track_id_counter = -1078638536
                formula_zorder_counter = -1
                for i, subtitle in enumerate(formula_data['subtitle']):
                    logger.info(f"处理subtitle[{i}]: {'formula' in subtitle}, {'bubbles' in subtitle.get('formula', {})}")
                    
                    # 处理有bubbles字段的情况
                    if 'formula' in subtitle and 'bubbles' in subtitle['formula']:
                        bubbles_count = len(subtitle['formula']['bubbles'])
                        logger.info(f"subtitle[{i}]包含{bubbles_count}个bubbles")
                        for bubble in subtitle['formula']['bubbles']:
                            # 构建完整的bubble结构
                            complete_bubble = {
                                "start_time": bubble.get('start_time', 0),
                                "end_time": bubble.get('end_time', 0),
                                "classify_id": 0,
                                "category_id": 0,
                                "type": 1,
                                "material_id": bubble.get('material_id', 0),
                                "cloud_key": "",
                                "level": -1,
                                "formula_zorder": formula_zorder_counter,
                                "modelFamily": "bubble",
                                "modelType": 20003,
                                "track_id": track_id_counter,
                                "animation_text_diff": bubble.get('animation_text_diff', False),
                                "alpha": 1,
                                "global_color": "#00000000",
                                "mixed_mode": 1,
                                "text_behind_human": False,
                                "view_info": {
                                    "center_x": bubble.get('view_info', {}).get('center_x', 0.5),
                                    "center_y": bubble.get('view_info', {}).get('center_y', 0.5),
                                    "center_flag": 1,
                                    "scale": 0,
                                    "zoom_scale": bubble.get('view_info', {}).get('zoom_scale', 1.0),
                                    "alpha": bubble.get('view_info', {}).get('alpha', 1.0),
                                    "rotate": 0,
                                    "is_horizontalflip": False,
                                    "size_w": 0,
                                    "size_h": 0,
                                    "watermark_type": -1,
                                    "staggered": 0,
                                    "space": 0,
                                    "single_rotate": 0,
                                    "text_pieces": bubble.get('view_info', {}).get('text_pieces', [])
                                },
                                "animations": bubble.get('animations', []) if bubble.get('animations') else []
                            }
                            export_formula['bubbles'].append(complete_bubble)
                            track_id_counter += 1
                            formula_zorder_counter += 1
                    
                    # 处理有keyword_list字段的情况（新模板格式）
                    elif 'formula' in subtitle and 'keyword_list' in subtitle['formula']:
                        keyword_list = subtitle['formula']['keyword_list']
                        logger.info(f"subtitle[{i}]包含{len(keyword_list)}个keywords，尝试构建bubbles")
                        
                        # 从keyword_list构建bubbles
                        # 需要从原始text数据中获取时间信息
                        text_data = self.video_data.get('text_list', [])
                        for j, keyword in enumerate(keyword_list):
                            text = keyword.get('text', '')
                            index = keyword.get('index', j)
                            
                            # 从text_data中查找对应的时间信息
                            start_time = 0
                            end_time = 0
                            if index < len(text_data):
                                start_time = text_data[index].get('start', 0)
                                end_time = text_data[index].get('end', 0)
                            
                            if start_time < end_time and text:
                                # 构建bubble结构
                                complete_bubble = {
                                    "start_time": start_time,
                                    "end_time": end_time,
                                    "classify_id": 0,
                                    "category_id": 0,
                                    "type": 1,
                                    "material_id": 605128500,  # 使用默认材质ID
                                    "cloud_key": "",
                                    "level": -1,
                                    "formula_zorder": formula_zorder_counter,
                                    "modelFamily": "bubble",
                                    "modelType": 20003,
                                    "track_id": track_id_counter,
                                    "animation_text_diff": True,
                                    "alpha": 1,
                                    "global_color": "#00000000",
                                    "mixed_mode": 1,
                                    "text_behind_human": False,
                                    "view_info": {
                                        "center_x": 0.5,
                                        "center_y": 0.75,
                                        "center_flag": 1,
                                        "scale": 0,
                                        "zoom_scale": 1.0,
                                        "alpha": 1,
                                        "rotate": 0,
                                        "is_horizontalflip": False,
                                        "size_w": 0,
                                        "size_h": 0,
                                        "watermark_type": -1,
                                        "staggered": 0,
                                        "space": 0,
                                        "single_rotate": 0,
                                        "text_pieces": [
                                            {
                                                "text": text,
                                                "text_color": "#ffffffff",
                                                "font_id": 100100030,
                                                "font_name": "WenYue-XinQingNianTi-W8",
                                                "text_alpha": 1,
                                                "text_alignment": 1,
                                                "visible": True,
                                                "text_bg_alpha": 1,
                                                "text_backgroundcolor": "#000000ff",
                                                "support_text_color_background": True,
                                                "text_bg_radius": 0,
                                                "text_bg_extend_x": 0,
                                                "text_bg_extend_y": 0,
                                                "support_stroke": True,
                                                "stroke_color": "#000000ff",
                                                "stroke_width": 1,
                                                "stroke_color_alpha": 1,
                                                "support_shadow": True,
                                                "show_shadow": True,
                                                "shadow_color": "#000000ff",
                                                "shadow_alpha": 1,
                                                "shadow_angle": -45,
                                                "shadow_offset": 5.656854249492381,
                                                "shadow_blur_radius": 4.269999980926514,
                                                "support_outer_glow": True,
                                                "outer_glow_color": "#ff00008c",
                                                "outer_glow_alpha": 0.56,
                                                "outer_glow_width": 0.86,
                                                "outer_glow_blur": 1.26,
                                                "line_space": -57,
                                                "word_space": -5
                                            }
                                        ]
                                    },
                                    "animations": []
                                }
                                export_formula['bubbles'].append(complete_bubble)
                                track_id_counter += 1
                                formula_zorder_counter += 1
                                logger.info(f"✓ 已添加keyword[{j}]到bubbles: {text}")
                    
                    # 处理其他可能的格式
                    else:
                        logger.info(f"subtitle[{i}]格式不支持，跳过")
            
            # 添加原始视频音频到musics数组
            if hasattr(self, 'video_data') and self.video_data.get('audio_url'):
                audio_url = self.video_data['audio_url']
                audio_id = f"{record_id}_audio"
                
                original_audio_music = {
                    "start_time": 0,
                    "end_time": video_duration,
                    "music_volume": 1,
                    "music_start_time": 0,
                    "music_name": "",
                    "music_type": 0,  # 0 = original video audio
                    "resource_url": audio_url,
                    "material_id": audio_id,
                    "level": 0,
                    "start_time_inset": -1,
                    "music_url": "",
                    "rhythm_switch": False,
                    "rhythm_tab": 0,
                    "modelFamily": "music",
                    "modelType": 4,
                    "fade_in_duration": -1,
                    "fade_out_duration": -1,
                    "music_operation_type": 0,
                    "repeat": False,
                    "speed": {
                        "change_speed_mode": 1,
                        "value": 1,
                        "curve_speed_timings": [],
                        "curve_speed_values": [],
                        "voice_mode": 0
                    }
                }
                export_formula['musics'].insert(0, original_audio_music)  # 插入到开头
                logger.info(f"✓ 已添加原始视频音频到musics数组: {audio_url}")
            
            # 从formula_data中提取musics信息
            if 'musics' in formula_data and formula_data['musics']:
                for music in formula_data['musics']:
                    export_formula['musics'].append(music)
            
            # 如果没有musics，从background_music_list构建
            if not export_formula['musics'] and 'background_music_list' in formula_data:
                logger.info(f"从background_music_list构建musics，数量: {len(formula_data['background_music_list'])}")
                
                # 从material_list中获取音乐详细信息
                music_details = {}
                if 'material_list' in formula_data and 'background_music_list' in formula_data['material_list']:
                    for music_detail in formula_data['material_list']['background_music_list']:
                        music_details[music_detail.get('id', '')] = music_detail
                
                for music in formula_data['background_music_list']:
                    music_id = music.get('id', '')
                    music_detail = music_details.get(music_id, {})
                    
                    logger.info(f"处理音乐: {music_detail.get('name', 'Unknown')}, URL: {music_detail.get('url', 'No URL')}")
                    
                    export_formula['musics'].append({
                        "start_time": music.get('start', 0),
                        "end_time": video_duration if music.get('end', -1) == -1 else music.get('end', video_duration),
                        "music_volume": music.get('music_volume', 0.5),
                        "music_start_time": music.get('start', 0),
                        "music_name": music_detail.get('name', ''),
                        "music_type": 0,
                        "resource_url": music_detail.get('url', ''),
                        "material_id": music.get('material_id', 0),
                        "level": 0,
                        "start_time_inset": -1,
                        "music_url": "",
                        "rhythm_switch": False,
                        "rhythm_tab": 0,
                        "modelFamily": "music",
                        "modelType": 4,
                        "fade_in_duration": -1,
                        "fade_out_duration": -1,
                        "music_operation_type": 0,
                        "repeat": False,
                        "speed": {
                            "change_speed_mode": 1,
                            "value": 1,
                            "curve_speed_timings": [],
                            "curve_speed_values": [],
                            "voice_mode": 0
                        }
                    })
            
            # 将export_formula中的medias添加到resources_data
            if export_formula['medias']:
                for media in export_formula['medias']:
                    media_id = str(media.get('material_library_id', ''))
                    if media_id:
                        resources_data['medias'].append({
                            "id": media_id,
                            "url": media.get('resource_url', '')
                        })
            
            # 添加原始音频到customs数组
            if hasattr(self, 'video_data') and self.video_data.get('audio_url'):
                audio_url = self.video_data['audio_url']
                audio_id = f"{record_id}_audio"
                resources_data['customs'].append({
                    "id": audio_id,
                    "url": audio_url
                })
                logger.info(f"✓ 已添加原始音频到customs: {audio_url}")
            
            # 构建payload
            payload = {
                "record_id": int(record_id),  # 必须是整数类型
                "formula": json.dumps(export_formula, separators=(',', ':')),
                "export_ratio_type": 2,
                "canvas_size_height": canvas_height,
                "canvas_size_width": canvas_width,
                "resources": resources_data,
                "duration": video_duration
            }
            
            logger.info(f"请求URL: {url}")
            logger.info(f"record_id: {record_id}")
            logger.info(f"canvas_size: {canvas_width}x{canvas_height}")
            logger.info(f"duration: {video_duration}ms")
            logger.info(f"resources包含: fonts={len(resources_data['fonts'])}, materials={len(resources_data['materials'])}, customs={len(resources_data['customs'])}, medias={len(resources_data['medias'])}")
            
            # 详细输出resources内容用于调试
            if resources_data['fonts']:
                logger.info(f"fonts示例: {resources_data['fonts'][0]}")
            if resources_data['materials']:
                logger.info(f"materials示例: {resources_data['materials'][0]}")
            if resources_data['customs']:
                logger.info(f"customs示例: {resources_data['customs'][0]}")
            
            # 输出formula关键信息
            logger.info(f"formula包含的顶层字段: {list(export_formula.keys())}")
            if 'subtitle' in export_formula:
                logger.info(f"subtitle数量: {len(export_formula['subtitle'])}")
            if 'bubbles' in export_formula:
                logger.info(f"bubbles数量: {len(export_formula['bubbles']) if export_formula['bubbles'] else 0}")
            
            # 保存formula到文件用于调试
            formula_debug_file = '/tmp/kaipai_export_formula_debug.json'
            try:
                with open(formula_debug_file, 'w', encoding='utf-8') as f:
                    json.dump(export_formula, f, ensure_ascii=False, indent=2)
                logger.info(f"formula已保存到: {formula_debug_file}")
            except Exception as e:
                logger.warning(f"保存formula失败: {e}")
            
            # 输出完整payload（但formula太长就不输出了）
            payload_debug = dict(payload)
            formula_str = payload_debug['formula']
            if len(formula_str) > 500:
                payload_debug['formula'] = f"{formula_str[:500]}... (共{len(formula_str)}字符)"
            logger.info(f"payload关键信息: {json.dumps(payload_debug, ensure_ascii=False, indent=2)}")
            
            response = requests.post(url, headers=headers, cookies=cookies, json=payload, timeout=60)
            
            logger.info(f"响应状态码: {response.status_code}")
            
            try:
                response_json = response.json()
                logger.info(f"响应内容: {json.dumps(response_json, indent=2, ensure_ascii=False)}")
            except:
                logger.info(f"响应内容(文本): {response.text}")
            
            if response.status_code != 200:
                raise Exception(f"请求失败，状态码: {response.status_code}")
            
            result = response.json()
            
            if result.get('meta', {}).get('code') != 0:
                error_msg = result.get('meta', {}).get('error', '未知错误')
                msg = result.get('meta', {}).get('msg', '')
                raise Exception(f"API返回错误: {error_msg or msg}")
            
            # 注意：导出返回的是outside_task_id，不是task_id
            outside_task_id = result.get('response', {}).get('outside_task_id')
            returned_record_id = result.get('response', {}).get('record_id')
            
            if not outside_task_id:
                raise Exception("未获取到outside_task_id")
            
            logger.info(f"✓ 导出任务创建成功")
            logger.info(f"  outside_task_id: {outside_task_id}")
            logger.info(f"  record_id: {returned_record_id}")
            
            return True, str(outside_task_id)
            
        except Exception as e:
            logger.error(f"✗ 导出失败: {e}")
            return False, None
    
    def step7_query_export(self, record_id: str) -> Tuple[bool, Optional[str]]:
        """步骤7: 查询导出结果"""
        try:
            logger.info("=" * 60)
            logger.info("步骤7: 查询导出结果")
            logger.info("=" * 60)
            
            url = "https://webapi-action.meitu.com/vm/editor/record_list.json"
            
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.access_token,
                'Content-Type': 'application/json',
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.mt_web_access_token
            }
            
            payload = {
                "record_ids": [int(record_id)],
                "page_size": 99
            }
            
            logger.info(f"请求URL: {url}")
            logger.info(f"请求参数: {json.dumps(payload, indent=2, ensure_ascii=False)}")
            
            # 轮询等待导出完成
            max_attempts = 120  # 最多等待10分钟
            network_retry_count = 0  # 网络重试计数
            max_network_retries = 5  # 最大网络重试次数

            for attempt in range(max_attempts):
                if attempt > 0:
                    time.sleep(5)

                # 增加网络请求重试机制
                response = None
                for retry in range(3):
                    try:
                        response = requests.post(url, headers=headers, cookies=cookies, json=payload, timeout=30)
                        network_retry_count = 0  # 成功后重置计数
                        break
                    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as net_err:
                        network_retry_count += 1
                        if retry < 2:
                            logger.warning(f"网络请求失败，{retry + 1}/3 次重试中... 错误: {net_err}")
                            time.sleep(3 * (retry + 1))  # 指数退避
                        else:
                            if network_retry_count >= max_network_retries:
                                raise Exception(f"网络连接持续失败，已重试 {network_retry_count} 次: {net_err}")
                            logger.warning(f"网络请求失败，等待下一轮轮询... (累计网络错误: {network_retry_count}/{max_network_retries})")
                            continue

                if response is None:
                    continue  # 网络错误，继续下一轮轮询

                logger.info(f"响应状态码: {response.status_code}")
                logger.info(f"响应内容: {json.dumps(response.json(), indent=2, ensure_ascii=False)}")
                
                if response.status_code == 200:
                    result = response.json()
                    
                    if result.get('meta', {}).get('code') == 0:
                        response_data = result.get('response', {})
                        
                        # 检查是否有记录列表
                        if 'list' in response_data and len(response_data['list']) > 0:
                            record = response_data['list'][0]  # 取第一个记录
                            export_status = record.get('export_status', 0)
                            
                            if export_status == 2:  # 导出完成
                                download_url = record.get('download_url', '')
                                if download_url:
                                    logger.info(f"✓ 导出完成")
                                    logger.info(f"下载URL: {download_url}")
                                    return True, download_url
                            elif export_status == 3:  # 导出失败
                                error_msg = record.get('err_msg', '未知错误')
                                raise Exception(f"导出失败: {error_msg}")
                            else:
                                # 正在导出中
                                if attempt % 10 == 0 or attempt < 3:
                                    logger.info(f"导出中... 状态={export_status} ({attempt + 1}/{max_attempts})")
                        else:
                            # 没有记录，可能还在处理中
                            if attempt % 10 == 0:
                                logger.info(f"等待导出... ({attempt + 1}/{max_attempts})")
                    else:
                        if attempt % 10 == 0:
                            logger.info(f"等待导出... ({attempt + 1}/{max_attempts})")
                else:
                    if attempt % 10 == 0:
                        logger.info(f"查询中... 状态码={response.status_code} ({attempt + 1}/{max_attempts})")
            
            raise Exception("导出超时")
            
        except Exception as e:
            logger.error(f"✗ 查询导出结果失败: {e}")
            return False, None
    
    def step8_download(self, video_url: str) -> Tuple[bool, Optional[str]]:
        """步骤8: 下载视频到本地"""
        try:
            logger.info("=" * 60)
            logger.info("步骤8: 下载视频到本地")
            logger.info("=" * 60)
            
            # 创建输出目录
            output_dir = "result/kaipai_output"
            os.makedirs(output_dir, exist_ok=True)
            
            # 生成文件名
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            output_filename = f"{self.output_filename}_{timestamp}.mp4"
            output_path = os.path.join(output_dir, output_filename)
            
            logger.info(f"视频URL: {video_url}")
            logger.info(f"保存路径: {output_path}")
            
            # 下载视频
            response = requests.get(video_url, stream=True, timeout=300)
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            logger.info(f"文件大小: {total_size / 1024 / 1024:.2f} MB")
            
            downloaded_size = 0
            with open(output_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded_size += len(chunk)
                        
                        # 每10MB打印一次进度
                        if downloaded_size % (10 * 1024 * 1024) < 8192:
                            progress = (downloaded_size / total_size * 100) if total_size > 0 else 0
                            logger.info(f"下载进度: {progress:.1f}% ({downloaded_size / 1024 / 1024:.2f}MB / {total_size / 1024 / 1024:.2f}MB)")
            
            logger.info(f"✓ 视频下载成功")
            logger.info(f"保存位置: {os.path.abspath(output_path)}")
            
            self.final_output_path = os.path.abspath(output_path)
            return True, self.final_output_path
            
        except Exception as e:
            logger.error(f"✗ 下载视频失败: {e}")
            return False, None
    
    def get_output_path(self) -> Optional[str]:
        """获取最终输出文件路径"""
        return self.final_output_path
    
    def run(self):
        """运行完整的开拍流程测试"""
        try:
            logger.info("╔" + "═" * 58 + "╗")
            logger.info("║" + " " * 15 + "开拍流程测试开始" + " " * 15 + "║")
            logger.info("╚" + "═" * 58 + "╝")
            
            logger.info(f"测试视频: {self.video_path}")
            logger.info(f"开拍模板ID: {self.recipe_id}")
            
            # 步骤1: 获取签名
            success, sign_data = self.step1_sign()
            if not success:
                return False
            
            # 步骤2: 获取上传策略
            success, policy_data = self.step2_policy(sign_data)
            if not success:
                return False
            
            # 步骤3: 上传视频
            success, video_data = self.step3_upload(policy_data)
            if not success:
                return False
            
            # 步骤4: 提交视频
            success, record_id = self.step4_submit(video_data)
            if not success:
                return False
            
            # 步骤4.5: 获取视频处理数据（音频识别数据和视频信息）
            success, processed_video_data = self.step4_5_get_video_data(record_id)
            if not success:
                return False
            
            # 存储视频数据供后续步骤使用
            self.video_data = processed_video_data
            
            # 步骤5: 应用配方
            success, task_id = self.step5_formula(processed_video_data)
            if not success:
                return False
            
            # 步骤5.5: 查询配方处理结果
            success, formula_data = self.step5_5_get_formula_result(task_id)
            if not success:
                return False
            
            # 步骤6: 导出视频
            success, outside_task_id = self.step6_export(record_id, formula_data, processed_video_data.get('video_duration', 0))
            if not success:
                return False
            
            # 步骤7: 查询导出结果
            success, video_url = self.step7_query_export(record_id)
            if not success:
                return False
            
            # 步骤8: 下载视频到本地
            success, local_path = self.step8_download(video_url)
            if not success:
                return False
            
            logger.info("╔" + "═" * 58 + "╗")
            logger.info("║" + " " * 12 + "开拍流程全部完成！" + " " * 14 + "║")
            logger.info("╚" + "═" * 58 + "╝")
            logger.info("✓ 视频已成功生成并下载到本地")
            logger.info(f"✓ 本地文件路径: {local_path}")
            
            return True
            
        except Exception as e:
            logger.error(f"测试失败: {e}")
            import traceback
            traceback.print_exc()
            return False


def main():
    """主函数"""
    # 检查测试文件是否存在
    if not os.path.exists(TEST_VIDEO_PATH):
        logger.error(f"测试视频文件不存在: {TEST_VIDEO_PATH}")
        return
    
    # 创建测试实例并运行
    test = KaipaiWorkflowTest(TEST_VIDEO_PATH, KAIPAI_RECIPE_ID)
    success = test.run()
    
    if success:
        logger.info("=" * 60)
        logger.info("测试成功！开拍流程验证通过！")
        logger.info("=" * 60)
    else:
        logger.error("=" * 60)
        logger.error("测试失败！请检查错误信息")
        logger.error("=" * 60)


if __name__ == "__main__":
    main()

