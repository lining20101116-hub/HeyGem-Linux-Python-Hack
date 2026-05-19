"""
寮€鎷嶅伐浣滄祦澶勭悊鍣?
澶勭悊浠庝笂浼犲埌瀵煎嚭鐨勫畬鏁存祦绋?
"""
import os
import time
import json
import requests
from typing import Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from database import (
    get_active_kaipai_config,
    get_grouped_mix_kaipai_task,
    update_grouped_mix_kaipai_task,
    update_grouped_mix_video_status
)

# 瀵煎叆寮€鎷岮PI妯″潡
from kaipai.sign_api import get_sign
from kaipai.policy_api import make_meitu_request
from kaipai.upload_api import upload_file, upload_file_with_oss
from kaipai.submit_api import query_editor_status
from kaipai.formula_api import send_meitu_request as send_formula_request
from kaipai.export_api import export_video
from kaipai.export_result_api import query_export_result

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger


def _extract_upload_policy(result_item: Dict) -> Dict:
    """Support both the older mtyun payload and the newer oss payload."""
    if not isinstance(result_item, dict):
        return {}
    return result_item.get('oss') or result_item.get('mtyun') or {}
def _adjust_subtitle_center_y(value: Any) -> float:
    """Move Kaipai subtitle bubbles slightly downward for a more natural layout."""
    try:
        center_y = float(value)
    except (TypeError, ValueError):
        center_y = 0.75

    if center_y < 0.72:
        center_y += 0.12
    elif center_y < 0.78:
        center_y += 0.08

    center_y = max(0.72, min(center_y, 0.88))
    return round(center_y, 6)


class KaipaiWorkflowProcessor:
    """Workflow processor for Kaipai rendering."""

    def __init__(self, db: Session, grouped_mix_uuid: str):
        self.db = db
        self.grouped_mix_uuid = grouped_mix_uuid
        self.config = None
        self.kaipai_task = None

    def _load_config(self) -> bool:
        """Load the active Kaipai configuration."""
        self.config = get_active_kaipai_config(self.db)
        if not self.config:
            logger.error('No active Kaipai config found')
            return False
        return True

    def _load_task(self) -> bool:
        """Load the grouped-mix Kaipai task."""
        self.kaipai_task = get_grouped_mix_kaipai_task(self.db, self.grouped_mix_uuid)
        if not self.kaipai_task:
            logger.error(f'Kaipai task not found: {self.grouped_mix_uuid}')
            return False
        return True

    def _update_task_status(self, status: str, **kwargs):
        """Update grouped-mix Kaipai task status."""
        update_data = {'status': status}
        update_data.update(kwargs)
        update_grouped_mix_kaipai_task(self.db, self.grouped_mix_uuid, **update_data)

    def _update_mix_status(self, status: str, **kwargs):
        """Update grouped-mix video status."""
        update_grouped_mix_video_status(self.db, self.grouped_mix_uuid, status, **kwargs)

    def step1_sign(self) -> Tuple[bool, Optional[Dict]]:
        """姝ラ1: 鑾峰彇涓婁紶绛惧悕"""
        try:
            logger.info(f"[{self.grouped_mix_uuid}] 姝ラ1: 鑾峰彇涓婁紶绛惧悕...")
            
            result = get_sign(self.config.access_token, self.config.mt_web_access_token)
            
            if not result or 'response' not in result:
                raise Exception("鑾峰彇绛惧悕澶辫触")
            
            response_data = result['response']
            params = response_data.get('params', {})
            
            logger.info(f"[{self.grouped_mix_uuid}] 绛惧悕鑾峰彇鎴愬姛")
            return True, params
            
        except Exception as e:
            logger.error(f"[{self.grouped_mix_uuid}] 鑾峰彇绛惧悕澶辫触: {e}")
            return False, None
    
    def step2_policy(self, sign_params: Dict) -> Tuple[bool, Optional[Dict]]:
        """姝ラ2: 鑾峰彇涓婁紶绛栫暐"""
        try:
            logger.info(f"[{self.grouped_mix_uuid}] 姝ラ2: 鑾峰彇涓婁紶绛栫暐...")
            
            # 浣跨敤绛惧悕鍙傛暟璇锋眰涓婁紶绛栫暐
            policy_params = {
                'sig': sign_params.get('sig'),
                'sigTime': sign_params.get('sigTime'),
                'count': '1',
                'suffix': 'mp4'
            }
            
            result = make_meitu_request(policy_params)
            
            if not result or not isinstance(result, list) or len(result) == 0:
                raise Exception("鑾峰彇涓婁紶绛栫暐澶辫触")
            
            policy_data = _extract_upload_policy(result[0])
            
            logger.info(f"[{self.grouped_mix_uuid}] 涓婁紶绛栫暐鑾峰彇鎴愬姛")
            return True, policy_data
            
        except Exception as e:
            logger.error(f"[{self.grouped_mix_uuid}] 鑾峰彇涓婁紶绛栫暐澶辫触: {e}")
            return False, None
    
    def step3_upload(self, video_path: str, policy_data: Dict) -> Tuple[bool, Optional[Dict]]:
        """??3: ??????"""
        try:
            logger.info(f"[{self.grouped_mix_uuid}] ??3: ??????...")
            self._update_task_status('uploading')

            key = policy_data.get('key')
            if not key:
                raise Exception("???????")

            if policy_data.get('credentials') and policy_data.get('bucket'):
                upload_result = upload_file_with_oss(policy_data, video_path)
                if not upload_result:
                    raise Exception("OSS????")
                if isinstance(upload_result, dict):
                    video_url = upload_result.get('url') or upload_result.get('data') or policy_data.get('data')
                    key = upload_result.get('key') or key
                else:
                    video_url = upload_result
                if not video_url:
                    raise Exception("OSS??????????")
                logger.info(f"[{self.grouped_mix_uuid}] ??????")
                logger.info(f"[{self.grouped_mix_uuid}]   key: {key}")
                logger.info(f"[{self.grouped_mix_uuid}]   url: {video_url}")
                return True, {"key": key, "url": video_url}

            token = policy_data.get('token')
            if not token:
                raise Exception("???????")

            import uuid
            fname = str(uuid.uuid4())
            response = upload_file(token, video_path, key, fname)
            if response.status_code != 200:
                raise Exception(f"????????: {response.status_code}")

            upload_result = response.json()
            video_url = upload_result.get('data') or upload_result.get('url')
            logger.info(f"[{self.grouped_mix_uuid}] ??????")
            logger.info(f"[{self.grouped_mix_uuid}]   key: {key}")
            logger.info(f"[{self.grouped_mix_uuid}]   url: {video_url}")
            return True, {"key": key, "url": video_url}

        except Exception as e:
            logger.error(f"[{self.grouped_mix_uuid}] ??????: {e}")
            self._update_task_status('failed', error_reason=f"????: {str(e)}")
            return False, None
    def step4_submit(self, video_data: Dict) -> Tuple[bool, Optional[Dict]]:
        """??4: ???????????"""
        try:
            logger.info(f"[{self.grouped_mix_uuid}] ??4: ????...")

            url = "https://webapi-action.meitu.com/vm/editor/submit.json"
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.config.access_token,
                'Content-Type': 'application/json',
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.config.mt_web_access_token
            }
            payload = {
                "url": video_data['url'],
                "file_name": "mixed_video",
                "from": "web_editor"
            }

            response = requests.post(url, headers=headers, cookies=cookies, json=payload)
            if response.status_code != 200:
                raise Exception(f"????????: {response.status_code}")

            result = response.json()
            if result.get('meta', {}).get('code') != 0:
                error_msg = result.get('meta', {}).get('error', '????')
                msg = result.get('meta', {}).get('msg', '')
                logger.error(f"[{self.grouped_mix_uuid}] ????????: {json.dumps(result, ensure_ascii=False)}")
                raise Exception(f"API????: {error_msg or msg}")

            record_id = result.get('response', {}).get('record_id')
            if not record_id:
                raise Exception("????record_id")

            logger.info(f"[{self.grouped_mix_uuid}] ????????, record_id: {record_id}")
            max_attempts = 60
            for attempt in range(max_attempts):
                time.sleep(5)
                status_response = query_editor_status(str(record_id), self.config.access_token, self.config.mt_web_access_token)
                if status_response.status_code == 200:
                    status_result = status_response.json()
                    response_data = status_result.get('response', {})
                    init_status = response_data.get('init_status', 0)
                    if init_status == 2:
                        logger.info(f"[{self.grouped_mix_uuid}] ??????")
                        audio_recognizer_data = response_data.get('audio_recognizer_data', {})
                        recognizer_result = audio_recognizer_data.get('recognizer_result', {}) or {}
                        media_info = response_data.get('media_info', {}) or {}
                        audio_url = audio_recognizer_data.get('audio_url', '')
                        editor_data = {
                            'record_id': str(record_id),
                            'audio_url': audio_url,
                            'text': recognizer_result.get('text', ''),
                            'word_list': recognizer_result.get('word_list', []) or [],
                            'video_duration': int(round(float(response_data.get('duration', 0) or 0) * 1000)),
                            'source_video_width': media_info.get('width') or 1080,
                            'source_video_height': media_info.get('height') or 1920,
                            'source': response_data.get('source', ''),
                        }
                        self._update_task_status('processing', upload_record_id=str(record_id), audio_url=audio_url)
                        return True, editor_data
                    if init_status == 3:
                        error_msg = response_data.get('err_msg', '????')
                        raise Exception(f"??????: {error_msg}")
                logger.info(f"[{self.grouped_mix_uuid}] ????... ({attempt + 1}/{max_attempts})")

            raise Exception("??????")

        except Exception as e:
            logger.error(f"[{self.grouped_mix_uuid}] ??????: {e}")
            self._update_task_status('failed', error_reason=f"????: {str(e)}")
            return False, None
    def step5_formula(self, editor_data: Dict, recipe_id: str) -> Tuple[bool, Optional[str]]:
        """??5: ??????"""
        try:
            logger.info(f"[{self.grouped_mix_uuid}] ??5: ??????...")

            text_value = editor_data.get('text', '')
            word_list = editor_data.get('word_list', []) or []
            text = []
            if word_list:
                for item in word_list:
                    text.append({
                        'start': item.get('start_time', 0),
                        'end': item.get('end_time', 0),
                        'text': item.get('word', ''),
                        'type': 0
                    })
            elif text_value:
                text.append({
                    'start': 0,
                    'end': editor_data.get('video_duration', 10000),
                    'text': text_value,
                    'type': 0
                })

            cookies_dict = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.config.mt_web_access_token
            }

            try:
                normalized_recipe_id = int(recipe_id)
            except (TypeError, ValueError):
                raise Exception(f"???????ID: {recipe_id}")

            response = send_formula_request(
                recipe_id=normalized_recipe_id,
                text=text,
                word_list=word_list,
                video_width=editor_data.get('source_video_width', 1080),
                video_height=editor_data.get('source_video_height', 1920),
                source_video_width=editor_data.get('source_video_width', 1080),
                source_video_height=editor_data.get('source_video_height', 1920),
                video_duration=editor_data.get('video_duration', 10000),
                switch_info={"title": 1, "music": 0, "sound": 1},
                access_token=self.config.access_token,
                cookies_dict=cookies_dict
            )

            if response.status_code != 200:
                raise Exception(f"??????????: {response.status_code}")

            result = response.json()
            if result.get('meta', {}).get('code') != 0:
                error_msg = result.get('meta', {}).get('error', '????')
                msg = result.get('meta', {}).get('msg', '')
                logger.error(f"[{self.grouped_mix_uuid}] ????????: {json.dumps(result, ensure_ascii=False)}")
                raise Exception(f"API????: {error_msg or msg}")

            task_id = result.get('response', {}).get('task_id')
            if not task_id:
                raise Exception('????task_id')

            logger.info(f"[{self.grouped_mix_uuid}] ??????, task_id: {task_id}")
            self._update_task_status('processing', formula_task_id=str(task_id))
            return True, str(task_id)

        except Exception as e:
            logger.error(f"[{self.grouped_mix_uuid}] ??????: {e}")
            self._update_task_status('failed', error_reason=f"??????: {str(e)}")
            return False, None

    def step5_5_get_formula_result(self, task_id: str) -> Tuple[bool, Optional[Dict]]:
        """??5.5: ????????"""
        try:
            logger.info(f"[{self.grouped_mix_uuid}] ??5.5: ????????...")
            url = f"https://webapi-action.meitu.com/vg/smart_edit_recipe/get_formula_result.json?task_id={task_id}"
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.config.access_token,
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.config.mt_web_access_token
            }

            max_attempts = 60
            for attempt in range(max_attempts):
                if attempt > 0:
                    time.sleep(5)
                response = requests.get(url, headers=headers, cookies=cookies)
                if response.status_code != 200:
                    if attempt < max_attempts - 1:
                        continue
                    raise Exception(f"????????: {response.status_code}")

                result = response.json()
                if result.get('meta', {}).get('code') != 0:
                    error_msg = result.get('meta', {}).get('error', '????')
                    msg = result.get('meta', {}).get('msg', '')
                    if attempt < max_attempts - 1:
                        logger.info(f"[{self.grouped_mix_uuid}] ??????... ({attempt + 1}/{max_attempts})")
                        continue
                    logger.error(f"[{self.grouped_mix_uuid}] ??????????: {json.dumps(result, ensure_ascii=False)}")
                    raise Exception(f"API????: {error_msg or msg}")

                response_data = result.get('response', {})
                status = response_data.get('status', 0)
                if status == 1:
                    formula_data = response_data.get('formula', {})
                    logger.info(f"[{self.grouped_mix_uuid}] ??????")
                    return True, formula_data

                logger.info(f"[{self.grouped_mix_uuid}] ??????... ({attempt + 1}/{max_attempts})")

            raise Exception("??????")

        except Exception as e:
            logger.error(f"[{self.grouped_mix_uuid}] ????????: {e}")
            self._update_task_status('failed', error_reason=f"????????: {str(e)}")
            return False, None
    def step6_export(self, record_id: str, formula_data: Dict, video_duration: int, audio_url: str = None) -> Tuple[bool, Optional[str]]:
        """??6: ????"""
        try:
            logger.info(f"[{self.grouped_mix_uuid}] ??6: ????...")
            self._update_task_status('exporting')

            url = "https://webapi-action.meitu.com/vm/editor/export.json"
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.config.access_token,
                'Content-Type': 'application/json',
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.config.mt_web_access_token,
            }

            source_video_url = getattr(self, 'video_data', {}).get('source', '') if hasattr(self, 'video_data') else ''
            canvas_width = formula_data.get('canvas_size_width', 1080)
            canvas_height = formula_data.get('canvas_size_height', 1920)

            material_list = formula_data.get('material_list', {}) or {}
            subtitle_material_lists = []
            if 'subtitle' in formula_data:
                for subtitle in formula_data['subtitle'] or []:
                    if 'formula' in subtitle and 'material_list' in subtitle['formula']:
                        subtitle_material_lists.append(subtitle['formula']['material_list'])

            resources_data = {"fonts": [], "medias": [], "materials": [], "customs": []}
            added_font_ids = set()
            added_material_ids = set()
            added_custom_ids = set()
            added_media_ids = set()

            def add_font(font_id, url_value, name_value=''):
                font_id = str(font_id or '')
                if font_id and font_id not in added_font_ids and url_value:
                    resources_data['fonts'].append({"id": font_id, "url": url_value, "name": name_value})
                    added_font_ids.add(font_id)

            def add_material(material_id, url_value):
                material_id = str(material_id or '')
                if material_id and material_id not in added_material_ids and url_value:
                    resources_data['materials'].append({"id": material_id, "url": url_value})
                    added_material_ids.add(material_id)

            def add_custom(custom_id, url_value):
                custom_id = str(custom_id or '')
                if custom_id and custom_id not in added_custom_ids and url_value:
                    resources_data['customs'].append({"id": custom_id, "url": url_value})
                    added_custom_ids.add(custom_id)

            def add_media(media_id, url_value):
                media_id = str(media_id or '')
                if media_id and media_id not in added_media_ids and url_value:
                    resources_data['medias'].append({"id": media_id, "url": url_value})
                    added_media_ids.add(media_id)

            def extract_from_material_list(mlist):
                if not isinstance(mlist, dict):
                    return
                for font in mlist.get('font_list', []) or []:
                    add_font(font.get('id') or font.get('id_str'), font.get('zip_url', ''), font.get('postscript_name', '') or font.get('name', ''))
                for material in mlist.get('art_font_list', []) or []:
                    add_material(material.get('id') or material.get('id_str'), material.get('zip_url', ''))
                for anim in mlist.get('text_animation_list', []) or []:
                    add_material(anim.get('id') or anim.get('id_str'), anim.get('zip_url', ''))
                for bubble in mlist.get('text_additional_bubble_list', []) or []:
                    add_material(bubble.get('id') or bubble.get('id_str'), bubble.get('zip_url', ''))
                for effect in mlist.get('video_effect_list', []) or []:
                    add_material(effect.get('id') or effect.get('id_str'), effect.get('zip_url', ''))
                for sound in mlist.get('sound_effect_list', []) or []:
                    add_custom(sound.get('id') or sound.get('id_str'), sound.get('url', ''))
                for music in mlist.get('background_music_list', []) or []:
                    add_custom(music.get('id') or music.get('id_str'), music.get('url', ''))

            for sub_mlist in subtitle_material_lists:
                extract_from_material_list(sub_mlist)
            extract_from_material_list(material_list)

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

            if source_video_url:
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

            if 'subtitle' in formula_data and formula_data['subtitle']:
                track_id_counter = -1078638536
                formula_zorder_counter = -1
                text_data = getattr(self, 'video_data', {}).get('text_list', []) if hasattr(self, 'video_data') else []
                for subtitle in formula_data['subtitle']:
                    subtitle_formula = subtitle.get('formula', {}) if isinstance(subtitle, dict) else {}
                    if 'bubbles' in subtitle_formula:
                        for bubble in subtitle_formula.get('bubbles', []) or []:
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
                                    "center_y": _adjust_subtitle_center_y(bubble.get('view_info', {}).get('center_y', 0.75)),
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
                    elif 'keyword_list' in subtitle_formula:
                        keyword_list = subtitle_formula.get('keyword_list', []) or []
                        for j, keyword in enumerate(keyword_list):
                            text_value = keyword.get('text', '')
                            index = keyword.get('index', j)
                            start_time = 0
                            end_time = 0
                            if index < len(text_data):
                                start_time = text_data[index].get('start', 0)
                                end_time = text_data[index].get('end', 0)
                            if start_time < end_time and text_value:
                                export_formula['bubbles'].append({
                                    "start_time": start_time,
                                    "end_time": end_time,
                                    "classify_id": 0,
                                    "category_id": 0,
                                    "type": 1,
                                    "material_id": 605128500,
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
                                        "center_y": _adjust_subtitle_center_y(0.75),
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
                                        "text_pieces": [{
                                            "text": text_value,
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
                                        }]
                                    },
                                    "animations": []
                                })
                                track_id_counter += 1
                                formula_zorder_counter += 1

            if audio_url:
                audio_id = f"{record_id}_audio"
                export_formula['musics'].insert(0, {
                    "start_time": 0,
                    "end_time": video_duration,
                    "music_volume": 1,
                    "music_start_time": 0,
                    "music_name": "",
                    "music_type": 0,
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
                })
                add_custom(audio_id, audio_url)

            for music in formula_data.get('musics', []) or []:
                export_formula['musics'].append(music)

            if export_formula['medias']:
                for media in export_formula['medias']:
                    add_media(media.get('material_library_id', ''), media.get('resource_url', ''))

            payload = {
                "record_id": int(record_id),
                "formula": json.dumps(export_formula, separators=(',', ':')),
                "export_ratio_type": 2,
                "canvas_size_height": canvas_height,
                "canvas_size_width": canvas_width,
                "resources": resources_data,
                "duration": video_duration
            }

            response = requests.post(url, headers=headers, cookies=cookies, json=payload, timeout=60)
            if response.status_code != 200:
                raise Exception(f"??????????: {response.status_code}")

            result = response.json()
            if result.get('meta', {}).get('code') != 0:
                error_msg = result.get('meta', {}).get('error', '????')
                msg = result.get('meta', {}).get('msg', '')
                logger.error(f"[{self.grouped_mix_uuid}] ????????: {json.dumps(result, ensure_ascii=False)}")
                raise Exception(f"??????: {error_msg or msg}")

            export_task_id = result.get('response', {}).get('outside_task_id') or result.get('response', {}).get('task_id')
            if not export_task_id:
                raise Exception("????export_task_id")

            logger.info(f"[{self.grouped_mix_uuid}] ???????, task_id: {export_task_id}")
            self._update_task_status('exporting', export_task_id=str(export_task_id))
            return True, str(export_task_id)

        except Exception as e:
            logger.error(f"[{self.grouped_mix_uuid}] ??????: {e}")
            self._update_task_status('failed', error_reason=f"????: {str(e)}")
            return False, None
    def step7_download(self, record_id: str, output_path: str) -> Tuple[bool, Optional[str]]:
        """??7: ?????????"""
        try:
            logger.info(f"[{self.grouped_mix_uuid}] ??7: ??????...")
            url = "https://webapi-action.meitu.com/vm/editor/record_list.json"
            headers = {
                'Accept': 'application/json, text/plain, */*',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Access-Token': self.config.access_token,
                'Content-Type': 'application/json',
                'Origin': 'https://www.kaipai.com',
                'Referer': 'https://www.kaipai.com/',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
            cookies = {
                '__mt_web_client_id__': '1189857564',
                '__mt_uid__': '1649919611',
                '__mt_web_access_token__': self.config.mt_web_access_token
            }
            payload = {
                "record_ids": [int(record_id)],
                "page_size": 99
            }

            max_attempts = 120
            for attempt in range(max_attempts):
                if attempt > 0:
                    time.sleep(5)
                response = requests.post(url, headers=headers, cookies=cookies, json=payload, timeout=30)
                if response.status_code != 200:
                    if attempt % 10 == 0:
                        logger.info(f"[{self.grouped_mix_uuid}] ????... ({attempt + 1}/{max_attempts})")
                    continue

                result = response.json()
                if result.get('meta', {}).get('code') != 0:
                    if attempt == max_attempts - 1:
                        logger.error(f"[{self.grouped_mix_uuid}] ??????????: {json.dumps(result, ensure_ascii=False)}")
                    if attempt % 10 == 0:
                        logger.info(f"[{self.grouped_mix_uuid}] ????... ({attempt + 1}/{max_attempts})")
                    continue

                record_list = result.get('response', {}).get('list', []) or []
                if not record_list:
                    if attempt % 10 == 0:
                        logger.info(f"[{self.grouped_mix_uuid}] ????... ({attempt + 1}/{max_attempts})")
                    continue

                record = record_list[0]
                export_status = record.get('export_status', 0)
                if export_status == 2:
                    result_url = record.get('download_url') or record.get('result')
                    if not result_url:
                        raise Exception("????????URL")
                    download_response = requests.get(result_url, stream=True, timeout=300)
                    if download_response.status_code != 200:
                        raise Exception(f"????????: {download_response.status_code}")
                    os.makedirs(os.path.dirname(output_path), exist_ok=True)
                    with open(output_path, 'wb') as f:
                        for chunk in download_response.iter_content(chunk_size=8192):
                            f.write(chunk)
                    logger.info(f"[{self.grouped_mix_uuid}] ????: {output_path}")
                    self._update_task_status('completed', kaipai_result_url=result_url)
                    self._update_mix_status('completed', output_file_path=output_path)
                    return True, output_path
                if export_status == 3:
                    error_msg = record.get('err_msg', '????')
                    raise Exception(f"????: {error_msg}")

                if attempt % 10 == 0:
                    logger.info(f"[{self.grouped_mix_uuid}] ????... ({attempt + 1}/{max_attempts})")

            raise Exception("????")

        except Exception as e:
            logger.error(f"[{self.grouped_mix_uuid}] ????: {e}")
            self._update_task_status('failed', error_reason=f"????: {str(e)}")
            self._update_mix_status('failed', error_reason=f"??????: {str(e)}")
            return False, None


    def execute(self, video_path: str, recipe_id: str, output_path: str) -> bool:
        """Run the full Kaipai workflow for a grouped-mix task."""
        try:
            if not self._load_config():
                return False

            if not self._load_task():
                return False

            success, sign_params = self.step1_sign()
            if not success:
                self._update_task_status('failed', error_reason='step1_sign_failed')
                self._update_mix_status('failed', error_reason='kaipai step1_sign_failed')
                return False

            success, policy_data = self.step2_policy(sign_params)
            if not success:
                self._update_task_status('failed', error_reason='step2_policy_failed')
                self._update_mix_status('failed', error_reason='kaipai step2_policy_failed')
                return False

            success, video_data = self.step3_upload(video_path, policy_data)
            if not success or not video_data:
                return False

            success, editor_data = self.step4_submit(video_data)
            if not success or not editor_data:
                return False

            self.video_data = dict(editor_data)
            self.video_data['text_list'] = [
                {
                    'start': item.get('start_time', 0),
                    'end': item.get('end_time', 0),
                    'text': item.get('word', '')
                }
                for item in (editor_data.get('word_list', []) or [])
            ]

            record_id = str(editor_data.get('record_id', ''))
            if not record_id:
                raise Exception('missing_record_id')

            audio_url = editor_data.get('audio_url')
            video_duration = int(editor_data.get('video_duration') or 10000)

            success, formula_task_id = self.step5_formula(editor_data, recipe_id)
            if not success or not formula_task_id:
                return False

            success, formula_data = self.step5_5_get_formula_result(formula_task_id)
            if not success or not formula_data:
                return False

            success, export_task_id = self.step6_export(record_id, formula_data, video_duration, audio_url)
            if not success or not export_task_id:
                return False

            success, final_path = self.step7_download(record_id, output_path)
            if not success or not final_path:
                return False

            logger.info(f'[{self.grouped_mix_uuid}] kaipai workflow completed: {final_path}')
            return True

        except Exception as e:
            logger.error(f'[{self.grouped_mix_uuid}] kaipai workflow execute error: {e}')
            self._update_task_status('failed', error_reason=str(e))
            self._update_mix_status('failed', error_reason=f'kaipai failed: {str(e)}')
            return False
def process_kaipai_workflow(db: Session, grouped_mix_uuid: str, video_path: str, recipe_id: str, output_path: str) -> bool:
    """
    澶勭悊寮€鎷嶅伐浣滄祦锛堝閮ㄨ皟鐢ㄦ帴鍙ｏ級
    
    Args:
        db: 鏁版嵁搴撲細璇?
        grouped_mix_uuid: 鍒嗙粍娣峰壀UUID
        video_path: 杈撳叆瑙嗛璺緞
        recipe_id: 寮€鎷嶉厤鏂笽D
        output_path: 杈撳嚭鏂囦欢璺緞
        
    Returns:
        鏄惁鎴愬姛
    """
    processor = KaipaiWorkflowProcessor(db, grouped_mix_uuid)
    return processor.execute(video_path, recipe_id, output_path)







