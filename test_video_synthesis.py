#!/usr/bin/env python3
"""
视频合成功能测试脚本
测试新的 video_generate 方法
"""

import requests
import os
import time

def test_video_synthesis():
    """测试视频合成功能"""
    base_url = "http://localhost:8880"
    
    # 首先登录获取token
    login_data = {
        "username": "admin",
        "password": "admin123"
    }
    
    session = requests.Session()
    
    try:
        # 登录
        print("🔐 正在登录...")
        login_response = session.post(f"{base_url}/api/login", json=login_data)
        if login_response.status_code != 200:
            print(f"❌ 登录失败: {login_response.status_code}")
            return
        
        print("✅ 登录成功")
        
        # 创建一个测试模型
        print("\n📝 创建测试模型...")
        model_data = {
            "model_name": "测试模型_视频合成"
        }
        
        model_response = session.post(f"{base_url}/api/models", json=model_data)
        if model_response.status_code != 200:
            print(f"❌ 模型创建失败: {model_response.status_code}")
            return
        
        model_uuid = model_response.json()["data"]["model_uuid"]
        print(f"✅ 模型创建成功，UUID: {model_uuid}")

        # 手动将模型状态设置为completed（用于测试）
        print("\n🔧 设置模型状态为已完成...")
        update_model_status(session, base_url, model_uuid)

        # 创建一个测试任务
        print("\n📝 创建测试任务...")
        task_data = {
            "task_name": "测试任务_视频合成",
            "content": "这是一个测试文案，用于视频合成功能测试。",
            "model_uuid": model_uuid
        }
        
        task_response = session.post(f"{base_url}/api/tasks", json=task_data)
        if task_response.status_code != 200:
            print(f"❌ 任务创建失败: {task_response.status_code}")
            return
        
        task_uuid = task_response.json()["data"]["task_uuid"]
        print(f"✅ 任务创建成功，UUID: {task_uuid}")
        
        # 创建一个简单的测试视频文件
        print("\n🎬 创建测试视频文件...")
        test_video_path = create_test_video()
        if not test_video_path:
            print("❌ 测试视频创建失败")
            return
        
        print(f"✅ 测试视频创建成功: {test_video_path}")
        
        # 测试视频合成
        print("\n🚀 开始测试视频合成...")
        
        with open(test_video_path, 'rb') as video_file:
            files = {
                'video_file': ('test_video.mp4', video_file, 'video/mp4')
            }
            data = {
                'model_uuid': model_uuid,
                'task_uuid': task_uuid,
                'content': task_data["content"]
            }
            
            synthesis_response = session.post(
                f"{base_url}/video_gene", 
                files=files, 
                data=data
            )
        
        if synthesis_response.status_code == 200:
            result = synthesis_response.json()
            print(f"✅ 视频合成请求成功提交")
            print(f"   响应代码: {result.get('code')}")
            print(f"   消息: {result.get('msg')}")
            print(f"   任务ID: {result.get('task_id')}")
            
            # 检查任务状态
            print("\n🔍 检查任务状态...")
            check_task_status(session, base_url, task_uuid)
            
        else:
            print(f"❌ 视频合成失败: {synthesis_response.status_code}")
            print(f"   错误信息: {synthesis_response.text}")
        
        # 清理测试文件
        cleanup_test_files(test_video_path)
        
    except Exception as e:
        print(f"❌ 测试过程中发生错误: {str(e)}")

def create_test_video():
    """创建一个简单的测试视频"""
    try:
        import subprocess
        
        test_video_path = "test_video.mp4"
        
        # 使用ffmpeg创建一个简单的测试视频（3秒，640x480，蓝色背景）
        command = f'ffmpeg -f lavfi -i "color=blue:size=640x480:duration=3:rate=25" -c:v libx264 -pix_fmt yuv420p "{test_video_path}" -y'
        
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        
        if result.returncode == 0 and os.path.exists(test_video_path):
            return test_video_path
        else:
            print(f"FFmpeg错误: {result.stderr}")
            return None
            
    except Exception as e:
        print(f"创建测试视频时发生错误: {str(e)}")
        return None

def check_task_status(session, base_url, task_uuid):
    """检查任务状态"""
    max_checks = 10
    check_interval = 2
    
    for i in range(max_checks):
        try:
            response = session.get(f"{base_url}/api/tasks")
            if response.status_code == 200:
                tasks = response.json()["data"]
                task = next((t for t in tasks if t["task_uuid"] == task_uuid), None)
                
                if task:
                    status = task["task_status"]
                    print(f"   检查 {i+1}/{max_checks}: 任务状态 = {status}")
                    
                    if status == "completed":
                        print("🎉 任务完成！")
                        if task.get("download_url"):
                            print(f"   下载链接: {base_url}{task['download_url']}")
                        break
                    elif status == "failed":
                        print("❌ 任务失败")
                        if task.get("error_reason"):
                            print(f"   失败原因: {task['error_reason']}")
                        break
                    elif status == "processing":
                        print("   任务正在处理中...")
                else:
                    print("   找不到任务")
                    break
            
            if i < max_checks - 1:
                time.sleep(check_interval)
                
        except Exception as e:
            print(f"   检查状态时发生错误: {str(e)}")
            break
    
    print("状态检查完成")

def update_model_status(session, base_url, model_uuid):
    """手动更新模型状态为completed（用于测试）"""
    try:
        # 直接通过数据库更新模型状态
        import pymysql
        import configparser

        # 读取数据库配置
        config = configparser.ConfigParser()
        config.read('config/config.ini')

        connection = pymysql.connect(
            host=config.get('DATABASE', 'host'),
            port=config.getint('DATABASE', 'port'),
            user=config.get('DATABASE', 'user'),
            password=config.get('DATABASE', 'password'),
            database=config.get('DATABASE', 'name'),
            charset='utf8mb4'
        )

        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE models SET train_status = 'completed' WHERE model_uuid = %s",
                    (model_uuid,)
                )
                connection.commit()
                print("✅ 模型状态已更新为completed")
        finally:
            connection.close()

    except Exception as e:
        print(f"⚠️  更新模型状态失败: {str(e)}")
        print("   继续测试...")

def cleanup_test_files(test_video_path):
    """清理测试文件"""
    try:
        if test_video_path and os.path.exists(test_video_path):
            os.remove(test_video_path)
            print(f"🧹 清理测试文件: {test_video_path}")
    except Exception as e:
        print(f"清理文件时发生错误: {str(e)}")

def main():
    """主函数"""
    print("🚀 HeyGem 视频合成功能测试")
    print("=" * 50)
    
    test_video_synthesis()
    
    print("\n✅ 测试完成!")

if __name__ == "__main__":
    main()
