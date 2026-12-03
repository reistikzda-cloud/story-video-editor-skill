#!/usr/bin/env python3
"""Estimate musical pulse and onset times to assist, not replace, editorial review."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from video_agent import binary


def analyze(path, start=0.0, duration=90.0):
    sample_rate, hop, window = 16000, 160, 1024
    result = subprocess.run(
        [binary('ffmpeg'), '-v', 'error', '-ss', str(start), '-i', str(path),
         '-t', str(duration), '-ac', '1', '-ar', str(sample_rate), '-f', 'f32le', '-'],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
    )
    samples = np.frombuffer(result.stdout, dtype='<f4')
    if len(samples) < sample_rate * 6 or not np.isfinite(samples).all():
        raise ValueError('至少需要6秒有效音频。')
    rms = float(np.sqrt(np.mean(samples * samples)))
    if rms < 1e-6:
        raise ValueError('音频近乎静音，无法估计节拍。')
    frames = np.lib.stride_tricks.sliding_window_view(samples, window)[::hop]
    spec = np.abs(np.fft.rfft(frames * np.hanning(window), axis=1))
    log_spec = np.log1p(spec * 10)
    flux = np.maximum(np.diff(log_spec, axis=0, prepend=log_spec[:1]), 0)
    freqs = np.fft.rfftfreq(window, 1 / sample_rate)
    low = flux[:, (freqs >= 35) & (freqs <= 250)].mean(axis=1)
    broad = flux[:, (freqs >= 250) & (freqs <= 6000)].mean(axis=1)
    low /= max(float(np.percentile(low, 95)), 1e-8)
    broad /= max(float(np.percentile(broad, 95)), 1e-8)
    onset = np.clip(.7 * low + .3 * broad, 0, 3)
    onset = np.convolve(onset, [0.2, 0.6, 0.2], mode='same')
    frame_rate = sample_rate / hop
    centered = onset - np.mean(onset)
    spectrum = np.fft.rfft(centered, n=2 ** int(np.ceil(np.log2(len(centered) * 2))))
    acf = np.fft.irfft(spectrum * spectrum.conj())[:len(centered)]
    lo, hi = int(frame_rate * 60 / 160), int(frame_rate * 60 / 85)
    best_lag = lo + int(np.argmax(acf[lo:hi + 1]))
    strongest = (-1.0, 0.0, float(best_lag))
    # Refine period and phase against the onset envelope, rather than rounding BPM.
    for period in np.arange(best_lag - .7, best_lag + .701, .025):
        for phase in np.arange(0, period, .5):
            grid = np.arange(phase, len(onset) - 1, period)
            values = np.interp(grid, np.arange(len(onset)), onset)
            score = float(np.mean(values))
            if score > strongest[0]:
                strongest = score, float(phase), float(period)
    score, phase, period = strongest
    times = (np.arange(len(onset)) * hop + window / 2) / sample_rate + start
    beats, anchors = [], []
    for point in np.arange(phase, len(onset) - 1, period):
        when = start + (point * hop + window / 2) / sample_rate
        beats.append(round(float(when), 4))
        left, right = max(0, int(point - 6)), min(len(onset), int(point + 7))
        index = left + int(np.argmax(onset[left:right]))
        anchors.append({'time': round(float(times[index]), 4),
                        'strength': round(float(onset[index]), 4),
                        'grid_time': round(float(when), 4)})
    energies = []
    for index in range(0, len(samples), sample_rate * 2):
        chunk = samples[index:index + sample_rate * 2]
        energies.append({'start': round(start + index / sample_rate, 3),
                         'rms_db': round(float(20 * np.log10(max(np.sqrt(np.mean(chunk ** 2)), 1e-8))), 2)})
    return {'source': str(Path(path).resolve()), 'analyzed_start': start,
            'analyzed_duration': len(samples) / sample_rate,
            'estimated_bpm': round(60 * frame_rate / period, 2),
            'grid_score': round(score, 4), 'beat_times': beats,
            'onset_anchors': anchors, 'energy_2s': energies,
            'note': '机器估计脉冲与瞬态；可能存在半拍或错拍。不能证明重拍、音乐情绪或听感。口播语义优先，勿为卡点截断讲话。'}


def main():
    parser = argparse.ArgumentParser(description='估计音乐节拍，为现场展示段提供切点参考。需要NumPy和FFmpeg。')
    parser.add_argument('music')
    parser.add_argument('--start', type=float, default=0)
    parser.add_argument('--duration', type=float, default=90)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    if args.start < 0 or not 6 <= args.duration <= 600:
        parser.error('start须非负，duration须为6至600秒。')
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    data = analyze(args.music, args.start, args.duration)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'estimated_bpm': data['estimated_bpm'], 'beats': len(data['beat_times']),
                      'out': str(output)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
