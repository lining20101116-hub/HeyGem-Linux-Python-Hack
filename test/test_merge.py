from process_video import merge_digital_with_material
merge_digital_with_material(
    digital_video="example/digital_video.mp4",
    material_video="example/material_video.mp4",
    output_video="result1.mp4",
    subtitles="subtitles.srt",
    material_percent=0.4,
    highlight_color=[ "#F3DF07"]  
)
# merge_digital_with_material(
#     digital_video="example/digital_video.mp4",
#     material_video="example/material_video.mp4",
#     output_video="output.mp4",
#     subtitles="subtitles.srt",
#     highlight_color="yellow",  # 可选
#     material_percent=0.35,     # 可选
# )



# # 基本用法
# merge_digital_with_material(
#     digital_video="example/digital_video.mp4",
#     material_video="example/material_video.mp4",
#     output_video="output.mp4",
#     subtitles="subtitles.srt"
# )

# # 高级配置
# merge_digital_with_material(
#     digital_video="digital.mp4",
#     material_video="material.mp4",
#     output_video="result.mp4",
#     subtitles="captions.srt",
#     highlight_color="yellow",  # 单个高亮颜色
#     material_percent=0.35,     # 素材占比35%
#     target_resolution=(720, 1280),
#     target_fps=30,
#     font_path="fonts/custom.ttf",
#     min_segment_duration=3.0,
#     max_segment_duration=10.0,
#     log_level="DEBUG"
# )

# # 使用多个高亮颜色
# merge_digital_with_material(
#     digital_video="digital.mp4",
#     material_video="material.mp4",
#     output_video="result.mp4",
#     highlight_color=["#FF0000", "#00FF00", "#0000FF"]  # 红绿蓝三种高亮颜色
# )