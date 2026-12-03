# 本地口播内容提取

`scripts/transcribe_media.py` 使用 faster-whisper，首次需要下载模型，音视频不上传。Python 环境需安装 `faster-whisper`。可将依赖装入项目的 `.runtime/speech` 并设置 `PYTHONPATH`，模型存到 `.runtime/models`。不得把本机绝对路径写入通用技能。

```text
python scripts/transcribe_media.py 现场.mp4 --out 任务/转录/现场 --model base --model-cache .runtime/models --vocabulary "汪老师，心享家，橘子，AI。"
```

生成带词级时间和置信度的 `transcript.json`、带时间的文字稿、SRT 和识别用 WAV。已有转录时使用新目录以保留记录。`base` 适合短素材快速浏览；识别困难时使用 `small` 或更好的可用模型复核。

文字稿是机器识别证据，不是已经核实的逐字稿。专有名词优先对照画面和用户提供的背景，低置信度词、语句起落和选中内容应复核；无法确认时不要加入原话字幕。不要为了让句子更有吸引力而替换成原声没有说过的句子。

字幕使用转录词级时间映射到成片时间。可移除语气词、明显重复和无意义停顿，保留原意。编辑标题可概括，但必须与逐字字幕区分。

参考实现：https://github.com/SYSTRAN/faster-whisper
