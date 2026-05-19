import requests
import json

def export_video(access_token, mt_token, record_id, formula_data, resources_data, duration, original_audio_url=None, original_audio_id=None):
    """
    Sends a request to the Meitu API to export a video.

    Args:
        access_token (str): The Access-Token for the request header.
        mt_token (str): The __mt_web_access_token__ for the request cookie.
        record_id (int): The ID of the record to export.
        formula_data (dict): A dictionary representing the 'formula' JSON object.
        resources_data (dict): A dictionary representing the 'resources' JSON object.
        duration (int): The total duration of the video.
        original_audio_url (str, optional): URL of the original video audio.
        original_audio_id (str, optional): ID of the original video audio.
    
    Returns:
        dict: The JSON response from the server, or None if an error occurs.
    """
    api_url = 'https://webapi-action.meitu.com/vm/editor/export.json'

    # --- 1. Construct Headers ---
    # These are taken directly from your cURL command.
    headers = {
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Access-Token': access_token,
        'Cache-Control': 'no-cache',
        'Connection': 'keep-alive',
        'Content-Type': 'application/json',
        'Origin': 'https://www.kaipai.com',
        'Pragma': 'no-cache',
        'Referer': 'https://www.kaipai.com/',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'cross-site',
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
    }

    # --- 2. Construct Cookies ---
    # The 'mttoken' corresponds to '__mt_web_access_token__'.
    # Other cookies are included as they were in the cURL command.
    cookies = {
        '__mt_web_client_id__': '1189857564',
        '__mt_uid__': '1649919611',
        '__mt_web_access_token__': mt_token,
    }

    # --- 3. Construct Payload ---
    # The 'formula' dictionary is converted into a compact JSON string.
    
    # Ensure original video audio is included in musics array
    if original_audio_url and original_audio_id:
        # Add original video audio to musics array if not already present
        if "musics" not in formula_data:
            formula_data["musics"] = []
        
        # Check if original audio is already in musics array
        original_audio_exists = any(
            music.get("music_type") == 0 and music.get("material_id") == original_audio_id
            for music in formula_data.get("musics", [])
        )
        
        if not original_audio_exists:
            # Add original video audio to musics array
            original_audio_music = {
                "start_time": 0,
                "end_time": duration,
                "music_volume": 1,
                "music_start_time": 0,
                "music_name": "",
                "music_type": 0,  # 0 = original video audio
                "resource_url": original_audio_url,
                "material_id": original_audio_id,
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
            formula_data["musics"].insert(0, original_audio_music)  # Insert at beginning
    
    payload = {
        "record_id": record_id,
        "formula": json.dumps(formula_data, separators=(',', ':')),
        "export_ratio_type": 2,
        "canvas_size_height": 2334,
        "canvas_size_width": 1080,
        "resources": resources_data,
        "duration": duration
    }

    # --- 4. Make the POST Request ---
    try:
        response = requests.post(api_url, headers=headers, cookies=cookies, json=payload, timeout=30)
        
        # Raise an exception for bad status codes (4xx or 5xx)
        response.raise_for_status()
        
        print("✅ Request successful!")
        return response.json()
    
    except requests.exceptions.RequestException as e:
        print(f"❌ An error occurred: {e}")
        return None

# --- Main execution block for the example call ---
if __name__ == "__main__":
    
    # ===============================================================
    # ===== ⬇️ 1. REPLACE THESE VALUES WITH YOUR ACTUAL DATA ⬇️ =====
    # ===============================================================
    
    # Your specific Access-Token
    my_access_token = '_v2NjI1N2M2N2IjMTc2NDIyNTIzOSMxMDQ4NjI3MyMyMyMyM2I3YjkzNDdjNTQ5YjRiOGFiOWViNTgwMDY1ZTcwMWVjI0hVQVdFSV9DTE9VRCNCSl9IVyM2OGIxNDlkNw=='
    
    # Your specific __mt_web_access_token__
    my_mt_token = 'S-9uT7Ph6J4GV_vygvJZuMF0oYtiGDUounozV6JzuRgwx9yekE3sra3v0F0U3B_iq-xgkiY1il9pvf4F7gFoT8kUoC9eOZsND1R8pDPoR7ZvAzM9ZLMcKOe9ZW14tdQxgXoAIiXM8h3JWzPQZda_TVHxZm8GemskM5uQGUJ7LScvx9sbvQp_Vs85xjEwP2P_R6WJ4QoWbFhTMecP9gP7GA%3D%3D'
    
    # The specific record ID for the video
    my_record_id = 1841778663631767

    # The specific duration
    my_duration = 103638

    # The 'formula' data as a Python dictionary. 
    # NOTE: In a real application, you would generate this dictionary dynamically.
    my_formula = {
        "version": 209,
        "minimum_supported_version": 0,
        "platform": "",
        "app_version": "",
        "canvas_ratio": 0,
        "canvas_size_width": 1080,
        "canvas_size_height": 2334,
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
        # ... (The rest of your very long 'formula' data would go here)
        # For brevity, I'm only including the 'medias' and 'musics' part as an example.
        "medias": [
            {
                "duration": 103638,
                "file_start_time": 0,
                "resource_type": 2,
                "origin_volume": 0,
                "locked": False,
                "resource_url": "/web_editor/68b16838116484770Y0hkD7JxD9607.mp4",
                "frame_rate": -1,
                "auto_fill": False,
                "material_library_id": 17564570301044,
                "alpha": 1,
                "edit": {"background_color": "#00000000", "background_blur": False, "center_x": 0.5, "center_y": 0.5, "fill_mode": 0, "width": 1080, "height": 2334, "rotate": 0, "scale_slider_value": 1, "deformation": True, "flip": 0, "visible": True},
                "speed": {"change_speed_mode": 1, "value": 1, "curve_speed_timings": [], "curve_speed_values": [], "voice_mode": 0}
            }
        ],
        "bubbles": [], # You would add all your 'bubbles' dictionaries here
        "musics": [
            {
                "start_time": 0, "end_time": 103638, "music_volume": 1, "music_start_time": 0, "music_name": "", "music_type": 0,
                "resource_url": "/web_editor/68b16840183018431IbSdwEHBf678.wav", "material_id": 17564570301055, "level": 0,
                "start_time_inset": -1, "music_url": "", "rhythm_switch": False, "rhythm_tab": 0, "modelFamily": "music", "modelType": 4,
                "fade_in_duration": -1, "fade_out_duration": -1, "music_operation_type": 0, "repeat": False,
                "speed": {"change_speed_mode": 1, "value": 1, "curve_speed_timings": [], "curve_speed_values": [], "voice_mode": 0}
            },
            # ... other music tracks
        ]
        # ... and so on for all other keys from your original 'formula' data.
    }

    # The 'resources' data as a Python dictionary.
    my_resources = {
        "fonts": [
            {"id": "100100188", "url": "https://action-material-center.meitudata.com/material/zip/607f963b0f9d93558.zip", "name": "SourceHanSerifCN-Heavy"},
            {"id": "100100193", "url": "https://action-material-center.meitudata.com/material/zip/RDqIJn6DkVm4lJZ.zip", "name": "AlibabaPuHuiTi-Regular"}
        ],
        "medias": [{"id": "17564570301044", "url": "https://action-web.meitudata.com/web_editor/68b16838116484770Y0hkD7JxD9607.mp4"}],
        "materials": [
            {"id": "605149480", "url": "https://action-material-center.meitudata.com/material/zip/678f3e54b92414394.zip"},
            # ... other materials
        ],
        "customs": [
            {"id": "17564570301055", "url": "https://action-web.meitudata.com/web_editor/68b16840183018431IbSdwEHBf678.wav"},
            # ... other customs
        ]
    }

    # ===============================================================
    # ===== ⬆️ 2. COMPLETE THE DICTIONARIES ABOVE         ⬆️ ========
    # ===============================================================

    # --- Call the function with your data ---
    result = export_video(
        access_token=my_access_token,
        mt_token=my_mt_token,
        record_id=my_record_id,
        formula_data=my_formula,
        resources_data=my_resources,
        duration=my_duration
    )
    
    # --- Print the result ---
    if result:
        print("\n📝 Server Response:")
        # Pretty-print the JSON response
        print(json.dumps(result, indent=2, ensure_ascii=False))