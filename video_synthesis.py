import hashlib
import os
import re
import time
import tempfile
import shutil
import requests
import random
import cv2
import subprocess
import traceback
from typing import Optional, Tuple
import threading
import queue
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from task_manager import video_task_manager
import service.trans_dh_service

from h_utils.custom import CustomError
from y_utils.config import GlobalConfig
from y_utils.logger import logger
# Configure logging
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
# logger = logging.getLogger("video_synthesis")

# Constants
MODELS_BASE_DIR = "models"
TEMP_DIR = "temp"
# 文件名标准化函数


def sanitize_filename(filename):
    """
    标准化文件名，移除特殊字符并保留扩展名。
    """
    # 分离文件名和扩展名
    name, ext = os.path.splitext(filename)
    # 使用正则表达式替换特殊字符为下划线
    sanitized_name = re.sub(r"[^a-zA-Z0-9_-]", "_", name)
    # 返回标准化后的文件名
    return f"{sanitized_name}{ext}"


def write_video(
    output_imgs_queue,
    temp_dir,
    result_dir,
    work_id,
    audio_path,
    result_queue,
    width,
    height,
    fps,
    watermark_switch=0,
    digital_auth=0,
):
    # fps=25
    output_mp4 = os.path.join("./temp", "{}.mp4".format(work_id))
    result_path = os.path.join("./result", "{}.mp4".format(work_id))

    # Ensure output directories exist
    os.makedirs(os.path.dirname(output_mp4), exist_ok=True)
    os.makedirs(os.path.dirname(result_path), exist_ok=True)

    # Try different codecs in order of preference for compatibility
    codecs_to_try = [
        cv2.VideoWriter_fourcc(*"mp4v"),  # MPEG-4 Part 2 (most compatible)
        cv2.VideoWriter_fourcc(*"XVID"),  # Xvid MPEG-4
        cv2.VideoWriter_fourcc(*"MJPG"),  # Motion JPEG (fallback)
        cv2.VideoWriter_fourcc(*"X264"),  # H.264 alternative
    ]

    video_write = None
    for fourcc in codecs_to_try:
        video_write = cv2.VideoWriter(output_mp4, fourcc, fps, (width, height))
        if video_write.isOpened():
            logger.info(
                f"Successfully initialized VideoWriter with fourcc: {fourcc}")
            break
        else:
            video_write.release()

    try:
        if video_write is None or not video_write.isOpened():
            logger.warning(
                f"OpenCV VideoWriter failed for {work_id}, falling back to FFmpeg-based approach")
            # Fallback: save frames as images and use FFmpeg to create video
            frames_dir = os.path.join("./temp", f"{work_id}_frames")
            os.makedirs(frames_dir, exist_ok=True)

            frame_count = 0
            while True:
                state, reason, value_ = output_imgs_queue.get()
                if type(state) == bool and state == True:
                    logger.info(f"Custom VideoWriter [{work_id}]视频帧队列处理已结束")
                    break
                else:
                    if type(state) == bool and state == False:
                        logger.error(
                            f"Custom VideoWriter [{work_id}]任务视频帧队列 -> 异常原因:[{reason}]")
                        raise CustomError(reason)

                    # Save frames as images
                    for result_img in value_:
                        frame_path = os.path.join(
                            frames_dir, f"frame_{frame_count:06d}.jpg")
                        cv2.imwrite(frame_path, result_img)
                        frame_count += 1
                    logger.info(f"更新任务状态 任务id:{work_id}")
                    video_task_manager.update_task(
                        work_id,
                        status='processing',
                        code=302,
                        title='合成中',
                        msg='合成中',
                        time=str(int(time.time()))
                    )

            # Create video from frames using FFmpeg
            if frame_count > 0:
                ffmpeg_cmd = f"ffmpeg -loglevel warning -y -r {fps} -i {frames_dir}/frame_%06d.jpg -c:v libx264 -preset fast -crf 18 -pix_fmt yuv420p {output_mp4}"
                logger.info(f"Creating video from frames: {ffmpeg_cmd}")
                result = subprocess.run(
                    ffmpeg_cmd, shell=True, check=True, capture_output=True, text=True)
                logger.info("Successfully created video from frames")

                # Clean up frame files
                import shutil
                shutil.rmtree(frames_dir, ignore_errors=True)
            else:
                logger.error(f"No frames to process for {work_id}")
                result_queue.put([False, f"没有帧数据可处理"])
                return
        else:
            print("Custom VideoWriter init done")
            frame_buffer = []
            buffer_size = 10  # Buffer frames for batch writing

            while True:
                state, reason, value_ = output_imgs_queue.get()
                if type(state) == bool and state == True:
                    logger.info(
                        "Custom VideoWriter [{}]视频帧队列处理已结束".format(work_id)
                    )

                    # Write any remaining frames in buffer
                    if frame_buffer:
                        for buffered_frame in frame_buffer:
                            video_write.write(buffered_frame)
                        frame_buffer.clear()

                    logger.info(
                        "Custom VideoWriter Silence Video saved in {}".format(
                            os.path.realpath(output_mp4)
                        )
                    )
                    break
                else:
                    if type(state) == bool and state == False:
                        logger.error(
                            "Custom VideoWriter [{}]任务视频帧队列 -> 异常原因:[{}]".format(
                                work_id, reason
                            )
                        )
                        raise CustomError(reason)

                    # Add frames to buffer for batch processing
                    for result_img in value_:
                        frame_buffer.append(result_img)

                        # Write buffer when it reaches the buffer size
                        if len(frame_buffer) >= buffer_size:
                            for buffered_frame in frame_buffer:
                                video_write.write(buffered_frame)
                            frame_buffer.clear()
                    logger.info(f"更新任务状态 任务id:{work_id}")
                    video_task_manager.update_task(
                        work_id,
                        status='processing',
                        code=302,
                        title='合成中',
                        msg='合成中',
                        time=str(int(time.time()))
                    )
            # Ensure video writer is properly released
            if video_write is not None and video_write.isOpened():
                video_write.release()

        # Optimize FFmpeg commands for better performance
        if watermark_switch == 1 and digital_auth == 1:
            logger.info(
                "Custom VideoWriter [{}]任务需要水印和数字人标识".format(work_id)
            )
            if width > height:
                command = 'ffmpeg -loglevel warning -y -threads 0 -i {} -i {} -i {} -i {} -filter_complex "overlay=(main_w-overlay_w)-10:(main_h-overlay_h)-10,overlay=(main_w-overlay_w)-10:10" -c:a aac -c:v libx264 -preset fast -crf 18 -movflags +faststart {}'.format(
                    audio_path,
                    output_mp4,
                    GlobalConfig.instance().watermark_path,
                    GlobalConfig.instance().digital_auth_path,
                    result_path,
                )
                logger.info("command:{}".format(command))
            else:
                command = 'ffmpeg -loglevel warning -y -threads 0 -i {} -i {} -i {} -i {} -filter_complex "overlay=(main_w-overlay_w)-10:(main_h-overlay_h)-10,overlay=(main_w-overlay_w)-10:10" -c:a aac -c:v libx264 -preset fast -crf 18 -movflags +faststart {}'.format(
                    audio_path,
                    output_mp4,
                    GlobalConfig.instance().watermark_path,
                    GlobalConfig.instance().digital_auth_path,
                    result_path,
                )
                logger.info("command:{}".format(command))
        elif watermark_switch == 1 and digital_auth == 0:
            logger.info("Custom VideoWriter [{}]任务需要水印".format(work_id))
            command = 'ffmpeg -loglevel warning -y -threads 0 -i {} -i {} -i {} -filter_complex "overlay=(main_w-overlay_w)-10:(main_h-overlay_h)-10" -c:a aac -c:v libx264 -preset fast -crf 18 -movflags +faststart {}'.format(
                audio_path,
                output_mp4,
                GlobalConfig.instance().watermark_path,
                result_path,
            )
            logger.info("command:{}".format(command))
        elif watermark_switch == 0 and digital_auth == 1:
            logger.info("Custom VideoWriter [{}]任务需要数字人标识".format(work_id))
            if width > height:
                command = 'ffmpeg -loglevel warning -y -threads 0 -i {} -i {} -i {} -filter_complex "overlay=(main_w-overlay_w)-10:10" -c:a aac -c:v libx264 -preset fast -crf 18 -movflags +faststart {}'.format(
                    audio_path,
                    output_mp4,
                    GlobalConfig.instance().digital_auth_path,
                    result_path,
                )
                logger.info("command:{}".format(command))
            else:
                command = 'ffmpeg -loglevel warning -y -threads 0 -i {} -i {} -i {} -filter_complex "overlay=(main_w-overlay_w)-10:10" -c:a aac -c:v libx264 -preset fast -crf 18 -movflags +faststart {}'.format(
                    audio_path,
                    output_mp4,
                    GlobalConfig.instance().digital_auth_path,
                    result_path,
                )
                logger.info("command:{}".format(command))
        else:
            command = "ffmpeg -loglevel warning -y -threads 0 -i {} -i {} -c:a aac -c:v libx264 -preset fast -crf 18 -movflags +faststart {}".format(
                audio_path, output_mp4, result_path
            )
            logger.info("Custom command:{}".format(command))

        # Use subprocess.run for better error handling and performance
        result = subprocess.run(command, shell=True,
                                check=True, capture_output=True, text=True)
        logger.info(f"FFmpeg completed successfully: {result.stdout}")

        print("###### Custom Video Writer write over")
        print(f"###### Video result saved in {os.path.realpath(result_path)}")
        result_queue.put([True, result_path])

    except subprocess.CalledProcessError as e:
        logger.error(f"FFmpeg failed: {e.stderr}")
        result_queue.put([False, f"FFmpeg处理失败: {e.stderr}"])
    except Exception as e:
        logger.error(
            "Custom VideoWriter [{}]视频帧队列处理异常结束，异常原因:[{}]".format(
                work_id, e.__str__()
            )
        )
        result_queue.put(
            [
                False,
                "[{}]视频帧队列处理异常结束，异常原因:[{}]".format(
                    work_id, e.__str__()
                ),
            ]
        )
    finally:
        logger.info("Custom VideoWriter 后处理进程结束")


service.trans_dh_service.write_video = write_video


class VideoSynthesizer:
    """
    Processor for handling video synthesis tasks.
    """

    def __init__(self):
        """Initialize the video synthesizer."""
        self.task = service.trans_dh_service.TransDhTask()
        # Create necessary directories
        os.makedirs(MODELS_BASE_DIR, exist_ok=True)
        os.makedirs(TEMP_DIR, exist_ok=True)

        # Initialize task queue and worker threads
        self.task_queue = queue.Queue()
        self.worker_threads = []
        self.max_workers = 1  # Maximum number of concurrent synthesis tasks
        self.start_worker_threads()

    def process_video(
        self, audio_file, video_file, watermark=False, digital_auth=False, task_id=None
    ):
        code = task_id
        # 使用与 queue_synthesis_task 一致的目录结构
        temp_dir = os.path.join(TEMP_DIR, code)
        result_dir = "result"
        os.makedirs(temp_dir, exist_ok=True)
        os.makedirs(result_dir, exist_ok=True)

        try:
            logger.info(f"开始处理视频合成，任务ID: {code}")
            logger.info(f"音频文件: {audio_file}")
            logger.info(f"视频文件: {video_file}")
            logger.info(f"临时目录: {temp_dir}")

            cap = cv2.VideoCapture(video_file)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = 25
            cap.release()

            # 设置任务字典，用于 write_video 方法
            self.task.task_dic[code] = f"{result_dir}/{code}"

            # 调用核心的视频合成逻辑
            logger.info(f"调用 self.task.work() 开始视频合成...")
            self.task.work(audio_file, video_file, code, 0, 0, 0, 0)

            logger.info(f"{code} 任务处理返回结果{self.task.task_dic[code]}")

            # 检查处理结果
            if isinstance(self.task.task_dic[code], list) and len(self.task.task_dic[code]) > 3:
                msg = self.task.task_dic[code][3]
            else:
                msg = "处理完成"

            output_video_path = f"result/{code}.mp4"

            # 验证输出文件是否存在
            if os.path.exists(output_video_path):
                logger.info(f"视频合成成功，输出文件: {output_video_path}")
                return output_video_path, msg
            else:
                error_msg = f"视频合成失败，输出文件不存在: {output_video_path}"
                logger.error(error_msg)
                return None, error_msg

        except Exception as e:
            logger.error(f"处理视频时发生错误: {e}")
            logger.error(f"错误详情: {traceback.format_exc()}")
            return None, str(e)  # 出错时也返回两个值，msg 是异常信息

    def start_worker_threads(self):
        """Start worker threads for processing synthesis tasks."""
        for i in range(self.max_workers):
            thread = threading.Thread(target=self.worker_loop, daemon=True)
            thread.start()
            self.worker_threads.append(thread)

    def worker_loop(self):
        """Worker loop for processing synthesis tasks."""
        while True:
            try:
                # 处理新的队列格式，支持音频生成和视频合成
                queue_item = self.task_queue.get()
                
                if len(queue_item) == 6:
                    # 新格式：包含content，需要先生成音频
                    task_id, audio_path, video_file_path, model_id, callback_url, content = queue_item
                    self.process_synthesis_task_with_audio_generation(
                        task_id, video_file_path, model_id, callback_url, content)
                else:
                    # 旧格式：音频已生成
                    task_id, audio_path, video_file_path, model_id, callback_url = queue_item
                    self.process_synthesis_task(
                        task_id, audio_path, video_file_path, model_id, callback_url)
                        
            except Exception as e:
                logger.error(f"Error in worker thread: {str(e)}")
            finally:
                self.task_queue.task_done()

    async def download_audio(self, url: str, output_path: str) -> bool:
        """
        Download an audio file from a URL.

        Args:
            url: URL of the audio to download
            output_path: Path to save the downloaded audio

        Returns:
            True if download was successful, False otherwise
        """
        try:
            # Create a temporary file for downloading
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_file:
                temp_path = temp_file.name

            # Download the audio
            response = requests.get(url, stream=True, timeout=60)
            if response.status_code != 200:
                logger.error(
                    f"Failed to download audio, status code: {response.status_code}")
                return False

            # Save the audio to the temporary file
            with open(temp_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)

            # Move the temporary file to the output path
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            shutil.move(temp_path, output_path)

            logger.info(f"Successfully downloaded audio to {output_path}")
            return True
        except Exception as e:
            logger.error(f"Error downloading audio: {str(e)}")
            # Clean up temporary file if it exists
            if 'temp_path' in locals() and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except:
                    pass
            return False

    def extract_video_frame(self, video_path: str, output_path: str, frame_number: Optional[int] = None) -> bool:
        """
        Extract a frame from a video.

        Args:
            video_path: Path to the video file
            output_path: Path to save the extracted frame
            frame_number: Frame number to extract (random if None)

        Returns:
            True if extraction was successful, False otherwise
        """
        try:
            # Open the video file
            cap = cv2.VideoCapture(video_path)

            # Check if video opened successfully
            if not cap.isOpened():
                logger.error(f"Failed to open video file: {video_path}")
                return False

            # Get total number of frames
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

            # If frame_number is None, choose a random frame
            if frame_number is None:
                frame_number = random.randint(0, total_frames - 1)

            # If requested frame is beyond total frames, use the middle frame
            if frame_number >= total_frames:
                frame_number = total_frames // 2

            # Set position to the requested frame
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)

            # Read the frame
            ret, frame = cap.read()

            # Release the video capture object
            cap.release()

            if not ret:
                logger.error(f"Failed to read frame {frame_number} from video")
                return False

            # Save the frame as an image
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            cv2.imwrite(output_path, frame)

            logger.info(f"Successfully extracted frame to {output_path}")
            return True
        except Exception as e:
            logger.error(f"Error extracting video frame: {str(e)}")
            return False

    def synthesize_video(self, audio_path: str, video_path: str, output_path: str) -> bool:
        """
        Synthesize a video using the audio and reference video.

        Args:
            audio_path: Path to the audio file
            video_path: Path to the reference video file
            output_path: Path to save the synthesized video

        Returns:
            True if synthesis was successful, False otherwise
        """
        try:
            # Use ffmpeg to combine audio and video
            command = f"ffmpeg -loglevel warning -y -i {audio_path} -i {video_path} -c:a aac -c:v libx264 -crf 15 -strict -2 {output_path}"
            logger.info(f"Running command: {command}")

            # Run the command
            result = subprocess.run(command, shell=True, check=True)

            if result.returncode == 0:
                logger.info(f"Successfully synthesized video to {output_path}")
                return True
            else:
                logger.error(
                    f"Failed to synthesize video, return code: {result.returncode}")
                return False
        except Exception as e:
            logger.error(f"Error synthesizing video: {str(e)}")
            return False

    async def queue_synthesis_task(self, task_id: str, model_id: str, video_file_path: str, content: str = None, audio_file_path: str = None, callback_url: Optional[str] = None) -> None:
        """
        Queue a video synthesis task.

        Args:
            task_id: Task ID
            model_id: Model ID for the reference video (可选，当使用上传音频时)
            video_file_path: Path to the uploaded video file
            content: Text content for audio generation (可选，当使用GPT-SoVITS时)
            audio_file_path: Path to uploaded audio file (可选，当直接使用上传音频时)
            callback_url: Optional callback URL
        """
        # Create task directory
        task_dir = os.path.join(TEMP_DIR, task_id)
        os.makedirs(task_dir, exist_ok=True)

        try:
            logger.info(f"Queueing synthesis task {task_id} for processing")

            if audio_file_path:
                # 使用上传的音频文件，直接进行视频合成
                logger.info(f"Using uploaded audio file: {audio_file_path}")
                self.task_queue.put(
                    (task_id, audio_file_path, video_file_path, model_id, callback_url))
            elif content and model_id:
                # 使用GPT-SoVITS生成音频，然后进行视频合成
                logger.info(f"Using GPT-SoVITS to generate audio from text")
                self.task_queue.put(
                    (task_id, None, video_file_path, model_id, callback_url, content))
            else:
                raise Exception("必须提供音频文件或者文本内容和模型ID")

        except Exception as e:
            logger.error(f"Error queueing task {task_id}: {str(e)}")
            # Update task status in database
            from database import get_db, update_task_status
            db = get_db_session()
            try:
                update_task_status(db, task_id, "failed",
                                   error_reason=f"处理失败: {str(e)}")
            finally:
                db.close()

    def process_synthesis_task_with_audio_generation(self, task_id: str, video_file_path: str, model_id: str, callback_url: Optional[str] = None, content: str = None) -> None:
        """
        Process a video synthesis task with audio generation in consumer.

        Args:
            task_id: Task ID
            video_file_path: Path to the uploaded video file
            model_id: Model ID for reference
            callback_url: Optional callback URL
            content: Text content for audio generation
        """
        try:
            logger.info(f"开始处理视频合成任务（包含音频生成）: {task_id}")
            
            # 创建任务目录
            task_dir = os.path.join(TEMP_DIR, task_id)
            os.makedirs(task_dir, exist_ok=True)

            # 第一步：生成音频（在消费者线程中执行）
            logger.info(f"开始生成音频，任务ID: {task_id}")
            
            # 更新任务状态为音频生成中
            from database import get_db_session, update_task_status
            db = get_db_session()
            try:
                update_task_status(db, task_id, "processing", 
                                 error_reason="正在生成音频...")
            finally:
                db.close()

            # 调用音频生成（同步调用，在消费者线程中执行）
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                from management_api import generate_audio_from_text
                audio_path = loop.run_until_complete(
                    generate_audio_from_text(content, task_id, task_dir, model_id)
                )
                logger.info(f"音频生成成功: {audio_path}")
            finally:
                loop.close()

            # 第二步：更新任务状态为视频合成中
            db = get_db_session()
            try:
                update_task_status(db, task_id, "processing", 
                                 error_reason="正在合成视频...")
            finally:
                db.close()

            # 第三步：进行视频合成
            logger.info(f"开始视频合成，音频文件: {audio_path}")
            logger.info(f"视频文件: {video_file_path}")

            # 使用 process_video 方法，它内部调用 self.task.work()
            output_video_path, msg = self.process_video(
                audio_file=audio_path,
                video_file=video_file_path,
                watermark=False,
                digital_auth=False,
                task_id=task_id
            )

            if output_video_path is None:
                # 处理失败
                error_msg = f"视频合成失败: {msg}"
                logger.error(error_msg)

                # Update task status in database
                db = get_db_session()
                try:
                    update_task_status(db, task_id, "failed",
                                       error_reason=error_msg)
                finally:
                    db.close()
                return

            # 处理成功
            logger.info(f"视频合成成功: {output_video_path}")

            # Update task status to completed with download URL
            download_url = f"/video/{task_id}"
            db = get_db_session()
            try:
                update_task_status(db, task_id, "completed", download_url," ")
                logger.info(f"Task {task_id} completed successfully")
            finally:
                db.close()

            # Clean up temporary task directory after successful completion
            try:
                if os.path.exists(task_dir):
                    shutil.rmtree(task_dir)
                    logger.info(f"Cleaned up temporary directory: {task_dir}")
            except Exception as cleanup_error:
                logger.warning(
                    f"Failed to clean up temporary directory {task_dir}: {str(cleanup_error)}")

        except Exception as e:
            logger.error(
                f"Error processing synthesis task with audio generation {task_id}: {str(e)}")
            # Update task status to failed
            from database import get_db, update_task_status
            db = get_db_session()
            try:
                update_task_status(db, task_id, "failed",
                                   error_reason=f"处理失败: {str(e)}")
            finally:
                db.close()

            # Clean up temporary task directory after failure
            task_dir = os.path.join(TEMP_DIR, task_id)
            try:
                if os.path.exists(task_dir):
                    shutil.rmtree(task_dir)
                    logger.info(
                        f"Cleaned up temporary directory after failure: {task_dir}")
            except Exception as cleanup_error:
                logger.warning(
                    f"Failed to clean up temporary directory {task_dir}: {str(cleanup_error)}")

    def process_synthesis_task(self, task_id: str, audio_path: str, video_file_path: str, model_id: str, callback_url: Optional[str] = None) -> None:
        """
        Process a video synthesis task using self.task.work() method.

        Args:
            task_id: Task ID
            audio_path: Path to the generated audio file
            video_file_path: Path to the uploaded video file
            model_id: Model ID for reference
            callback_url: Optional callback URL
        """
        try:
            logger.info(f"开始处理视频合成任务: {task_id}")
            logger.info(f"音频文件: {audio_path}")
            logger.info(f"视频文件: {video_file_path}")

            # 使用 process_video 方法，它内部调用 self.task.work()
            output_video_path, msg = self.process_video(
                audio_file=audio_path,
                video_file=video_file_path,
                watermark=False,
                digital_auth=False,
                task_id=task_id
            )

            if output_video_path is None:
                # 处理失败
                error_msg = f"视频合成失败: {msg}"
                logger.error(error_msg)

                # Update task status in database
                from database import get_db, update_task_status
                db = get_db_session()
                try:
                    update_task_status(db, task_id, "failed",
                                       error_reason=error_msg)
                finally:
                    db.close()
                return

            # 处理成功
            logger.info(f"视频合成成功: {output_video_path}")

            # Update task status to completed with download URL
            download_url = f"/video/{task_id}"
            from database import get_db, update_task_status
            db = get_db_session()
            try:
                update_task_status(db, task_id, "completed", download_url," ")
                logger.info(f"Task {task_id} completed successfully")
            finally:
                db.close()

            # Clean up temporary task directory after successful completion
            task_dir = os.path.join(TEMP_DIR, task_id)
            try:
                if os.path.exists(task_dir):
                    shutil.rmtree(task_dir)
                    logger.info(f"Cleaned up temporary directory: {task_dir}")
            except Exception as cleanup_error:
                logger.warning(
                    f"Failed to clean up temporary directory {task_dir}: {str(cleanup_error)}")

        except Exception as e:
            logger.error(
                f"Error processing synthesis task {task_id}: {str(e)}")
            # Update task status to failed
            from database import get_db, update_task_status
            db = get_db_session()
            try:
                update_task_status(db, task_id, "failed",
                                   error_reason=f"处理失败: {str(e)}")
            finally:
                db.close()

            # Clean up temporary task directory after failure
            task_dir = os.path.join(TEMP_DIR, task_id)
            try:
                if os.path.exists(task_dir):
                    shutil.rmtree(task_dir)
                    logger.info(
                        f"Cleaned up temporary directory after failure: {task_dir}")
            except Exception as cleanup_error:
                logger.warning(
                    f"Failed to clean up temporary directory {task_dir}: {str(cleanup_error)}")

    def get_audio_duration(self, audio_path: str) -> int:
        """
        Get the duration of an audio file in seconds.

        Args:
            audio_path: Path to the audio file

        Returns:
            Duration in seconds (rounded to integer)
        """
        try:
            # Use ffprobe to get audio duration
            command = f'ffprobe -v quiet -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "{audio_path}"'
            result = subprocess.run(
                command, shell=True, capture_output=True, text=True)

            if result.returncode == 0:
                duration = float(result.stdout.strip())
                return int(round(duration))
            else:
                logger.error(
                    f"Failed to get audio duration using ffprobe: {result.stderr}")
                return 0
        except Exception as e:
            logger.error(f"Error getting audio duration: {str(e)}")
            return 0

    def calculate_md5(self, file_path: str, chunk_size=8192):
        with open(file_path, "rb") as f:
            md5_hash = hashlib.md5()
            while chunk := f.read(8192):
                md5_hash.update(chunk)
        return md5_hash.hexdigest()

    def call_callback(self, task_id: str, callback_url: str) -> bool:
        """
        Call the callback URL for a completed task.

        Args:
            task_id: Task ID
            callback_url: Callback URL

        Returns:
            True if callback was successful, False otherwise
        """
        try:
            # Get task data
            task_data = video_task_manager.get_task(task_id)
            if not task_data:
                logger.error(f"Task {task_id} not found for callback")
                return False

            # Prepare callback data
            callback_data = {
                "code": task_data.get("code", 200),
                "title": task_data.get("title", "合成完成"),
                "msg": task_data.get("msg", "ok"),
                "time": task_data.get("time", str(int(time.time()))),
                "task_id": task_id,
                "oss_url": task_data.get("oss_url", ""),
                "img_url": task_data.get("img_url", ""),
                "jg": task_data.get("jg", "yes"),
                "seconds": task_data.get("seconds"),
                "md5": task_data.get("md5")
            }

            # Send POST request to callback URL
            response = requests.post(
                callback_url, json=callback_data, timeout=30)

            if response.status_code == 200:
                logger.info(
                    f"Successfully called callback URL for task {task_id}")
                return True
            else:
                logger.error(
                    f"Failed to call callback URL, status code: {response.status_code}")
                return False
        except Exception as e:
            logger.error(
                f"Error calling callback URL for task {task_id}: {str(e)}")
            return False
