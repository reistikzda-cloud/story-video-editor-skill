"""Small end-to-end checks for real media invariants; no network calls."""
from pathlib import Path
import hashlib
import json
import math
import struct
import sys
import wave
import video_agent as agent

def check(condition, message):
    if not condition:
        raise AssertionError(message)

def expect_error(path, data):
    agent.save_json(path, data)
    try:
        agent.validate(path)
    except ValueError:
        return
    raise AssertionError('Invalid input was accepted')

def main():
    root = Path(sys.argv[1]).resolve()
    root.mkdir(parents=True,exist_ok=True)
    ff = agent.binary('ffmpeg')
    video = root / "测试 '横屏.mp4"
    still = root / '静态图片.bmp'
    music = root / '音乐.wav'
    voice = root / '配音测试.wav'
    # BMP built with the standard library; colored frame makes end-frame checks observable.
    width,height = 48,80
    pixels = b'\x40\xc0\x30' * width * height
    still.write_bytes(b'BM'+struct.pack('<IHHI',54+len(pixels),0,0,54)+
        struct.pack('<IiiHHIIiiII',40,width,height,1,24,0,len(pixels),2835,2835,0,0)+pixels)
    if not video.exists():
        agent.run([ff,'-v','error','-nostdin','-n','-f','lavfi','-i','testsrc2=s=480x270:r=25',
                   '-f','lavfi','-i','sine=frequency=330:sample_rate=48000','-t','3',
                   '-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',video])
    for path,seconds,freq in [(music,2,220),(voice,4,440)]:
        with wave.open(str(path),'wb') as f:
            f.setparams((1,2,48000,0,'NONE','not compressed'))
            f.writeframes(b''.join(struct.pack('<h',int(5000*math.sin(2*math.pi*freq*i/48000))) for i in range(seconds*48000)))
    originals = {p:hashlib.sha256(p.read_bytes()).hexdigest() for p in [video,still,music,voice]}
    data = {'version':1,'name':'自动验证','output':{'width':320,'height':480,'fps':25,'fit':'contain'},
            'music':{'path':str(music),'volume':.15},'narration':{'path':str(voice),'volume':.7},
            'segments':[{'source':str(video),'start':.3,'duration':2,'text':'第一段，测试中文字幕。','source_volume':.2},
                        {'source':str(still),'duration':2,'text':'第二段，照片也能加入。','fit':'cover'},
                        {'source':str(video),'start':0,'duration':1,'text':'完成试剪。','fit':'cover'}]}
    path = root / 'timeline.json'
    agent.save_json(path,data)
    scan = agent.inspect(video,root/'index')
    check(len(scan['assets'])==1 and len(scan['assets'][0]['samples'])==3,'Asset indexing failed')
    output = agent.render(path,root/'output')
    report = json.loads((output/'检查报告.json').read_text(encoding='utf-8'))
    check(report['technical_pass'],'Media validation failed')
    check(abs(report['actual']['duration']-5) < .15,'Wrong duration')
    # A real audio stream must have non-silent PCM after looping and mixing.
    pcm = root / 'mixed.wav'
    agent.run([ff,'-v','error','-nostdin','-y','-i',output/'成片.mp4','-vn','-c:a','pcm_s16le',pcm])
    with wave.open(str(pcm),'rb') as f:
        samples = struct.unpack('<'+'h'*(f.getnframes()*f.getnchannels()),f.readframes(f.getnframes()))
    check(max(abs(x) for x in samples)>500,'Mixed audio is unexpectedly silent')
    check(all(hashlib.sha256(p.read_bytes()).hexdigest()==h for p,h in originals.items()),'Source changed')
    broken = json.loads(json.dumps(data)); broken['segments'][0]['start']=2.8
    expect_error(root/'invalid.json',broken)
    broken = json.loads(json.dumps(data)); broken['segments']=[broken['segments'][0]]
    expect_error(root/'invalid.json',broken)  # Narration longer than timeline.
    broken = json.loads(json.dumps(data)); broken['segments'][0]['source']='missing.mp4'
    expect_error(root/'invalid.json',broken)
    result = {'passed':True,'cases':['multi-file video/image composition','Unicode and apostrophe paths',
             'Chinese captions','contain and cover','original audio plus music plus narration',
             'short music loops','short narration pads','full media decode and dimensions',
             'non-silent output','source hashes unchanged','out-of-bounds clip rejected',
             'overlong narration rejected','missing media rejected'],'output':str(output)}
    agent.save_json(root/'test-results.json',result)
    print('ALL CHECKS PASSED',output)

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    main()
