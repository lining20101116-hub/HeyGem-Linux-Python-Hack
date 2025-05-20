import os
import uuid
import time
import logging
import asyncio
import tempfile
import shutil
import requests
import random
import cv2
import subprocess
from typing import Optional, Tuple, Dict, Any, List
import datetime
import threading
import queue

from task_manager import task_manager
from oss_utils import oss_manager

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("video_synthesis")

# Constants
MODELS_BASE_DIR = "models"
TEMP_DIR = "temp"

class VideoSynthesizer:
    """
    Processor for handling video synthesis tasks.
    """

    def __init__(self):
        """Initialize the video synthesizer."""
        # Create necessary directories
        os.makedirs(MODELS_BASE_DIR, exist_ok=True)
        os.makedirs(TEMP_DIR, exist_ok=True)

        # Initialize task queue and worker threads
        self.task_queue = queue.Queue()
        self.worker_threads = []
        self.max_workers = 3  # Maximum number of concurrent synthesis tasks
        self.start_worker_threads()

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
                task_id, audio_path, model_id, callback_url = self.task_queue.get()
                self.process_synthesis_task(task_id, audio_path, model_id, callback_url)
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
                logger.error(f"Failed to download audio, status code: {response.status_code}")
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
                logger.error(f"Failed to synthesize video, return code: {result.returncode}")
                return False
        except Exception as e:
            logger.error(f"Error synthesizing video: {str(e)}")
            return False

    def upload_to_oss(self, local_file_path: str, task_id: str, is_video: bool = True) -> Tuple[bool, Optional[str]]:
        """
        Upload a file to Aliyun OSS.

        Args:
            local_file_path: Path to the local file
            task_id: Task ID to use in the file name
            is_video: Whether the file is a video (True) or image (False)

        Returns:
            Tuple of (success, url)
        """
        try:
            if is_video:
                # For videos, use the video upload method
                success, url = oss_manager.upload_video(local_file_path, task_id)
                return success, url
            else:
                # For images, use the existing upload_file method
                success, url = oss_manager.upload_file(local_file_path, task_id)
                return success, url
        except Exception as e:
            logger.error(f"Error uploading file to OSS: {str(e)}")
            return False, None

    async def queue_synthesis_task(self, task_id: str, audio_url: str, model_id: str, callback_url: Optional[str] = None) -> None:
        """
        Queue a video synthesis task.

        Args:
            task_id: Task ID
            audio_url: URL of the audio to process
            model_id: Model ID for the reference video
            callback_url: Optional callback URL
        """
        # Create task directory
        task_dir = os.path.join(TEMP_DIR, task_id)
        os.makedirs(task_dir, exist_ok=True)

        # Update task status to processing
        task_manager.update_task(
            task_id,
            status='processing',
            model_id=model_id
        )

        try:
            # Download audio
            audio_path = os.path.join(task_dir, "audio.wav")
            download_success = await self.download_audio(audio_url, audio_path)

            if not download_success:
                logger.error(f"Failed to download audio for task {task_id}")
                task_manager.mark_task_failed(task_id, "音频下载失败")
                return

            # Add task to queue for processing
            self.task_queue.put((task_id, audio_path, model_id, callback_url))

        except Exception as e:
            logger.error(f"Error queueing task {task_id}: {str(e)}")
            task_manager.mark_task_failed(task_id, f"处理失败: {str(e)}")

    def process_synthesis_task(self, task_id: str, audio_path: str, model_id: str, callback_url: Optional[str] = None) -> None:
        """
        Process a video synthesis task.

        Args:
            task_id: Task ID
            audio_path: Path to the downloaded audio file
            model_id: Model ID for the reference video
            callback_url: Optional callback URL
        """
        task_dir = os.path.join(TEMP_DIR, task_id)

        try:
            # Check if model exists
            model_dir = os.path.join(MODELS_BASE_DIR, model_id)
            model_video_path = os.path.join(model_dir, "source.mp4")

            if not os.path.exists(model_video_path):
                logger.error(f"Model video not found for model ID {model_id}")
                task_manager.update_task(
                    task_id,
                    status='failed',
                    code=300,
                    title='模型id不存在',
                    msg='模型id不存在',
                    time=str(int(time.time()))
                )
                return

            # Synthesize video
            output_video_path = os.path.join(task_dir, f"{task_id}_result.mp4")
            synthesis_success = self.synthesize_video(audio_path, model_video_path, output_video_path)

            if not synthesis_success:
                logger.error(f"Failed to synthesize video for task {task_id}")
                task_manager.mark_task_failed(task_id, "视频合成失败")
                return

            # Extract a random frame for thumbnail
            thumbnail_path = os.path.join(task_dir, f"{task_id}_thumbnail.jpg")
            extract_success = self.extract_video_frame(output_video_path, thumbnail_path)

            if not extract_success:
                logger.error(f"Failed to extract thumbnail for task {task_id}")
                # Continue anyway, this is not critical

            # Upload video to OSS
            video_upload_success, video_url = self.upload_to_oss(output_video_path, task_id, is_video=True)

            if not video_upload_success or not video_url:
                logger.error(f"Failed to upload video to OSS for task {task_id}")
                task_manager.mark_task_failed(task_id, "视频上传失败")
                return

            # Upload thumbnail to OSS
            img_url = None
            if os.path.exists(thumbnail_path):
                thumbnail_upload_success, img_url = self.upload_to_oss(thumbnail_path, task_id, is_video=False)

                if not thumbnail_upload_success:
                    logger.warning(f"Failed to upload thumbnail to OSS for task {task_id}")
                    # Continue anyway, this is not critical

            # Mark task as completed
            current_time = int(time.time())
            task_manager.update_task(
                task_id,
                status='completed',
                code=200,
                title='合成完成',
                msg='ok',
                time=str(current_time),
                oss_url=video_url,
                img_url=img_url,
                jg='yes'
            )

            # Call callback URL if provided
            if callback_url:
                self.call_callback(task_id, callback_url)

            logger.info(f"Successfully processed synthesis task {task_id}")
        except Exception as e:
            logger.error(f"Error processing synthesis task {task_id}: {str(e)}")
            task_manager.mark_task_failed(task_id, f"处理失败: {str(e)}")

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
            task_data = task_manager.get_task(task_id)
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
                "jg": task_data.get("jg", "yes")
            }

            # Send POST request to callback URL
            response = requests.post(callback_url, json=callback_data, timeout=30)

            if response.status_code == 200:
                logger.info(f"Successfully called callback URL for task {task_id}")
                return True
            else:
                logger.error(f"Failed to call callback URL, status code: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f"Error calling callback URL for task {task_id}: {str(e)}")
            return False

# Create a singleton instance
video_synthesizer = VideoSynthesizer()
