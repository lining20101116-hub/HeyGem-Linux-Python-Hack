"""
网感效果处理器 - 统一入口

整合:
1. 视频预处理 (video_preprocessor.py)
2. 开拍API处理 (kaipai_workflow.py)
3. 本地网感效果 (local_wanggan_effects.py)
4. 智能路由 (wanggan_smart_router.py)

提供简单统一的接口供分组混剪使用
"""

import os
import time
import shutil
from typing import Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session

try:
    from y_utils.logger import logger
except ImportError:
    from simple_logger import logger

# 导入各模块
from video_preprocessor import VideoPreprocessor, preprocess_video_for_kaipai
from local_wanggan_effects import render_local_wanggan, get_local_renderer, PRESET_EFFECTS
from wanggan_smart_router import (
    WangganSmartRouter, get_smart_router, RoutingStrategy,
    get_health_report, set_routing_strategy
)
from audio_tail_trimmer import trim_tail_silence, AudioTailTrimmer


class WangganProcessor:
    """网感效果统一处理器"""

    def __init__(self, db: Session = None, strategy: str = "kaipai_first"):
        """
        初始化处理器

        Args:
            db: 数据库会话（用于开拍API）
            strategy: 路由策略
                - kaipai_first: 开拍优先，失败降级本地
                - local_first: 本地优先
                - smart: 智能选择
                - kaipai_only: 仅开拍
                - local_only: 仅本地
        """
        self.db = db
        self.router = get_smart_router()
        self.preprocessor = VideoPreprocessor()

        # 设置策略
        try:
            self.router.set_strategy(RoutingStrategy(strategy))
        except ValueError:
            logger.warning(f"无效策略 {strategy}，使用默认 kaipai_first")
            self.router.set_strategy(RoutingStrategy.KAIPAI_FIRST)

    def _kaipai_processor(self, video_path: str, output_path: str,
                          grouped_mix_uuid: str = None,
                          recipe_id: str = None,
                          fallback_text: str = None,
                          **kwargs) -> Tuple[bool, str]:
        """
        开拍API处理函数

        Returns:
            (success, message)
        """
        try:
            # 1. 视频预处理
            logger.info(f"[开拍] 开始预处理视频: {video_path}")
            preprocess_success, processed_path, preprocess_msg = preprocess_video_for_kaipai(video_path)

            if not preprocess_success:
                logger.warning(f"[开拍] 预处理失败: {preprocess_msg}，继续使用原视频")
                processed_path = video_path

            # 2. 调用开拍工作流
            from test_kaipai_workflow import KaipaiWorkflowTest

            workflow = KaipaiWorkflowTest(
                video_path=processed_path,
                recipe_id=int(recipe_id) if recipe_id else 1,
                output_filename=os.path.splitext(os.path.basename(output_path))[0],
                fallback_text=fallback_text
            )

            success = workflow.run()

            if success:
                generated_path = workflow.get_output_path()
                if generated_path and os.path.exists(generated_path):
                    # 移动到目标位置
                    os.makedirs(os.path.dirname(output_path), exist_ok=True)
                    if generated_path != output_path:
                        shutil.move(generated_path, output_path)
                    return True, "开拍处理成功"
                else:
                    return False, "开拍输出文件未生成"
            else:
                return False, "开拍处理返回失败"

        except Exception as e:
            logger.error(f"[开拍] 处理异常: {e}")
            return False, str(e)

    def _local_processor(self, video_path: str, output_path: str,
                         title_text: str = None,
                         effect_ids: list = None,
                         **kwargs) -> Tuple[bool, str]:
        """
        本地渲染处理函数

        Returns:
            (success, message)
        """
        try:
            logger.info(f"[本地] 开始本地渲染: {video_path}")
            success, message = render_local_wanggan(
                video_path=video_path,
                output_path=output_path,
                title_text=title_text,
                effect_ids=effect_ids
            )
            return success, message

        except Exception as e:
            logger.error(f"[本地] 处理异常: {e}")
            return False, str(e)

    def process(self, video_path: str, output_path: str,
                grouped_mix_uuid: str = None,
                recipe_id: str = None,
                title_text: str = None,
                effect_ids: list = None) -> Tuple[bool, str, str]:
        """
        处理视频 - 统一入口

        Args:
            video_path: 输入视频路径
            output_path: 输出视频路径
            grouped_mix_uuid: 分组混剪UUID（用于开拍任务记录）
            recipe_id: 开拍配方ID
            title_text: 标题文字（用于本地渲染或开拍备用文本）
            effect_ids: 本地效果ID列表

        Returns:
            (success, output_path, message)
        """
        logger.info("=" * 60)
        logger.info("网感效果处理开始")
        logger.info(f"  输入: {video_path}")
        logger.info(f"  输出: {output_path}")
        logger.info(f"  策略: {self.router.strategy.value}")
        logger.info("=" * 60)

        start_time = time.time()

        # 使用智能路由处理
        success, final_path, message = self.router.process_video(
            video_path=video_path,
            output_path=output_path,
            title_text=title_text,
            kaipai_processor=lambda vp, op, **kw: self._kaipai_processor(
                vp, op,
                grouped_mix_uuid=grouped_mix_uuid,
                recipe_id=recipe_id,
                fallback_text=title_text,
                **kw
            ),
            local_processor=lambda vp, op, tt, **kw: self._local_processor(
                vp, op, tt,
                effect_ids=effect_ids,
                **kw
            )
        )

        # 后处理：自动裁剪末尾静音
        if success and final_path and os.path.exists(final_path):
            try:
                logger.info("[后处理] 检测并裁剪末尾静音...")
                trim_result = trim_tail_silence(final_path, method="auto")

                if trim_result.success and trim_result.removed_duration > 0:
                    logger.info(f"[后处理] 成功裁剪末尾静音: {trim_result.removed_duration:.2f}s")
                    message += f" | 已裁剪末尾静音 {trim_result.removed_duration:.2f}s"
                elif trim_result.success:
                    logger.info("[后处理] 未检测到需要裁剪的末尾静音")
                else:
                    logger.warning(f"[后处理] 末尾静音裁剪失败: {trim_result.message}")
            except Exception as e:
                logger.warning(f"[后处理] 末尾静音处理异常: {e}")
                # 不影响主流程，继续返回成功

        elapsed = time.time() - start_time

        logger.info("=" * 60)
        logger.info(f"网感效果处理{'成功' if success else '失败'}")
        logger.info(f"  耗时: {elapsed:.2f}秒")
        logger.info(f"  结果: {message}")
        if success:
            logger.info(f"  输出: {final_path}")
        logger.info("=" * 60)

        return success, final_path or output_path, message

    def get_health_status(self) -> Dict[str, Any]:
        """获取健康状态"""
        return self.router.get_health_report()


def process_wanggan_effect(video_path: str, output_path: str,
                           db: Session = None,
                           grouped_mix_uuid: str = None,
                           recipe_id: str = None,
                           title_text: str = None,
                           strategy: str = "kaipai_first") -> Tuple[bool, str, str]:
    """
    处理网感效果 - 便捷函数

    Args:
        video_path: 输入视频路径
        output_path: 输出视频路径
        db: 数据库会话
        grouped_mix_uuid: 分组混剪UUID
        recipe_id: 开拍配方ID
        title_text: 标题文字
        strategy: 路由策略

    Returns:
        (success, output_path, message)
    """
    processor = WangganProcessor(db=db, strategy=strategy)
    return processor.process(
        video_path=video_path,
        output_path=output_path,
        grouped_mix_uuid=grouped_mix_uuid,
        recipe_id=recipe_id,
        title_text=title_text
    )


def get_wanggan_health() -> Dict[str, Any]:
    """获取网感处理健康状态"""
    return get_health_report()


def set_wanggan_strategy(strategy: str):
    """设置网感处理策略"""
    set_routing_strategy(strategy)


# 导出可用的本地效果列表
def get_available_local_effects() -> Dict[str, Any]:
    """获取可用的本地效果列表"""
    return {
        effect_id: {
            "name": effect.name,
            "category": effect.category,
            "description": effect.description
        }
        for effect_id, effect in PRESET_EFFECTS.items()
    }


if __name__ == '__main__':
    import sys
    import logging

    logging.basicConfig(level=logging.INFO)

    print("网感效果处理器")
    print("=" * 60)
    print("可用的本地效果:")
    for effect_id, info in get_available_local_effects().items():
        print(f"  [{info['category']}] {effect_id}: {info['name']}")

    print("\n健康状态:")
    import json
    print(json.dumps(get_wanggan_health(), indent=2, default=str))

    if len(sys.argv) > 2:
        video_path = sys.argv[1]
        output_path = sys.argv[2]
        strategy = sys.argv[3] if len(sys.argv) > 3 else "local_only"
        title = sys.argv[4] if len(sys.argv) > 4 else "测试标题"

        print(f"\n处理视频: {video_path}")
        print(f"策略: {strategy}")

        success, out_path, msg = process_wanggan_effect(
            video_path=video_path,
            output_path=output_path,
            title_text=title,
            strategy=strategy
        )

        print(f"\n结果: {'成功' if success else '失败'}")
        print(f"输出: {out_path}")
        print(f"消息: {msg}")
