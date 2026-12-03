"""Create local, timestamped speech evidence for editorial selection."""
from pathlib import Path
import argparse
import json
import os
import sys
import wave
import video_agent as video


def main():
    parser = argparse.ArgumentParser(description='本地语音识别，不上传素材。模型首次运行需下载。')
    parser.add_argument('source')
    parser.add_argument('--out', required=True)
    parser.add_argument('--model', default='base', help='本地模型目录，或 faster-whisper 模型名')
    parser.add_argument('--model-cache', required=True)
    parser.add_argument('--language', default='zh')
    parser.add_argument('--vocabulary', default='')
    args = parser.parse_args()
    from faster_whisper import WhisperModel
    import numpy as np
    source = Path(args.source).resolve()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if (out/'transcript.json').exists():
        raise ValueError('转录目录已有结果，请使用新目录以保留原记录。')
    # The video is decoded once; recognition only reads this local WAV.
    wav = out/'audio.wav'
    if not wav.exists():
        video.run([video.binary('ffmpeg'),'-v','error','-nostdin','-n','-i',source,
                   '-vn','-ac','1','-ar','16000','-c:a','pcm_s16le',wav])
    print('正在加载本地语音模型…', flush=True)
    model = WhisperModel(args.model, device='cpu', compute_type='int8',
                         cpu_threads=min(6,os.cpu_count() or 2), download_root=args.model_cache)
    # FFmpeg already produced mono 16 kHz PCM, avoiding PyAV API differences.
    with wave.open(str(wav), 'rb') as handle:
        audio = np.frombuffer(handle.readframes(handle.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    segments,info = model.transcribe(audio, language=args.language or None,
        beam_size=5, word_timestamps=True, vad_filter=True,
        initial_prompt=args.vocabulary or None, condition_on_previous_text=False)
    rows=[]
    for seg in segments:
        item={'start':seg.start,'end':seg.end,'text':seg.text.strip(),
              'avg_logprob':seg.avg_logprob,'no_speech_prob':seg.no_speech_prob,
              'words':[{'start':w.start,'end':w.end,'text':w.word,'probability':w.probability}
                       for w in (seg.words or [])]}
        rows.append(item)
        print(f'{seg.start:6.1f}–{seg.end:6.1f}s  {seg.text}',flush=True)
    result={'source':str(source),'model':args.model,'language':info.language,
            'duration':info.duration,'status':'machine_transcript_needs_review',
            'note':'机器识别稿；专有名词、数字和低置信度语句需对照原声或原字幕核对。',
            'segments':rows}
    video.save_json(out/'transcript.json',result)
    (out/'transcript.txt').write_text('\n'.join(f'[{r["start"]:.2f}–{r["end"]:.2f}] {r["text"]}' for r in rows),encoding='utf-8')
    (out/'transcript.srt').write_text('\n\n'.join(f'{i+1}\n{video.stamp(r["start"])} --> {video.stamp(r["end"])}\n{r["text"]}' for i,r in enumerate(rows))+'\n',encoding='utf-8-sig')
    print(f'转录完成：{out / "transcript.json"}',flush=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    main()
