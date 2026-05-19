"""
批处理API模块
包含Excel模板下载和批量创建任务功能
"""

import os
import io
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, status, File, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional

from database import (
    get_db_session, User, Model, VideoModel,
    get_completed_models_by_user, get_all_completed_models,
    get_completed_video_models_by_user, get_all_completed_video_models,
    create_task
)
from auth import require_login

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

router = APIRouter(prefix="/api", tags=["批处理"])

def get_db_with_pool():
    """获取数据库会话（使用线程池管理）"""
    db = get_db_session()
    try:
        yield db
    finally:
        db.close()

class BatchTaskResult(BaseModel):
    success_count: int
    failed_count: int
    failed_tasks: List[dict]

@router.get("/download_excel_template")
async def download_excel_template(
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """下载Excel批量任务模板"""
    try:
        # 获取用户可用的模型和视频形象
        if current_user.is_admin():
            models = get_all_completed_models(db, limit=1000)
            video_models = get_all_completed_video_models(db, limit=1000)
        else:
            models = get_completed_models_by_user(db, current_user.id, limit=1000)
            video_models = get_completed_video_models_by_user(db, current_user.id, limit=1000)

        # 创建示例数据
        sample_data = []
        
        # 添加示例行
        if models and video_models:
            sample_data.append({
                "任务名称": "示例任务1",
                "任务内容": "这是一个示例任务的内容",
                "音频模型UUID": models[0].model_uuid if models else "",
                "视频形象UUID": video_models[0].model_uuid if video_models else "",
                "字幕选项": "无"
            })
        
        # 添加空行供用户填写
        for i in range(2, 11):  # 添加9个空行
            sample_data.append({
                "任务名称": f"",
                "任务内容": "",
                "音频模型UUID": "",
                "视频形象UUID": "",
                "字幕选项": "无"
            })

        # 创建DataFrame
        df = pd.DataFrame(sample_data)

        # 创建说明工作表
        instructions = [
            ["字段说明", ""],
            ["任务名称", "必填，任务的名称，不能重复"],
            ["任务内容", "可选，任务的文本内容"],
            ["音频模型UUID", "可选，用于语音合成的音频模型UUID"],
            ["视频形象UUID", "可选，用于视频生成的视频形象UUID"],
            ["字幕选项", "可选，字幕显示选项：无、白、黑，默认为无"],
            ["", ""],
            ["可用的音频模型", ""],
        ]
        
        # 添加可用的音频模型信息
        for model in models[:20]:  # 最多显示20个
            instructions.append([f"模型名称: {model.model_name}", f"UUID: {model.model_uuid}"])
        
        instructions.append(["", ""])
        instructions.append(["可用的视频形象", ""])
        
        # 添加可用的视频形象信息
        for video_model in video_models[:20]:  # 最多显示20个
            instructions.append([f"形象名称: {video_model.model_name}", f"UUID: {video_model.model_uuid}"])

        instructions_df = pd.DataFrame(instructions, columns=["说明", "详情"])

        # 创建Excel文件
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='批量任务模板', index=False)
            instructions_df.to_excel(writer, sheet_name='使用说明', index=False)
            
            # 调整列宽
            workbook = writer.book
            worksheet = writer.sheets['批量任务模板']
            for column in worksheet.columns:
                max_length = 0
                column_letter = column[0].column_letter
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                adjusted_width = min(max_length + 2, 50)
                worksheet.column_dimensions[column_letter].width = adjusted_width

        output.seek(0)

        # 返回文件
        return StreamingResponse(
            io.BytesIO(output.read()),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=batch_tasks_template.xlsx"}
        )

    except Exception as e:
        logger.error(f"生成Excel模板失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"生成模板失败: {str(e)}"
        )

@router.post("/batch_create_tasks")
async def batch_create_tasks(
    excel_file: UploadFile = File(...),
    current_user: User = Depends(require_login),
    db: Session = Depends(get_db_with_pool)
):
    """批量创建任务"""
    try:
        # 验证文件格式
        if not excel_file.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="请上传Excel文件（.xlsx或.xls格式）"
            )

        # 读取Excel文件
        content = await excel_file.read()
        df = pd.read_excel(io.BytesIO(content), sheet_name='批量任务模板')

        # 验证必要的列是否存在
        required_columns = ['任务名称']
        missing_columns = [col for col in required_columns if col not in df.columns]
        if missing_columns:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Excel文件缺少必要的列: {', '.join(missing_columns)}"
            )

        # 获取用户现有的任务名称，用于检查重复
        from database import get_tasks_by_user
        existing_tasks = get_tasks_by_user(db, current_user.id)
        existing_task_names = {task.task_name for task in existing_tasks}

        success_count = 0
        failed_count = 0
        failed_tasks = []

        # 处理每一行数据
        for index, row in df.iterrows():
            try:
                # 跳过空行
                if pd.isna(row['任务名称']) or str(row['任务名称']).strip() == '':
                    continue

                task_name = str(row['任务名称']).strip()
                
                # 检查任务名称是否重复
                if task_name in existing_task_names:
                    failed_tasks.append({
                        "row": index + 2,  # Excel行号（从2开始，因为有标题行）
                        "task_name": task_name,
                        "error": "任务名称已存在"
                    })
                    failed_count += 1
                    continue

                # 获取其他字段
                content = str(row.get('任务内容', '')).strip() if not pd.isna(row.get('任务内容')) else None
                model_uuid = str(row.get('音频模型UUID', '')).strip() if not pd.isna(row.get('音频模型UUID')) else None
                video_model_uuid = str(row.get('视频形象UUID', '')).strip() if not pd.isna(row.get('视频形象UUID')) else None
                subtitle_option = str(row.get('字幕选项', '无')).strip() if not pd.isna(row.get('字幕选项')) else '无'

                # 清理空字符串
                if model_uuid == '':
                    model_uuid = None
                if video_model_uuid == '':
                    video_model_uuid = None
                if content == '':
                    content = None

                # 验证音频模型UUID（如果提供）
                if model_uuid:
                    model = db.query(Model).filter(Model.model_uuid == model_uuid).first()
                    if not model:
                        failed_tasks.append({
                            "row": index + 2,
                            "task_name": task_name,
                            "error": f"音频模型UUID不存在: {model_uuid}"
                        })
                        failed_count += 1
                        continue
                    
                    # 检查权限
                    if not current_user.is_admin() and model.user_id != current_user.id:
                        failed_tasks.append({
                            "row": index + 2,
                            "task_name": task_name,
                            "error": f"无权限使用音频模型: {model_uuid}"
                        })
                        failed_count += 1
                        continue
                    
                    # 检查模型状态
                    if model.train_status != 'completed':
                        failed_tasks.append({
                            "row": index + 2,
                            "task_name": task_name,
                            "error": f"音频模型未完成训练: {model_uuid}"
                        })
                        failed_count += 1
                        continue

                # 验证视频形象UUID（如果提供）
                if video_model_uuid:
                    from database import get_video_model_by_uuid
                    video_model = get_video_model_by_uuid(db, video_model_uuid)
                    if not video_model:
                        failed_tasks.append({
                            "row": index + 2,
                            "task_name": task_name,
                            "error": f"视频形象UUID不存在: {video_model_uuid}"
                        })
                        failed_count += 1
                        continue
                    
                    # 检查权限
                    if not current_user.is_admin() and video_model.user_id != current_user.id:
                        failed_tasks.append({
                            "row": index + 2,
                            "task_name": task_name,
                            "error": f"无权限使用视频形象: {video_model_uuid}"
                        })
                        failed_count += 1
                        continue
                    
                    # 检查视频形象状态
                    if video_model.train_status != 'completed':
                        failed_tasks.append({
                            "row": index + 2,
                            "task_name": task_name,
                            "error": f"视频形象未完成训练: {video_model_uuid}"
                        })
                        failed_count += 1
                        continue

                # 创建任务
                task = create_task(
                    db, current_user.id, task_name, content, 
                    model_uuid, video_model_uuid, subtitle_option
                )
                
                # 添加到已存在的任务名称集合中，避免后续重复
                existing_task_names.add(task_name)
                success_count += 1

            except Exception as e:
                failed_tasks.append({
                    "row": index + 2,
                    "task_name": str(row.get('任务名称', f'第{index+2}行')),
                    "error": str(e)
                })
                failed_count += 1

        return {
            "code": 200,
            "msg": f"批量创建完成，成功: {success_count}个，失败: {failed_count}个",
            "data": {
                "success_count": success_count,
                "failed_count": failed_count,
                "failed_tasks": failed_tasks
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量创建任务失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"批量创建失败: {str(e)}"
        )