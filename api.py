import asyncio
import configparser
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Union, Any

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# Import our custom modules
from task_manager import task_manager
from video_processor import video_processor
from oss_utils import oss_manager

# Read configuration
config = configparser.ConfigParser()
config.read('config/config.ini')

# API key from config
API_KEY = config.get('API', 'suan_key_token')

# Server settings
HOST = "0.0.0.0"
PORT = 8000
WORKERS = 4

# Processing settings
MAX_CONCURRENT_TASKS = 3
TIMEOUT = 300

# Create semaphore for limiting concurrent tasks
task_semaphore = asyncio.Semaphore(MAX_CONCURRENT_TASKS)

app = FastAPI(title="Digital Human API", version="1.0.0")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Models for request and response
class TrainRequest(BaseModel):
    task_id: Optional[str] = Field(None, description="Optional task ID, if not provided, a UUID will be generated")
    video_url: str = Field(..., description="URL of the video to train on")
    callbackUrl: Optional[str] = Field(None, description="Callback URL for when training is complete")

class GenerateRequest(BaseModel):
    task_id: Optional[str] = Field(None, description="Optional task ID, if not provided, a UUID will be generated")
    source_id: str = Field(..., description="ID of the trained model to use")
    text: str = Field(..., description="Text to be spoken by the digital human")
    callbackUrl: Optional[str] = Field(None, description="Callback URL for when generation is complete")

class StandardResponse(BaseModel):
    code: int = Field(..., description="Status code")
    msg: str = Field(..., description="Status message")
    time: str = Field(..., description="Timestamp")
    task_id: str = Field(..., description="ID of the created task")

class TrainStatusResponse(BaseModel):
    code: int = Field(..., description="Status code")
    title: str = Field(..., description="Status title")
    msg: str = Field(..., description="Status message")
    time: str = Field(..., description="Timestamp")
    model_id: str = Field(..., description="Model ID")
    jg: Optional[str] = Field(None, description="Result code")
    img: Optional[str] = Field(None, description="Image URL")
    oss_url: Optional[str] = Field(None, description="OSS URL")
    img_url: Optional[str] = Field(None, description="Image URL (alternative)")

# Authentication dependency
async def verify_api_key(request: Request):
    api_key = request.headers.get("suan-key-token")
    if api_key != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )
    return api_key

# Health check endpoint
@app.get("/health", dependencies=[Depends(verify_api_key)])
async def health_check():
    current_time = int(time.time())
    return {
        "code": 200,
        "msg": "ok",
        "time": str(current_time)
    }

# Train endpoint
@app.post("/train", response_model=StandardResponse, dependencies=[Depends(verify_api_key)])
async def train(request: TrainRequest):
    # Use provided task_id or generate a new one
    task_id = request.task_id if request.task_id else str(uuid.uuid4())
    current_time = int(time.time())

    # Add task to task manager
    task_data = task_manager.add_task(
        task_id=task_id,
        video_url=request.video_url,
        callback_url=request.callbackUrl
    )

    # Start processing task in background
    asyncio.create_task(
        video_processor.process_task(
            task_id=task_id,
            video_url=request.video_url,
            callback_url=request.callbackUrl
        )
    )

    # Return response in the required format
    return {
        "code": 200,
        "msg": "ok",
        "time": str(current_time),
        "task_id": task_id
    }

# Get train status endpoint
@app.get("/get_train", response_model=TrainStatusResponse, dependencies=[Depends(verify_api_key)])
async def get_train_status(task_id: str):
    # Get task from task manager
    task_data = task_manager.get_task(task_id)

    if not task_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Train task with ID {task_id} not found"
        )

    # Get status code from task data
    status_code = task_data.get("code", 302)

    # Return response based on status
    return {
        "code": status_code,
        "title": task_data.get("title", "训练中"),
        "msg": task_data.get("msg", "waiting"),
        "time": task_data.get("time", str(int(time.time()))),
        "model_id": task_data.get("model_id", task_id),
        "jg": task_data.get("jg"),
        "img": task_data.get("img"),
        "oss_url": task_data.get("oss_url"),
        "img_url": task_data.get("img_url")
    }

# Generate endpoint (mock implementation)
@app.post("/generated", response_model=StandardResponse, dependencies=[Depends(verify_api_key)])
async def generate(request: GenerateRequest):
    # Use provided task_id or generate a new one
    task_id = request.task_id if request.task_id else str(uuid.uuid4())
    current_time = int(time.time())

    # Return response in the required format
    return {
        "code": 200,
        "msg": "ok",
        "time": str(current_time),
        "task_id": task_id
    }

# Get generation status endpoint (mock implementation)
@app.get("/get_result", response_model=TrainStatusResponse, dependencies=[Depends(verify_api_key)])
async def get_generation_status(task_id: str):
    current_time = int(time.time())

    # Return mock response
    return {
        "code": 302,
        "title": "处理中",
        "msg": "waiting",
        "time": str(current_time),
        "model_id": task_id,
        "jg": None,
        "img": None,
        "oss_url": None,
        "img_url": None
    }

# 404 Not Found handler
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    current_time = int(time.time())
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.status_code,
            "msg": exc.detail,
            "time": str(current_time)
        },
    )

# General error handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    current_time = int(time.time())
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "code": 500,
            "msg": str(exc),
            "time": str(current_time)
        },
    )

if __name__ == "__main__":
    # Create necessary directories
    os.makedirs("tasks_data", exist_ok=True)
    os.makedirs("models", exist_ok=True)

    # Start the API server
    uvicorn.run(
        "api:app",
        host=HOST,
        port=PORT,
        workers=WORKERS,
    )
