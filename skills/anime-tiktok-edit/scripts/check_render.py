#!/usr/bin/env python3
"""Review a finished edit without watching or hearing it.

Writes one PNG report and prints a JSON summary:
  - a contact sheet of full 9:16 frames (hook, crop, subtitles, colours)
  - loudness over time, plus voice vs. background level when Demucs is installed
    (is the dialogue clearly above the music? is the music audible at all?)
  - a speech transcript (faster-whisper), to compare with the burned-in subtitles:
    if Whisper cannot understand a line, a viewer probably cannot either

  python3 check_render.py edit.mp4 [-o report.png] [--frames 8] [--lang fr] [--no-stems]

Requires ffmpeg, numpy, librosa, matplotlib, faster-whisper; Demucs (torch) is optional.
Run with the scratchpad as the working directory: models are cached under ~/.cache.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def rms_db(y, sr, win=1.0):
    n = int(sr * win)
    frames = [y[i:i + n] for i in range(0, len(y) - n + 1, n)]
    return np.array([20 * np.log10(np.sqrt(np.mean(f ** 2)) + 1e-9) for f in frames])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video")
    p.add_argument("-o", "--output", help="report PNG (default: <video>_report.png)")
    p.add_argument("--frames", type=int, default=8)
    p.add_argument("--lang", default=None, help="speech language (default: auto; anime VOSTFR is ja)")
    p.add_argument("--model", default="small", help="whisper model: tiny/base/small/medium")
    p.add_argument("--no-stems", action="store_true", help="skip the Demucs voice/background split")
    a = p.parse_args()
    out_png = a.output or os.path.splitext(a.video)[0] + "_report.png"
    tmp = tempfile.mkdtemp()
    dur = duration(a.video)

    # 1. frames
    times = [dur * (i + 0.5) / a.frames for i in range(a.frames)]
    frame_files = []
    for i, t in enumerate(times):
        f = os.path.join(tmp, f"f{i}.png")
        run(["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", a.video, "-frames:v", "1", "-vf", "scale=270:-2", f])
        frame_files.append(f)

    # 2. audio
    wav = os.path.join(tmp, "a.wav")
    run(["ffmpeg", "-y", "-i", a.video, "-vn", "-ac", "2", "-ar", "44100", wav])
    import librosa
    y, sr = librosa.load(wav, sr=44100, mono=True)
    mix_db = rms_db(y, sr)
    voice_db = back_db = None
    if not a.no_stems:
        try:
            run([sys.executable, "-m", "demucs", "--two-stems=vocals", "-n", "htdemucs", "-o", tmp, wav])
            d = os.path.join(tmp, "htdemucs", "a")
            voice_db = rms_db(librosa.load(os.path.join(d, "vocals.wav"), sr=44100, mono=True)[0], sr)
            back_db = rms_db(librosa.load(os.path.join(d, "no_vocals.wav"), sr=44100, mono=True)[0], sr)
        except Exception as e:  # Demucs not installed or failed: keep the rest of the report
            print(f"stems skipped: {e}", file=sys.stderr)

    # 3. transcript
    segments = []
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel(a.model, device="cpu", compute_type="int8")
        y16 = librosa.load(wav, sr=16000, mono=True)[0]  # pass samples: avoids PyAV decoding issues
        segs, _ = model.transcribe(y16, language=a.lang, vad_filter=True)
        segments = [{"start": round(s.start, 1), "end": round(s.end, 1), "text": s.text.strip(),
                     "confidence": round(float(np.exp(s.avg_logprob)), 2)} for s in segs]
    except Exception as e:
        print(f"transcript skipped: {e}", file=sys.stderr)

    # 4. report image
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cols = min(a.frames, 8)
    rows = (a.frames + cols - 1) // cols
    fig = plt.figure(figsize=(cols * 2.2, rows * 3.9 + 5.2), dpi=110)
    gs = fig.add_gridspec(rows + 2, cols, height_ratios=[3.9] * rows + [2.6, 2.6])
    for i, f in enumerate(frame_files):
        ax = fig.add_subplot(gs[i // cols, i % cols])
        ax.imshow(plt.imread(f))
        ax.set_title(f"{times[i]:.1f}s", fontsize=8)
        ax.axis("off")
    ax = fig.add_subplot(gs[rows, :])
    t = np.arange(len(mix_db))
    ax.plot(t, mix_db, color="black", lw=1.2, label="mix")
    if voice_db is not None:
        ax.plot(t[:len(voice_db)], voice_db, color="tab:blue", lw=1, label="voice")
        ax.plot(t[:len(back_db)], back_db, color="tab:red", lw=1, label="music + sfx")
    for s in segments:
        ax.axvspan(s["start"], s["end"], color="tab:blue", alpha=0.08)
    ax.set_ylabel("dBFS (1 s RMS)")
    ax.set_xlim(0, dur)
    ax.legend(fontsize=7, loc="lower right")
    ax.grid(alpha=0.3)
    ax = fig.add_subplot(gs[rows + 1, :])
    S = librosa.amplitude_to_db(np.abs(librosa.stft(y[::2], n_fft=2048, hop_length=1024)), ref=np.max)
    ax.imshow(S, origin="lower", aspect="auto", cmap="magma", extent=[0, dur, 0, sr / 4000], vmin=-80)
    ax.set_ylabel("kHz")
    ax.set_xlabel("seconds")
    fig.tight_layout()
    fig.savefig(out_png)

    summary = {"video": a.video, "duration": round(dur, 2), "report": out_png,
               "mix_db": {"mean": round(float(np.mean(mix_db)), 1), "max": round(float(np.max(mix_db)), 1)}}
    if voice_db is not None:
        speech = np.zeros(len(voice_db), bool)
        for s in segments:
            speech[int(s["start"]):int(np.ceil(s["end"]))] = True
        speech &= np.arange(len(voice_db)) < len(back_db)
        quiet = ~speech[:len(back_db)]
        summary["voice_minus_music_db_during_speech"] = (
            round(float(np.median(voice_db[speech] - back_db[:len(voice_db)][speech])), 1) if speech.any() else None)
        summary["music_db_without_speech"] = round(float(np.median(back_db[quiet])), 1) if quiet.any() else None
    summary["transcript"] = segments
    summary["low_confidence_lines"] = [s for s in segments if s["confidence"] < 0.45]
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
