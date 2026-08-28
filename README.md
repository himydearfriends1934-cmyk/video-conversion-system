# 视频升码工具

一个面向 Linux 的视频超分 GUI 原型，也可以在 Windows 上开发和测试。

当前版本包含：

- 多视频加入任务列表
- 目标分辨率设置，默认 1080p
- FFmpeg 测试缩放后端，用来验证完整任务链路
- Real-ESRGAN ncnn Vulkan 后端接口
- 单任务队列、进度、日志、停止任务
- 音频复制和输出文件管理
- 预留 AI 补帧接口，当前不启用补帧模型

## 运行

Windows PowerShell：

```powershell
python -m video_upscaler
```

如果还没有安装当前项目：

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m video_upscaler
```

Linux：

```bash
PYTHONPATH=src python3 -m video_upscaler
```

程序依赖系统中的 `ffmpeg` 和 `ffprobe`。如果要使用 AI 超分，需要额外准备
`realesrgan-ncnn-vulkan`，并在界面中填写它的可执行文件路径。

## 当前推荐配置

开发验证阶段建议：

- 输入：720p
- 输出：1080p
- 一次运行一个任务
- 补帧：关闭
- P600：从 `tile=128` 开始，显存不足时降低到 `64`

## 项目结构

```text
src/video_upscaler/
  backends.py   可插拔处理后端，含 FFmpeg 和 Real-ESRGAN
  config.py     本地配置
  jobs.py       任务队列和后台线程
  media.py      ffprobe 媒体信息读取
  ui.py         Tk GUI
```

