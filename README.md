# 内容成片智能体 · Story Video Editor

把本地照片、视频和音乐制作成竖屏短视频。适用于女性沙龙、AI实操、活动招募和口播切片，也可以按新的账号、主题和对标调整。

核心规则是：**按指定对标匹配文字，检查完整BGM曲库后按故事线选曲和定点，检查实际导出文件后交付。**

## 获取与使用

在本仓库的 **Releases** 下载 `story-video-editor-v1.0.0.zip`，解压出 `story-video-editor` 文件夹，放入本机 Codex 的用户技能目录：

- Windows：`%USERPROFILE%/.codex/skills/`
- macOS / Linux：`~/.codex/skills/`
- 配置了 `CODEX_HOME` 时：使用该目录下的 `skills/`。

已有同名技能时先备份，再按需要更新。新任务中可以这样调用：

```text
用 $story-video-editor 制作本期短视频。
主题：……
素材位置：……
对标视频：……
行动引导：……
文字按指定对标，先检查完整BGM曲库，按故事线选曲并定进出点，自检后交付。
```

已经在任务中提供的信息会沿用，不要求重复填写。

## 包含的能力

- 素材盘点与选段：保留真实语义，整理开头、中段和结尾。
- 文字对标：字形、大小、颜色、位置、行距、描边、阴影和上屏方式分别核对。
- 全曲库选曲：检查全部候选，兼顾情绪、歌词、对标方向及可剪辑性。
- BGM定点：分别记录歌曲源起止、视频进入点、音量变化、故事对应点和退出点。
- 导出与自检：检查画面、字幕、声音、封面、切换和末两秒，保留版本与可重放工程。

## 内容结构

```text
story-video-editor/
├── SKILL.md
├── agents/openai.yaml
├── scripts/
│   ├── video_agent.py
│   ├── render_reference_text.py
│   ├── analyze_music.py
│   └── transcribe_media.py
├── assets/
│   ├── salon-reference-layout.json
│   └── approved-salon-text.json
└── references/
```

## 本地运行依赖

技能需要能读写本地素材的执行环境。脚本使用Python 3.10或以上、FFmpeg及FFprobe；文字绘制使用Pillow，节拍分析使用NumPy。可选转录使用faster-whisper与本地模型。

```text
python -m pip install -r requirements.txt
python story-video-editor/scripts/video_agent.py doctor
```

FFmpeg/FFprobe可通过系统PATH发现，也可设置`VIDEO_FFMPEG`、`VIDEO_FFPROBE`为实际路径。示例字体不随包分发；复现样式需要本机对应字体，或通过文字工具的`--font`与`--punctuation-font`参数指定字体并重新校样。

## 示例与已完成的验证

18秒女性AI沙龙示例保留了亮黄/白色、粗宋体、无黑描边的布局，及故事线选曲方法。示例歌曲、主题、CTA和精确起止时间只用于说明，下一期需要重新判断。

文字工具已验证能复现认可案例图层，且会拦截超长文字和缺字。技能格式及内部引用路径已校验。技术检测、模型分析、视觉检查和直接试听分别记录；没有试听能力时，不把听感标为通过。

公开包不包含用户视频、照片、音乐、私人课程资料或登录凭据。准备素材时请使用自己的文件。
