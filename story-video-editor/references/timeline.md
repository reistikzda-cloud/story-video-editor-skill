# 剪辑清单与本地执行

`timeline.json` 使用 UTF-8。素材路径相对于该 JSON 所在目录，或使用本机绝对路径。所有时间单位为秒。

```json
{
  "version": 1,
  "name": "活动回顾",
  "output": {"width": 1920, "height": 1080, "fps": 25, "fit": "contain"},
  "music": {"path": "../../音乐/背景音乐.mp3", "volume": 0.18},
  "narration": {"path": "../../配音/讲解.wav", "volume": 1.0},
  "segments": [
    {
      "source": "../../素材/现场.mp4",
      "start": 3.0,
      "duration": 5.0,
      "text": "相聚在这里，一起开始新的探索。",
      "source_volume": 0,
      "reason": "已查看 3—8 秒的现场画面，匹配开场相聚。"
    },
    {
      "source": "../../素材/合影.jpg",
      "start": 0,
      "duration": 4.0,
      "text": "把今天的收获，带进明天的行动。",
      "reason": "合影适合作为收尾。"
    }
  ]
}
```

示例中的文件必须替换为真实素材；无音乐或配音时删除相应键。镜头支持视频或静态图片，不会自动拉伸视频到超过源文件长度。图片的 start 必须为 0。保留原声时设置 `source_volume` 为 1，静音为 0。

`contain` 保留画面并补边；`cover` 居中裁切填满。横屏推荐 1920×1080，竖屏 1080×1920；试剪可以用 1280×720 或 720×1280。没有强制竖屏要求时，原片重要内容横向分布则优先横屏。

字幕 `text` 绑定当前镜头，长字幕自动拆成连续的短条。口播应先转录，再用顶层 captions 数组设置成片中的精确时间，例如 [{"start":0.2,"end":2.1,"text":"一句实际原话"}]；提供 captions 时取代镜头 text。caption_style 可设置 font_size 和 position（bottom 或 card）。不要把配音截短以掩盖时间不匹配。

音乐循环到片尾并淡入淡出，配音短于视频会补静音，长于视频会拒绝渲染。混音使用 FFmpeg 的 amix、音量和限幅处理，参见 https://ffmpeg.org/ffmpeg-filters.html#amix 。工程对本机 2019 版 FFmpeg 兼容，不依赖新版才有的 normalize 参数。

命令（用实际 Python 路径替代 python）：

```text
python scripts/video_agent.py doctor
python scripts/video_agent.py inspect "素材目录或文件" --out "任务/素材索引"
python scripts/video_agent.py validate "任务/试剪/timeline.json"
python scripts/video_agent.py render "任务/试剪/timeline.json" --out "输出"
```

`render` 生成唯一目录，含成片.mp4、封面.jpg、字幕.srt、剪辑清单.csv、timeline.json、检查说明.txt、检查报告.json、三张预览图和 work 中间文件。成功后可按用户需要另行清理中间文件；不要自动清理用户素材。

若原片已有字幕，镜头 text 可留空；需要补充标题时先确认预览不冲突。当前渲染器使用干净切换，不提供复杂特效、独立语义模型、自动配音或平台发布；本地语音识别使用单独的 transcribe_media.py。音乐节拍参考由 analyze_music.py 单独分析，具体编排见 [rhythm.md](rhythm.md)，不会自动改变讲话镜头的长度。

## 标题与封面

顶层 overlays 数组设置标题和身份，例如 [{"start":0,"end":3,"text":"让AI为我所用","position":"top","font_size":52,"color":"#F4D28A"}]。position 可为 top、center、footer，文本可换行。标题不能遮挡脸或原字幕。output.layout 默认 full；横屏转竖屏且要保留完整画面可用 portrait-card，配合 card 字幕位置。cover_time 指定提取封面的成片时间，默认 1 秒。

镜头 normalize_audio 为 true 时，原声先按 -16 LUFS 归一，再应用 source_volume。标题 overlays.y 可用 0.02—0.96 的相对高度微调，优先按实际画面避开人物。

大字幕可用 caption_style.max_line_chars 控制每行字数、outline 控制描边、color 与 outline_color 指定颜色（#RRGGBB）；overlays.outline 单独控制标题描边。预先完成音量自动化的音乐可设置 music.normalize_audio=false，避免再次归一化改变设计。
