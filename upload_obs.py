import os
import hashlib
import concurrent.futures
from obs import ObsClient, PutObjectHeader, CompleteMultipartUploadRequest, CompletePart
# pip install esdk-obs-python
# 配置你的华为云 OBS 信息
AK = '1G8VZ0QBBIEUUFFEBGGJ'
SK = 'j8H3PkVQXAOOyyDy3bGDsSTD2cVBaCkNdIAvD7O5'
SERVER = 'https://obs.cn-east-3.myhuaweicloud.com'  # 根据区域修改
BUCKET_NAME = 'zkt-pro-bucket'

# 初始化 OBS 客户端
obs_client = ObsClient(
    access_key_id=AK,
    secret_access_key=SK,
    server=SERVER
)

def calculate_file_md5(file_path, part_size=5 * 1024 * 1024):
    """计算每个分片的 MD5，用于校验"""
    md5s = []
    with open(file_path, 'rb') as f:
        while True:
            data = f.read(part_size)
            if not data:
                break
            md5s.append(hashlib.md5(data).hexdigest())
    return md5s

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

def upload_large_file(file_path, object_key, part_size=5 * 1024 * 1024, max_workers=5):
    """
    并发分段上传大文件到华为云 OBS
    :param file_path: 本地文件路径
    :param object_key: OBS 中的对象键（文件名）
    :param part_size: 每个分片大小，默认 5MB（OBS 最小分片为 5MB）
    :param max_workers: 并发线程数
    """
    file_size = os.path.getsize(file_path)
    if file_size < part_size:
        # 小文件直接上传
        print("文件小于分片大小，直接上传...")
        with open(file_path, 'rb') as f:
            resp = obs_client.putContent(BUCKET_NAME, object_key, f)
            if resp.status < 300:
                print("✅ 文件上传成功")
            else:
                print(f"❌ 上传失败: {resp.errorMessage}")
        return

    # 初始化分段上传
    print("🚀 初始化分段上传...")
    init_resp = obs_client.initiateMultipartUpload(BUCKET_NAME, object_key)
    if init_resp.status >= 300:
        print(f"❌ 初始化失败: {init_resp.errorMessage}")
        return
    upload_id = init_resp.body.uploadId
    print(f"📤 Upload ID: {upload_id}")

    # 计算分片数量
    part_count = (file_size + part_size - 1) // part_size
    print(f"🧩 总共分片数: {part_count}")

    # 预计算每个分片的 MD5（可选，用于校验）
    part_md5s = calculate_file_md5(file_path, part_size)

    # 准备上传任务
    tasks = []
    with open(file_path, 'rb') as f:
        for i in range(part_count):
            part_data = f.read(part_size)
            tasks.append((
                BUCKET_NAME,
                object_key,
                upload_id,
                i + 1,  # partNumber 从 1 开始
                part_data,
                part_size
            ))

    # 并发上传分片
    print(f"🧵 开始并发上传（线程数: {max_workers}）...")
    part_etags = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_part = {executor.submit(upload_part, task): task[3] for task in tasks}
        for future in concurrent.futures.as_completed(future_to_part):
            part_number, etag = future.result()
            if etag:
                part_etags[part_number] = etag

    # 检查是否所有分片都上传成功
    if len(part_etags) != part_count:
        print("❌ 部分分片上传失败，取消上传...")
        obs_client.abortMultipartUpload(BUCKET_NAME, object_key, upload_id)
        return

    # 完成分片上传（合并）
    print("✅ 所有分片上传完成，开始合并...")
    
    # 创建分片列表，使用正确的格式
    parts = []
    for i in range(1, part_count + 1):
        part = CompletePart()
        part.partNum = i
        part.etag = part_etags[i]
        parts.append(part)
    
    # 创建完成多部分上传请求对象
    complete_request = CompleteMultipartUploadRequest()
    complete_request.parts = parts
    
    complete_resp = obs_client.completeMultipartUpload(
        bucketName=BUCKET_NAME,
        objectKey=object_key,
        uploadId=upload_id,
        completeMultipartUploadRequest=complete_request
    )

    if complete_resp.status < 300:
        print(f"🎉 文件上传成功！对象路径: {object_key}")
        print(f"🔗 访问地址: {SERVER}/{BUCKET_NAME}/{object_key}")
    else:
        print(f"❌ 合并失败: {complete_resp.errorMessage}")

if __name__ == '__main__':
    # 上传 HeyGem-Linux-Python-Hack.tar.gz 压缩包
    local_file = "/mnt/public/HeyGem-Linux-Python-Hack.tar.gz"
    obs_object_key = "HeyGem-Linux-Python-Hack.tar.gz"

    upload_large_file(
        file_path=local_file,
        object_key=obs_object_key,
        part_size=10 * 1024 * 1024,  # 10MB 每片（可根据网络调整）
        max_workers=10               # 并发线程数
    )