#!/usr/bin/env python3
"""Local renderer for a model-authored, inspectable video editing timeline."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

VIDEO = {'.mp4', '.mov', '.mkv', '.avi', '.webm', '.m4v'}
IMAGE = {'.jpg', '.jpeg', '.png', '.webp', '.bmp'}
AUDIO = {'.mp3', '.wav', '.m4a', '.aac', '.flac', '.ogg'}


def save_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def binary(name):
    candidates = [os.environ.get('VIDEO_' + name.upper()), shutil.which(name)]
    if os.name == 'nt':
        candidates += [f'C:/Program Files/EVCapture/{name}.exe', f'C:/ffmpeg/bin/{name}.exe']
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate).resolve())
    raise ValueError(f'找不到 {name}，请安装 FFmpeg，或设置 VIDEO_{name.upper()} 为程序路径。')


def run(args, cwd=None, log=None, timeout=3600):
    result = subprocess.run([str(x) for x in args], cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            encoding='utf-8', errors='replace', timeout=timeout)
    if log:
        with Path(log).open('a', encoding='utf-8') as f:
            f.write(json.dumps([str(x) for x in args], ensure_ascii=False) + '\n')
            f.write(result.stderr + '\n')
    if result.returncode:
        raise ValueError(f'视频处理失败（退出码 {result.returncode}）：\n{result.stderr[-3500:]}')
    return result.stdout


def probe(path):
    raw = json.loads(run([binary('ffprobe'), '-v', 'error', '-show_format', '-show_streams',
                          '-of', 'json', path], timeout=120))
    vs = next((s for s in raw.get('streams', []) if s.get('codec_type') == 'video'), None)
    au = next((s for s in raw.get('streams', []) if s.get('codec_type') == 'audio'), None)
    duration = raw.get('format', {}).get('duration') or (vs or au or {}).get('duration') or 0
    return {'duration': float(duration), 'width': (vs or {}).get('width'),
            'height': (vs or {}).get('height'), 'has_video': bool(vs), 'has_audio': bool(au),
            'video_codec': (vs or {}).get('codec_name'), 'audio_codec': (au or {}).get('codec_name'),
            'rotation': (vs or {}).get('tags', {}).get('rotate', '0')}


def local_file(value, base):
    if not isinstance(value, str) or not value.strip() or '://' in value:
        raise ValueError('素材必须是本地文件路径。')
    path = Path(value).expanduser()
    path = (base / path if not path.is_absolute() else path).resolve()
    if not path.is_file():
        raise ValueError(f'素材不存在：{path}')
    return path


def number(value, name, low, high):
    if isinstance(value, bool):
        raise ValueError(f'{name} 不能是布尔值。')
    val = float(value)
    if not math.isfinite(val) or not low <= val <= high:
        raise ValueError(f'{name} 必须在 {low} 到 {high} 之间。')
    return val


def inspect(folder, output):
    folder, output = Path(folder).resolve(), Path(output).resolve()
    if not folder.exists():
        raise ValueError(f'素材目录不存在：{folder}')
    if output == folder:
        raise ValueError('素材索引请保存在素材文件夹之外。')
    output.mkdir(parents=True, exist_ok=True)
    samples = output / 'frames'
    samples.mkdir(exist_ok=True)
    assets, errors = [], []
    for source in ([folder] if folder.is_file() else sorted(folder.rglob('*'))):
        if not source.is_file() or output in source.parents or source.suffix.lower() not in VIDEO | IMAGE | AUDIO:
            continue
        try:
            info = probe(source)
            kind = 'image' if source.suffix.lower() in IMAGE else ('video' if info['has_video'] else 'audio')
            ident = hashlib.sha256(str(source).encode()).hexdigest()[:12]
            item = dict(id=ident, source=str(source), kind=kind, **info, samples=[])
            if kind == 'image':
                item['samples'] = [{'time': 0, 'path': str(source)}]
            elif kind == 'video':
                for i, fraction in enumerate((0.1, 0.5, 0.85)):
                    second = max(0, min(info['duration'] - 0.1, info['duration'] * fraction))
                    frame = samples / f'{ident}_{i}.jpg'
                    if not frame.exists():
                        run([binary('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-nostdin', '-n',
                             '-ss', f'{second:.3f}', '-i', source, '-frames:v', '1', '-vf',
                             'scale=640:640:force_original_aspect_ratio=decrease', '-q:v', '3', frame], timeout=180)
                    item['samples'].append({'time': round(second, 3), 'path': str(frame)})
            sidecar = source.with_suffix('.txt')
            if sidecar.is_file():
                item['user_description'] = sidecar.read_text(encoding='utf-8-sig')[:10000]
            assets.append(item)
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            errors.append({'source': str(source), 'error': str(exc)})
    result = {'folder': str(folder), 'assets': assets, 'errors': errors,
              'note': '抽帧用于辅助选片，不能证明整段内容。画面描述需由智能体查看后填写。'}
    save_json(output / 'assets.json', result)
    print(f'已检查 {len(assets)} 个素材；无法读取 {len(errors)} 个。索引：{output / "assets.json"}')
    return result


def validate(manifest):
    manifest = Path(manifest).resolve()
    data = json.loads(manifest.read_text(encoding='utf-8-sig'))
    if data.get('version') != 1:
        raise ValueError('剪辑清单 version 必须为 1。')
    spec = data.get('output', {})
    w = number(spec.get('width', 1080), '宽度', 240, 3840)
    h = number(spec.get('height', 1920), '高度', 240, 3840)
    if w % 2 or h % 2:
        raise ValueError('宽高必须是偶数整数。')
    fps = number(spec.get('fps', 25), '帧率', 24, 60)
    if fps not in (24, 25, 30, 50, 60):
        raise ValueError('帧率可选 24、25、30、50 或 60。')
    spec.update(width=int(w), height=int(h), fps=int(fps))
    if spec.get('fit', 'contain') not in ('contain', 'cover'):
        raise ValueError('画面填充方式只能是 contain 或 cover。')
    data['output'] = spec
    segments = data.get('segments')
    if not isinstance(segments, list) or not segments:
        raise ValueError('至少需要一个镜头。')
    if len(segments) > 300:
        raise ValueError('单次最多 300 个镜头，请按视频分批。')
    cache, total = {}, 0.0
    for index, seg in enumerate(segments, 1):
        source = local_file(seg.get('source'), manifest.parent)
        if source.suffix.lower() not in VIDEO | IMAGE:
            raise ValueError(f'镜头 {index} 不是支持的视频或图片格式。')
        info = cache.setdefault(str(source), probe(source)) if str(source) not in cache else cache[str(source)]
        if not info['has_video']:
            raise ValueError(f'镜头 {index} 没有画面。')
        start = number(seg.get('start', 0), '开始秒数', 0, 86400)
        duration = number(seg.get('duration', 4), '镜头时长', 0.3, 600)
        duration = round(duration * fps) / fps
        is_image = source.suffix.lower() in IMAGE
        if is_image and start != 0:
            raise ValueError('图片的 start 必须为 0。')
        if not is_image and start + duration > info['duration'] + 0.01:
            raise ValueError(f'镜头 {index} 超出素材时长：需要 {start + duration:.2f}s，素材只有 {info["duration"]:.2f}s。')
        fit = seg.get('fit', spec.get('fit', 'contain'))
        if fit not in ('contain', 'cover'):
            raise ValueError('镜头 fit 必须为 contain 或 cover。')
        if not isinstance(seg.get('text', ''), str):
            raise ValueError('字幕 text 必须是文本。')
        if not isinstance(seg.get('normalize_audio',False),bool):
            raise ValueError('normalize_audio 必须为布尔值。')
        seg.update(source=str(source), start=start, duration=duration, fit=fit,
                   source_volume=number(seg.get('source_volume', 0), '原声音量', 0, 2),
                   _info=info, _image=is_image)
        total += duration
    # Each segment is frame-aligned; remove binary float accumulation before
    # validating captions that end exactly on the last frame boundary.
    total = round(total * fps) / fps
    if total > 3600:
        raise ValueError('第一版单片最长 60 分钟，请拆分长片。')
    for name, default in [('music', 0.18), ('narration', 1)]:
        track = data.get(name)
        if track:
            p = local_file(track.get('path'), manifest.parent)
            info = probe(p)
            if not info['has_audio'] or info['duration'] <= 0:
                raise ValueError(f'{name} 文件没有可用的音频。')
            if name == 'narration' and info['duration'] > total + 0.05:
                raise ValueError('配音比成片更长，请延长镜头或提供对应配音，不能静默截断配音。')
            if not isinstance(track.get('normalize_audio',True),bool):
                raise ValueError('音轨 normalize_audio 必须为布尔值。')
            track.update(path=str(p), volume=number(track.get('volume', default), '音轨音量', 0, 2))
    data['_duration'] = total
    if spec.get('layout', 'full') not in ('full', 'portrait-card'):
        raise ValueError('layout 只能为 full 或 portrait-card。')
    if spec.get('layout') == 'portrait-card' and h <= w:
        raise ValueError('portrait-card 需要竖屏尺寸。')
    style = data.get('caption_style', {})
    if style.get('position', 'bottom') not in ('bottom','card'):
        raise ValueError('字幕 position 只能为 bottom 或 card。')
    number(style.get('font_size', round(w/19)), '字幕字号', 12, w/6)
    number(style.get('outline', 2), '字幕描边', 0, 12)
    line_chars=number(style.get('max_line_chars',14), '字幕每行字数', 4, 30)
    if line_chars != int(line_chars):
        raise ValueError('字幕每行字数必须是整数。')
    for field in ('color','outline_color'):
        if field in style and not re.fullmatch(r'#[0-9a-fA-F]{6}',style[field]):
            raise ValueError('字幕颜色使用 #RRGGBB。')
    for cue in data.get('captions', []):
        begin=number(cue.get('start'), '字幕开始', 0, total)
        end=number(cue.get('end'), '字幕结束', 0, total)
        if end <= begin or not isinstance(cue.get('text'), str):
            raise ValueError('定时字幕需要有效时间范围和文字。')
    for layer in data.get('overlays', []):
        begin=number(layer.get('start',0), '标题开始', 0, total)
        end=number(layer.get('end',total), '标题结束', 0, total)
        if end <= begin or not isinstance(layer.get('text'), str):
            raise ValueError('标题需要有效时间范围和文字。')
        if layer.get('position','top') not in ('top','center','footer'):
            raise ValueError('标题 position 必须为 top、center 或 footer。')
        if 'y' in layer:
            number(layer['y'], '标题相对纵坐标', 0.02, 0.96)
        number(layer.get('font_size',round(w*.065)), '标题字号', 12, w/5)
        number(layer.get('outline',1), '标题描边', 0, 12)
        if not re.fullmatch(r'#[0-9a-fA-F]{6}',layer.get('color','#FFFFFF')):
            raise ValueError('标题颜色使用 #RRGGBB。')
    number(data.get('cover_time', min(1,total/2)), '封面时间', 0, max(0,total-.05))
    return data


def stamp(seconds, ass=False):
    factor = 100 if ass else 1000
    units = round(seconds * factor)
    s, fraction = divmod(units, factor)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f'{h}:{m:02}:{s:02}.{fraction:02}' if ass else f'{h:02}:{m:02}:{s:02},{fraction:03}'


def captions(data, folder):
    w, h = data['output']['width'], data['output']['height']
    style = data.get('caption_style', {})
    fontsize = round(style.get('font_size', w / 19))
    line_chars = int(style.get('max_line_chars',14))
    def ass_color(rgb):
        return '&H00'+rgb[5:7]+rgb[3:5]+rgb[1:3]
    text_color = ass_color(style.get('color','#FFFFFF'))
    outline_color = ass_color(style.get('outline_color','#202020'))
    outline = float(style.get('outline',2))
    card = data['output'].get('layout') == 'portrait-card'
    # Wrap long captions into successive cues; never send raw ASS override codes.
    events, clock = [], 0.0
    # Explicit timed captions replace per-shot captions when supplied.
    segments = data['segments'] if 'captions' not in data else []
    for seg in segments:
        clean = re.sub(r'[{}\\]', '', seg.get('text', '')).strip()
        clean = re.sub(r'\s+', ' ', clean)
        pieces = [clean[i:i+28] for i in range(0, len(clean), 28)]
        for i, text in enumerate(pieces):
            begin = clock + seg['duration'] * i / len(pieces)
            end = clock + seg['duration'] * (i+1) / len(pieces)
            wrapped = '\n'.join(text[j:j+line_chars] for j in range(0, len(text), line_chars))
            events.append((begin, end, wrapped))
        clock += seg['duration']
    for cue in data.get('captions', []):
        clean = re.sub(r'[{}\\]', '',cue['text']).strip()
        if not clean:
            continue
        wrapped='\n'.join(line[i:i+line_chars] for line in clean.splitlines() for i in range(0,len(line),line_chars))
        events.append((cue['start'],cue['end'],wrapped))
    events.sort(key=lambda e:e[0])
    srt = '\n\n'.join(f'{i+1}\n{stamp(a)} --> {stamp(b)}\n{t}' for i,(a,b,t) in enumerate(events))
    (folder / '字幕.srt').write_text(srt + '\n', encoding='utf-8-sig')
    header = f'''[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,{fontsize},{text_color},{text_color},{outline_color},&H70000000,-1,0,0,0,100,100,0,0,1,{outline},1,2,{round(w*.06)},{round(w*.06)},{round(h*(.21 if card or style.get('position')=='card' else .09))},1
Style: Heading,Microsoft YaHei,{round(w*.065)},&H00FFFFFF,&H00FFFFFF,&H00101820,&H00000000,-1,0,0,0,100,100,1,0,1,1,0,8,{round(w*.07)},{round(w*.07)},0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    body = '\n'.join(f'Dialogue: 0,{stamp(a,True)},{stamp(b,True)},Default,,0,0,0,,{t.replace(chr(10), chr(92)+"N")}' for a,b,t in events)
    for layer in data.get('overlays', []):
        text = re.sub(r'[{}\\]', '',layer['text']).strip().replace('\n',r'\N')
        color=layer.get('color','#FFFFFF')[1:]
        bgr=color[4:6]+color[2:4]+color[:2]
        y=round(h*layer.get('y',{'top':.11,'center':.70 if card else .38,'footer':.91}[layer.get('position','top')]))
        size=round(layer.get('font_size',w*.065))
        border=float(layer.get('outline',1))
        tags='{'+fr'\an8\pos({round(w/2)},{y})\fs{size}\c&H{bgr}&\bord{border}\3c&H000000&'+'}'
        body += f'\nDialogue: 1,{stamp(layer.get("start",0),True)},{stamp(layer.get("end",data["_duration"]),True)},Heading,,0,0,0,,{tags}{text}'
    (folder / 'captions.ass').write_text(header + body + '\n', encoding='utf-8-sig')
    return events


def render(manifest, outroot):
    data = validate(manifest)
    root = Path(outroot).resolve()
    root.mkdir(parents=True, exist_ok=True)
    name = re.sub(r'[^\w\-\u4e00-\u9fff]', '_', str(data.get('name', '成片')))[:50] or '成片'
    output = root / f'{name}_{datetime.now():%Y%m%d_%H%M%S_%f}'
    output.mkdir()
    work = output / 'work'
    work.mkdir()
    log = work / 'render.log'
    ff = binary('ffmpeg')
    spec = data['output']
    w,h,fps = spec['width'],spec['height'],spec['fps']
    duration = data['_duration']
    snapshot = json.loads(json.dumps(data))
    snapshot.pop('_duration')
    for seg in snapshot['segments']:
        seg.pop('_info'); seg.pop('_image')
    save_json(output / 'timeline.json', snapshot)
    events = captions(data, work)
    shutil.copy2(work / '字幕.srt', output / '字幕.srt')
    warnings = []
    for a,b,text in events:
        if len(text.replace('\n','')) / (b-a) > 7:
            warnings.append(f'{a:.1f}s 的字幕偏快，建议延长镜头或精简文案。')
    retains_original = any(seg['source_volume'] > 0 and seg['_info']['has_audio'] for seg in data['segments'])
    if not data.get('music'):
        warnings.append('未添加独立背景音乐。' + ('所选片段原声已保留，其中可能含音乐。' if retains_original else ''))
    if not data.get('narration'):
        warnings.append('未添加独立配音。' + ('所选片段原声已保留。' if retains_original else '') +
                        ('字幕采用明确时间清单，需核对与原声同步。' if 'captions' in data else '未进行语音对齐。'))
    with (output / '剪辑清单.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['镜头','成片起点秒','素材','素材起点秒','时长秒','字幕','选片理由'])
        position = 0
        for i,seg in enumerate(data['segments'],1):
            writer.writerow([i,round(position,3),seg['source'],seg['start'],seg['duration'],seg.get('text',''),seg.get('reason','')])
            position += seg['duration']
    for index,seg in enumerate(data['segments']):
        print(f'正在处理镜头 {index+1}/{len(data["segments"])}', flush=True)
        part = work / f'part_{index:04}.mp4'
        args = [ff,'-hide_banner','-loglevel','warning','-nostdin','-n']
        if seg['_image']:
            args += ['-loop','1','-framerate',str(fps),'-i',seg['source']]
        else:
            args += ['-ss',str(seg['start']),'-i',seg['source']]
        audio = seg['_info']['has_audio'] and seg['source_volume'] > 0 and not seg['_image']
        if not audio:
            args += ['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
        if spec.get('layout') == 'portrait-card':
            # Preserve landscape content in the center panel; titles live in the spare space.
            box_h=round(h*.42/2)*2
            scaling=f'scale={w}:{box_h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:({h}*0.46-ih/2):color=0x101820'
        elif seg['fit'] == 'cover':
            scaling = f'scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}'
        else:
            scaling = f'scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x101820'
        norm = 'loudnorm=I=-16:TP=-2:LRA=11,' if audio and seg.get('normalize_audio') else ''
        af = f'aresample=48000,asetpts=PTS-STARTPTS,{norm}volume={seg["source_volume"] if audio else 1},apad'
        args += ['-map','0:v:0','-map','0:a:0' if audio else '1:a:0',
                 '-vf', f'{scaling},setsar=1,fps={fps},setpts=PTS-STARTPTS,format=yuv420p',
                 '-af',af,'-t',str(seg['duration']),'-c:v','libx264','-preset','fast','-crf','20',
                 '-threads','2','-c:a','aac','-b:a','192k','-ar','48000','-ac','2','-movflags','+faststart',part]
        run(args, log=log)
    (work / 'concat.txt').write_text('\n'.join(f"file 'part_{i:04}.mp4'" for i in range(len(data['segments']))),encoding='utf-8')
    run([ff,'-hide_banner','-loglevel','warning','-nostdin','-n','-f','concat','-safe','0','-i','concat.txt',
         '-c','copy','joined.mp4'], cwd=work, log=log)
    args = [ff,'-hide_banner','-loglevel','warning','-nostdin','-n','-i','joined.mp4']
    filters = [f'[0:a]atrim=duration={duration},asetpts=PTS-STARTPTS[a0]']
    labels = ['[a0]']
    for track_name in ('narration','music'):
        track = data.get(track_name)
        if not track:
            continue
        idx = len(labels)
        if track_name == 'music':
            args += ['-stream_loop','-1']
        args += ['-i', track['path']]
        fade = f',afade=t=in:d=0.4,afade=t=out:st={max(0,duration-1)}:d={min(1,duration)}' if track_name == 'music' else ''
        norm = 'loudnorm=I=-18:TP=-2:LRA=11' if track_name == 'music' else 'loudnorm=I=-16:TP=-2:LRA=11'
        norm_filter=norm+',' if track.get('normalize_audio',True) else ''
        filters.append(f'[{idx}:a]aresample=48000,{norm_filter}volume={track["volume"]},apad,atrim=duration={duration},asetpts=PTS-STARTPTS{fade}[a{idx}]')
        labels.append(f'[a{idx}]')
    filters.append(''.join(labels) + f'amix=inputs={len(labels)}:duration=first:dropout_transition=0,volume={len(labels)},alimiter=limit=0.95[outa]')
    movie = output / '成片.mp4'
    args += ['-filter_complex',';'.join(filters),'-map','0:v:0','-map','[outa]',
             '-vf','ass=captions.ass','-t',str(duration),'-c:v','libx264','-preset','fast',
             '-crf','20','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k',
             '-ar','48000','-ac','2','-movflags','+faststart',movie]
    print('正在合成字幕和音轨…', flush=True)
    run(args, cwd=work, log=log)
    info = probe(movie)
    run([ff,'-v','error','-nostdin','-i',movie,'-f','null','-'],log=log)
    passed = (info['width']==w and info['height']==h and info['has_audio'] and
              abs(info['duration']-duration) <= max(.15,2/fps))
    report = {'technical_pass':passed,'expected_duration':duration,'actual':info,
              'warnings':warnings,'visual_review':'待查看实际成片抽帧','audio_review':'待试听实际成片',
              'caption_type':(('明确时间的字幕；原话与同步性须核对转录和源音频' if 'captions' in data else '按文案和镜头时长生成，非语音识别字幕') if events else '未添加新字幕，原片内嵌文字保留'),
              'source_files_modified':False}
    save_json(output / '检查报告.json',report)
    (output / '检查说明.txt').write_text('技术检查：'+('通过' if passed else '未通过')+'\n'+
        f'预计时长：{duration:.2f} 秒；实际时长：{info["duration"]:.2f} 秒\n'+
        '已检查：完整解码、画面尺寸、音轨存在、成片时长。\n待人工或智能体复核：镜头语义、字幕画面、音乐和配音听感。\n'+
        '\n'.join(warnings),encoding='utf-8-sig')
    for i,fraction in enumerate((.12,.5,.85)):
        run([ff,'-v','error','-nostdin','-n','-ss',str(duration*fraction),'-i',movie,
             '-frames:v','1','-q:v','2',output / f'预览_{i+1}.jpg'],log=log)
    run([ff,'-v','error','-nostdin','-n','-ss',str(data.get('cover_time',min(1,duration/2))),'-i',movie,
         '-frames:v','1','-q:v','2',output / '封面.jpg'],log=log)
    if not passed:
        raise ValueError(f'成片检查未通过，请查看 {output / "检查报告.json"}')
    print(f'完成：{movie}', flush=True)
    return output


def main():
    parser = argparse.ArgumentParser(description='按剪辑清单生成带字幕、配乐的视频；由智能体负责理解文案和选片。')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('doctor')
    scan = commands.add_parser('inspect'); scan.add_argument('folder'); scan.add_argument('--out',required=True)
    check = commands.add_parser('validate'); check.add_argument('timeline')
    build = commands.add_parser('render'); build.add_argument('timeline'); build.add_argument('--out',required=True)
    args = parser.parse_args()
    try:
        if args.command == 'doctor':
            print(json.dumps({name:binary(name) for name in ('ffmpeg','ffprobe')},ensure_ascii=False,indent=2))
            required = ('subtitles','ass','amix','loudnorm','scale','pad','crop','fps','alimiter')
            filters = run([binary('ffmpeg'),'-hide_banner','-filters'])
            missing = [s for s in required if not re.search(r'\s'+s+r'\s',filters)]
            if missing:
                raise ValueError('视频工具缺少功能：'+', '.join(missing))
            print('环境检查通过。')
        elif args.command == 'inspect':
            inspect(args.folder,args.out)
        elif args.command == 'validate':
            data = validate(args.timeline)
            print(f'剪辑清单通过：{len(data["segments"])} 个镜头，{data["_duration"]:.2f} 秒。')
        else:
            render(args.timeline,args.out)
    except (ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print('未完成：'+str(exc),file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(main())
