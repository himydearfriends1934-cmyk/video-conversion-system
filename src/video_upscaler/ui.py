from __future__ import annotations

import os
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .config import AppConfig
from .jobs import JobManager, JobState, VideoJob, default_output_path


VIDEO_TYPES = [
    ("视频文件", "*.mp4 *.mkv *.mov *.avi *.webm *.ts *.m4v"),
    ("所有文件", "*.*"),
]


class VideoUpscalerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Video Forge · Linux 视频升码工具")
        self.geometry("1120x720")
        self.minsize(920, 600)
        self.configure(bg="#eef1f4")
        self.config_data = AppConfig.load()
        self.manager = JobManager(
            self.config_data,
            on_update=lambda job: self.after(0, self._render_job, job),
            on_log=lambda job, text: self.after(0, self._append_log, job, text),
        )
        self._setup_style()
        self._build_ui()

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10))
        style.configure("TFrame", background="#eef1f4")
        style.configure("Panel.TFrame", background="#ffffff")
        style.configure("Title.TLabel", background="#eef1f4", foreground="#102a43", font=("Segoe UI", 22, "bold"))
        style.configure("Subtitle.TLabel", background="#eef1f4", foreground="#627d98", font=("Segoe UI", 10))
        style.configure("Section.TLabel", background="#ffffff", foreground="#102a43", font=("Segoe UI", 11, "bold"))
        style.configure("TButton", padding=(12, 8))
        style.configure("Accent.TButton", background="#0f766e", foreground="#ffffff", padding=(14, 9))
        style.map("Accent.TButton", background=[("active", "#115e59")])
        style.configure("Treeview", rowheight=32, background="#ffffff", fieldbackground="#ffffff")
        style.configure("Treeview.Heading", background="#d9e2ec", foreground="#243b53", font=("Segoe UI", 9, "bold"))
        style.configure("TNotebook", background="#ffffff")
        style.configure("TNotebook.Tab", padding=(14, 8))

    def _build_ui(self) -> None:
        header = ttk.Frame(self)
        header.pack(fill="x", padx=24, pady=(20, 10))
        ttk.Label(header, text="Video Forge", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="720p → 1080p 视频增强工作台 · AI 超分可插拔，补帧接口已预留",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        left = ttk.Frame(body, style="Panel.TFrame", padding=18)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.rowconfigure(2, weight=1)
        left.columnconfigure(0, weight=1)
        ttk.Label(left, text="待处理视频", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        tools = ttk.Frame(left, style="Panel.TFrame")
        tools.grid(row=1, column=0, sticky="ew", pady=(10, 10))
        ttk.Button(tools, text="＋ 添加视频", command=self._add_videos).pack(side="left")
        ttk.Button(tools, text="移除选中", command=self._remove_selected).pack(side="left", padx=8)
        ttk.Button(tools, text="清空列表", command=self._clear_jobs).pack(side="left")

        tree_frame = ttk.Frame(left, style="Panel.TFrame")
        tree_frame.grid(row=2, column=0, sticky="nsew")
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)
        columns = ("name", "output", "status", "progress")
        self.job_tree = ttk.Treeview(tree_frame, columns=columns, show="headings", selectmode="extended")
        headings = {"name": "文件", "output": "输出", "status": "状态", "progress": "进度"}
        widths = {"name": 250, "output": 220, "status": 100, "progress": 90}
        for column in columns:
            self.job_tree.heading(column, text=headings[column])
            self.job_tree.column(column, width=widths[column], anchor="w")
        scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.job_tree.yview)
        self.job_tree.configure(yscrollcommand=scroll.set)
        self.job_tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

        right = ttk.Frame(body, style="Panel.TFrame", padding=18)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(1, weight=1)
        ttk.Label(right, text="处理设置", style="Section.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        default_engine = (
            "AI 超分 (Real-ESRGAN)"
            if self.config_data.realesrgan_path
            else "FFmpeg 测试缩放"
        )
        self.engine_var = tk.StringVar(value=default_engine)
        self.model_var = tk.StringVar(value="realesrgan-x4plus")
        self.width_var = tk.StringVar(value="1920")
        self.height_var = tk.StringVar(value="1080")
        self.tile_var = tk.StringVar(value=str(self.config_data.tile_size))
        self.output_var = tk.StringVar(value=self.config_data.output_dir)
        self.realesrgan_var = tk.StringVar(value=self.config_data.realesrgan_path)
        self.ffmpeg_var = tk.StringVar(value=self.config_data.ffmpeg_path)
        self.ffprobe_var = tk.StringVar(value=self.config_data.ffprobe_path)
        self._setting_row(right, 1, "处理引擎", ttk.Combobox(right, textvariable=self.engine_var, state="readonly", values=[
            "AI 超分 (Real-ESRGAN)",
            "FFmpeg 测试缩放",
        ]))
        self._setting_row(right, 2, "模型", ttk.Entry(right, textvariable=self.model_var))
        resolution = ttk.Frame(right, style="Panel.TFrame")
        ttk.Entry(resolution, textvariable=self.width_var, width=8).pack(side="left")
        ttk.Label(resolution, text=" × ").pack(side="left")
        ttk.Entry(resolution, textvariable=self.height_var, width=8).pack(side="left")
        self._setting_row(right, 3, "目标分辨率", resolution)
        self._setting_row(right, 4, "Tile 分块", ttk.Entry(right, textvariable=self.tile_var))
        output_row = ttk.Frame(right, style="Panel.TFrame")
        ttk.Entry(output_row, textvariable=self.output_var).pack(side="left", fill="x", expand=True)
        ttk.Button(output_row, text="选择", command=self._choose_output).pack(side="left", padx=(8, 0))
        self._setting_row(right, 5, "输出目录", output_row)

        sep = ttk.Separator(right, orient="horizontal")
        sep.grid(row=6, column=0, columnspan=2, sticky="ew", pady=18)
        ttk.Label(right, text="引擎路径", style="Section.TLabel").grid(row=7, column=0, columnspan=2, sticky="w")
        self._setting_row(right, 8, "FFmpeg", ttk.Entry(right, textvariable=self.ffmpeg_var))
        self._setting_row(right, 9, "FFprobe", ttk.Entry(right, textvariable=self.ffprobe_var))
        esrgan_row = ttk.Frame(right, style="Panel.TFrame")
        ttk.Entry(esrgan_row, textvariable=self.realesrgan_var).pack(side="left", fill="x", expand=True)
        ttk.Button(esrgan_row, text="选择", command=self._choose_realesrgan).pack(side="left", padx=(8, 0))
        self._setting_row(right, 10, "Real-ESRGAN", esrgan_row)
        ttk.Label(
            right,
            text="补帧：接口已预留，当前版本默认关闭\nP600 建议 Tile 先使用 128，显存不足时改为 64",
            foreground="#627d98",
            justify="left",
        ).grid(row=11, column=0, columnspan=2, sticky="w", pady=(15, 0))

        action = ttk.Frame(self, style="Panel.TFrame", padding=(24, 12))
        action.pack(fill="x", padx=24, pady=(0, 10))
        self.start_button = ttk.Button(action, text="▶ 开始处理队列", style="Accent.TButton", command=self._start)
        self.start_button.pack(side="left")
        ttk.Button(action, text="■ 停止当前任务", command=self._stop).pack(side="left", padx=10)
        self.status_var = tk.StringVar(value="等待添加视频")
        ttk.Label(action, textvariable=self.status_var, foreground="#486581").pack(side="left", padx=12)

        log_panel = ttk.Frame(self, style="Panel.TFrame", padding=(24, 0, 24, 16))
        log_panel.pack(fill="both", expand=False, padx=24, pady=(0, 20))
        ttk.Label(log_panel, text="运行日志", style="Section.TLabel").pack(anchor="w", pady=(0, 6))
        self.log_text = tk.Text(log_panel, height=7, bg="#102a43", fg="#d9e2ec", insertbackground="#ffffff", relief="flat")
        self.log_text.pack(fill="both", expand=True)
        self.log_text.configure(state="disabled")

    def _setting_row(self, parent: ttk.Frame, row: int, label: str, widget: tk.Widget) -> None:
        ttk.Label(parent, text=label, background="#ffffff", foreground="#486581").grid(
            row=row, column=0, sticky="w", padx=(0, 12), pady=6
        )
        widget.grid(row=row, column=1, sticky="ew", pady=6)

    def _add_videos(self) -> None:
        paths = filedialog.askopenfilenames(title="选择视频", filetypes=VIDEO_TYPES)
        for path in paths:
            if any(job.input_path == path for job in self.manager.jobs):
                continue
            try:
                width = int(self.width_var.get())
                height = int(self.height_var.get())
            except ValueError:
                messagebox.showerror("设置错误", "目标分辨率必须是数字。")
                return
            output = default_output_path(path, self.output_var.get(), width, height)
            self.manager.add(
                VideoJob(
                    input_path=path,
                    output_path=output,
                    target_width=width,
                    target_height=height,
                    engine=self.engine_var.get(),
                    model=self.model_var.get().strip(),
                    tile_size=self._tile_size(),
                )
            )
        self._update_status()

    def _remove_selected(self) -> None:
        selected = set(self.job_tree.selection())
        self.manager.jobs[:] = [job for job in self.manager.jobs if str(job.id) not in selected]
        for item in selected:
            self.job_tree.delete(item)
        self._update_status()

    def _clear_jobs(self) -> None:
        if self.manager._worker and self.manager._worker.is_alive():
            messagebox.showinfo("任务运行中", "请先停止当前任务，再清空列表。")
            return
        self.manager.jobs.clear()
        for item in self.job_tree.get_children():
            self.job_tree.delete(item)
        self._update_status()

    def _choose_output(self) -> None:
        folder = filedialog.askdirectory(title="选择输出目录")
        if folder:
            self.output_var.set(folder)
            self._refresh_output_paths()

    def _choose_realesrgan(self) -> None:
        path = filedialog.askopenfilename(title="选择 realesrgan-ncnn-vulkan")
        if path:
            self.realesrgan_var.set(path)

    def _refresh_output_paths(self) -> None:
        for job in self.manager.jobs:
            job.output_path = default_output_path(
                job.input_path,
                self.output_var.get(),
                job.target_width,
                job.target_height,
            )
            self._render_job(job)

    def _start(self) -> None:
        if not self.manager.jobs:
            messagebox.showinfo("没有任务", "请先添加至少一个视频。")
            return
        self._save_config()
        self.manager.start()
        self.status_var.set("队列已启动")

    def _stop(self) -> None:
        self.manager.stop()
        self.status_var.set("正在停止当前任务...")

    def _save_config(self) -> None:
        self.config_data.ffmpeg_path = self.ffmpeg_var.get().strip() or "ffmpeg"
        self.config_data.ffprobe_path = self.ffprobe_var.get().strip() or "ffprobe"
        self.config_data.realesrgan_path = self.realesrgan_var.get().strip()
        self.config_data.output_dir = self.output_var.get().strip()
        self.config_data.tile_size = self._tile_size()
        self.config_data.save()
        self.manager.config = self.config_data

    def _tile_size(self) -> int:
        try:
            return max(32, int(self.tile_var.get()))
        except ValueError:
            return 128

    def _render_job(self, job: VideoJob) -> None:
        item_id = str(job.id)
        values = (
            Path(job.input_path).name,
            Path(job.output_path).name,
            job.state.value,
            f"{job.progress * 100:.1f}%",
        )
        if self.job_tree.exists(item_id):
            self.job_tree.item(item_id, values=values)
        else:
            self.job_tree.insert("", "end", iid=item_id, values=values)
        self._update_status()

    def _append_log(self, job: VideoJob, text: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{Path(job.input_path).name}] {text}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _update_status(self) -> None:
        total = len(self.manager.jobs)
        done = sum(job.state == JobState.DONE for job in self.manager.jobs)
        running = next((job for job in self.manager.jobs if job.state == JobState.RUNNING), None)
        if running:
            self.status_var.set(f"正在处理：{Path(running.input_path).name} · {running.progress * 100:.1f}%")
        elif total:
            self.status_var.set(f"任务 {done}/{total} 已完成")
        else:
            self.status_var.set("等待添加视频")


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    VideoUpscalerApp().mainloop()
