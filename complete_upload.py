#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from obs import ObsClient, CompleteMultipartUploadRequest, CompletePart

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

def complete_multipart_upload():
    """完成多部分上传"""
    
    # 从之前的上传中获取的信息
    upload_id = "00000199298603C3B1676E3144BF920B"  # 从您的输出中获取
    object_key = "HeyGem-Linux-Python-Hack.tar.gz"
    
    # 已经上传成功的分片信息（从您的输出中提取）
    uploaded_parts = {
        1: "27d8797b903ea266bf47ba0fee7fd85d",
        2: "b1cc99cc8806602c1bb70e24808b31fe",
        3: "a04b053409f7c3e0c55a25766b9a66fc",
        4: "47c1821f662c895d9b684f4ddb869fb8",
        5: "a421766b1deaa69cc0654da9d4d4d66f",
        6: "1714958dd9cc0ad761cff6e4283dce99",
        7: "de4bdf85af00f5fd4382e365a352a338",
        8: "e08c3f9f647bf264cf3f94ee349715a5",
        9: "17731f37101163d9e0b7c2a9c9bd4fe9",
        10: "15c72af9548cebde4956d9ea19fcdadb",
        11: "88deac4b9a8d58c5b58ce8349821660c",
        12: "26ceee8dc36305b5f7894d79d164baeb",
        13: "8b053f957c5523d7311541ba2ab5bc64",
        14: "71192fae10295c8136f8431acfc201e8",
        15: "67cdb3373e8a05f2b9fe408c873ee01b",
        16: "512b0b88d8ac0776f0c6c9e8452c26e4",
        17: "cad4754b51894e52abce9780d4e6b1c5",
        18: "d7f66c2a4b407af5a474dee8f70ffd8b",
        19: "2f75bd11c91dc3f14e50dddaf5bcc4ec",
        20: "51ed642fc4b38fbf65e25815c8faef89",
        21: "d47f39df78a9ae8b885c2cb9db816019",
        22: "b14c30485fed1136c48e39fb782c3357",
        23: "89628120750394d3f10021c6e4fc93e3",
        24: "f0d6ee00b198ed3fd95f926519dd198e",
        25: "7e4ee7c741d42a3eb0171d92d35f1a7b",
        26: "9a906f4c463474fe5cbc808f9beae4f3",
        27: "05ed346ce7ad1a3d91b72cccb9a76c0d",
        28: "e9897d3298ab71e8213835a4e37dfd54",
        29: "60fe34dc58dbcd3d2d6c9d1f32935673",
        30: "7b04a547b7f0d221f083bd06bd8c5d97",
        31: "84b01d3d3877678b1f173b3eff405b43",
        32: "177687ac693a00042a680142dea7fb92",
        33: "dda2ec1447afea33f6a0b0f2d54cb63c",
        34: "9c0d5a7515d0e466f81d3a63afd0f7ae",
        35: "aca4068161051671e4f5330b5c733b7c",
        36: "179f629e581aeafd250eb50687519228",
        37: "efebde64da3f4c76b8a85f1af2a9c0e0",
        38: "accb8d0bfc86fd30f24116e11094c255",
        39: "423b6b8abe76a10ff03f7db4485059b2",
        40: "f1c11b443e6e8c28006952ec65217e10",
        41: "6d148a50ca78f3adb1f138ae8e309f0a",
        42: "3c72b7ddd77b85438257c84b70bf1af4",
        43: "8dfa2e0f2f83e2864e1d839ed41111eb",
        44: "2bcc8fc82ca6170eb15c5aa90b3a0378",
        45: "eed38aecab7fb15816427495afa2994a",
        46: "65dacd9b97a2f0c30671b53697ee9e46",
        47: "e487ca4ad2bd7fbbbec3ee07a8cd1e13",
        48: "0457f585bfda17a9fed26ccd008a9147",
        49: "2a79663e6364e7a4decbb4213a82543e",
        50: "e0f8089c989cd8de94c0f655017dc6d5",
        51: "84e0d17b376655a93d30aeb2e81ad15f",
        52: "592d6f3bc46bd9f46eb98f25800a7175",
        53: "f3d4cb3f5d1d49f6346d9f18367895d1",
        54: "1c897ee9d1114b215fe053701579163a",
        55: "15b8d57df17679e482e3a0a53d6c50d7",
        56: "67fdb0f465939211c102283254081ebf",
        57: "459aef6a2cd2781c47359281a60b9de3",
        58: "b0ce07199a76e3c8a3828fcfd182240f",
        59: "a71bda674fb61a5a641ca82087db87c1",
        60: "f2b1758f43bf798ed2e208d3c3291ee6",
        61: "7e1ec7679293589afc301e7801361cc4",
        62: "1263dfe1f7374ef0434311c3b4e4a97b",
        63: "d3f4cb35a2df93f9434bebb1c808384d",
        64: "55f28d1cce79a815963c8800bcad6b80",
        65: "96c6f2e09b432fe3baefbf9fc61d95a0",
        66: "b6540bed286e39c4c37e3bbc16014285",
        67: "696b84ab590ab8fc933f14aa606e1424",
        68: "fcac386f30fc18c3db008846caac0fdc",
        69: "9b5f42296c7701526601df51cb949673",
        70: "1a2ab1dc547e446489c13722ad8f8863",
        71: "fddd868169b886e753cafe6dd57b00bc",
        72: "af9beb5b93b450303b5f503761cfad3d",
        73: "d52e8b7952f7a12bfd238e23bf81263c",
        74: "2c3b11b895f92492e156986955545014",
        75: "6c2e6e7f3c0852949205a08f8843dc1b",
        76: "109651bd8e28cb701c40177dab75181e",
        77: "46578a0eb5d90da7ddb7bc187a810799",
        78: "6f39272326edb34d57f379e3b8c3fa81",
        79: "fdcbdf4125fa812c586d4a66ba796bc6",
        80: "ad3a8b7995d381b0a104ebe3fed6d571",
        81: "4db1694778bf3133e265d2ced924720c",
        82: "3a0db90661512c878e758f30b1494bcc"
    }
    
    print(f"🔗 Upload ID: {upload_id}")
    print(f"📦 Object Key: {object_key}")
    print(f"📊 已上传分片数量: {len(uploaded_parts)}")
    
    # 由于总共应该有897个分片，而只上传了82个，我们不能完成合并
    # 需要检查是否所有分片都已上传
    total_parts = 897
    
    if len(uploaded_parts) < total_parts:
        print(f"❌ 错误: 只上传了 {len(uploaded_parts)}/{total_parts} 个分片")
        print("❌ 无法完成合并，需要上传所有分片")
        
        # 列出未上传的分片
        missing_parts = []
        for i in range(1, total_parts + 1):
            if i not in uploaded_parts:
                missing_parts.append(i)
        
        print(f"❌ 缺失的分片: {len(missing_parts)} 个")
        print(f"❌ 缺失分片范围: {missing_parts[0]} - {missing_parts[-1]}")
        
        # 取消这次上传
        print("🗑️ 正在取消多部分上传...")
        try:
            abort_resp = obs_client.abortMultipartUpload(BUCKET_NAME, object_key, upload_id)
            if abort_resp.status < 300:
                print("✅ 多部分上传已取消")
            else:
                print(f"❌ 取消失败: {abort_resp.errorMessage}")
        except Exception as e:
            print(f"❌ 取消异常: {e}")
        
        return False
    
    # 如果所有分片都已上传，创建分片列表进行合并
    print("📝 创建分片列表...")
    parts = []
    for part_num in sorted(uploaded_parts.keys()):
        part = CompletePart()
        part.partNum = part_num
        part.etag = uploaded_parts[part_num]
        parts.append(part)
    
    # 创建完成多部分上传请求
    complete_request = CompleteMultipartUploadRequest()
    complete_request.parts = parts
    
    print("🔄 正在合并分片...")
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
    print("🚀 开始完成多部分上传...")
    success = complete_multipart_upload()
    
    if success:
        print("✅ 上传完成！")
    else:
        print("❌ 上传失败！")
