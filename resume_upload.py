#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import concurrent.futures
from obs import ObsClient, PutObjectHeader, CompleteMultipartUploadRequest, CompletePart

# 华为云 OBS 配置
AK = '1G8VZ0QBBIEUUFFEBGGJ'
SK = 'j8H3PkVQXAOOyyDy3bGDsSTD2cVBaCkNdIAvD7O5'
SERVER = 'https://obs.cn-east-3.myhuaweicloud.com'
BUCKET_NAME = 'zkt-pro-bucket'

# 初始化 OBS 客户端
obs_client = ObsClient(
    access_key_id=AK,
    secret_access_key=SK,
    server=SERVER
)

def upload_part(args):
    """上传单个分片"""
    bucket_name, object_key, upload_id, part_number, part_data, part_size = args
    try:
        # 上传分片
        resp = obs_client.uploadPart(
            bucketName=bucket_name,
            objectKey=object_key,
            partNumber=part_number,
            uploadId=upload_id,
            content=part_data
        )
        if resp.status < 300:
            etag = resp.body.etag
            print(f"✅ Part {part_number} uploaded successfully. ETag: {etag}")
            return part_number, etag
        else:
            print(f"❌ Part {part_number} upload failed: {resp.errorMessage}")
            return part_number, None
    except Exception as e:
        print(f"❌ Exception in part {part_number}: {e}")
        return part_number, None

def resume_upload():
    """重新开始完整的上传"""
    
    local_file = "/mnt/public/HeyGem-Linux-Python-Hack.tar.gz"
    object_key = "HeyGem-Linux-Python-Hack.tar.gz"
    part_size = 10 * 1024 * 1024  # 10MB
    max_workers = 5  # 减少并发数以提高稳定性
    
    file_size = os.path.getsize(local_file)
    part_count = (file_size + part_size - 1) // part_size
    
    print(f"📁 文件: {local_file}")
    print(f"📊 文件大小: {file_size / (1024**3):.2f} GB")
    print(f"🧩 总分片数: {part_count}")
    
    # 重新初始化分段上传
    print("🚀 重新初始化分段上传...")
    init_resp = obs_client.initiateMultipartUpload(BUCKET_NAME, object_key)
    if init_resp.status >= 300:
        print(f"❌ 初始化失败: {init_resp.errorMessage}")
        return False
    
    upload_id = init_resp.body.uploadId
    print(f"📤 新的 Upload ID: {upload_id}")
    
    # 准备所有上传任务
    print("📝 准备上传任务...")
    tasks = []
    with open(local_file, 'rb') as f:
        for i in range(part_count):
            part_data = f.read(part_size)
            if len(part_data) == 0:
                break
            tasks.append((
                BUCKET_NAME,
                object_key,
                upload_id,
                i + 1,  # partNumber 从 1 开始
                part_data,
                part_size
            ))
    
    print(f"🧵 开始并发上传（线程数: {max_workers}）...")
    part_etags = {}
    
    # 分批上传，避免内存压力
    batch_size = 50
    for batch_start in range(0, len(tasks), batch_size):
        batch_end = min(batch_start + batch_size, len(tasks))
        batch_tasks = tasks[batch_start:batch_end]
        
        print(f"📦 上传批次: {batch_start+1}-{batch_end} / {len(tasks)}")
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_part = {executor.submit(upload_part, task): task[3] for task in batch_tasks}
            for future in concurrent.futures.as_completed(future_to_part):
                try:
                    part_number, etag = future.result()
                    if etag:
                        part_etags[part_number] = etag
                    else:
                        print(f"❌ 分片 {part_number} 上传失败")
                except Exception as e:
                    print(f"❌ 处理分片结果时出错: {e}")
    
    # 检查是否所有分片都上传成功
    if len(part_etags) != part_count:
        print(f"❌ 上传不完整: {len(part_etags)}/{part_count}")
        print("🗑️ 取消上传...")
        obs_client.abortMultipartUpload(BUCKET_NAME, object_key, upload_id)
        return False
    
    # 完成分片上传（合并）
    print("✅ 所有分片上传完成，开始合并...")
    
    # 创建分片列表
    parts = []
    for i in range(1, part_count + 1):
        part = CompletePart()
        part.partNum = i
        part.etag = part_etags[i]
        parts.append(part)
    
    # 创建完成多部分上传请求对象
    complete_request = CompleteMultipartUploadRequest()
    complete_request.parts = parts
    
    try:
        complete_resp = obs_client.completeMultipartUpload(
            bucketName=BUCKET_NAME,
            objectKey=object_key,
            uploadId=upload_id,
            completeMultipartUploadRequest=complete_request
        )
        
        if complete_resp.status < 300:
            print("🎉 文件上传成功！")
            print(f"📂 对象路径: {object_key}")
            print(f"🔗 访问地址: {SERVER}/{BUCKET_NAME}/{object_key}")
            return True
        else:
            print(f"❌ 合并失败: {complete_resp.errorMessage}")
            return False
            
    except Exception as e:
        print(f"❌ 合并异常: {e}")
        return False

if __name__ == '__main__':
    print("🚀 开始重新上传文件...")
    success = resume_upload()
    
    if success:
        print("✅ 上传完成！")
    else:
        print("❌ 上传失败！")
