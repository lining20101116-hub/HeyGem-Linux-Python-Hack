# 在GroupedDigitalHumanCreateRequest后面添加更新请求模型
import re

with open('api/group_api.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 添加更新请求模型
pattern = r'(class GroupedDigitalHumanCreateRequest\(BaseModel\):.*?order_index: int = Field\(default=0, description="排序索引"\))'
replacement = r'\1\n\nclass GroupedDigitalHumanUpdateRequest(BaseModel):\n    name: Optional[str] = Field(None, description="数字人名称")\n    order_index: Optional[int] = Field(None, description="排序索引")'

content = re.sub(pattern, replacement, content, flags=re.DOTALL)

# 修复更新API函数
pattern = r'@router\.put\("/grouped_digital_humans/\{grouped_human_uuid\}"\)\nasync def update_grouped_digital_human_api\(\n    grouped_human_uuid: str,\n    order_index: int,'
replacement = r'@router.put("/grouped_digital_humans/{grouped_human_uuid}")\nasync def update_grouped_digital_human_api(\n    grouped_human_uuid: str,\n    request: GroupedDigitalHumanUpdateRequest,'

content = re.sub(pattern, replacement, content, flags=re.DOTALL)

# 修复函数内部使用request.order_index
content = content.replace('update_grouped_digital_human_order(db, grouped_human_uuid, order_index)', 
                        'update_grouped_digital_human_order(db, grouped_human_uuid, request.order_index)')

with open('api/group_api.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("修复完成")
