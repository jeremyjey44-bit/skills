#!/usr/bin/env python3
"""Beat-synced multi-shot anime edit ("AMV" style) in vertical format.

Takes a JSON plan: source video, crop of the picture inside it, bpm, a list of shots
(source start time + length in beats) and kinetic words (beat index + text). Every shot
is cut exactly on the beat grid, filled to 9:16 (center crop, subtitles cropped off), graded
with a soft glow, then words are drawn in a big serif with a glow. Music is required: the
edit only makes sense on its beat (use make_trailer_music.py for a royalty-free bed).

  python3 beat_edit.py plan.json -o out.mp4

Plan example:
{
  "source": "rec.mov", "crop": [2078, 1170, 226, 0], "crop_bottom": 0.1,
  "bpm": 128, "music": "music.wav", "fps": 30,
  "shots": [[264.0, 4], [266.0, 4], [10.0, 2], ...],      # [start_seconds, beats]
  "words": [[0, "JE"], [2, "DEVIENDRAI"], ...],           # [beat, text]; "" clears
  "flash_beats": [16],                                    # optional white flash
  "x_shift": {"5": -0.2}                                  # optional per-shot crop offset (-0.5..0.5)
}
"""

import argparse
import json
import os
import subprocess
import tempfile

FONT = "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"
WW, HH = 1080, 1920  # working size; upscaled to 2160x3840 at the end


def run(cmd):
    subprocess.run(cmd, check=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("plan")
    p.add_argument("-o", "--output", default="beat_edit.mp4")
    p.add_argument("--glow", type=float, default=0.35)
    p.add_argument("--saturation", type=float, default=1.3)
    a = p.parse_args()
    plan = json.load(open(a.plan))
    base = os.path.dirname(os.path.abspath(a.plan))
    src = os.path.join(base, plan["source"])
    cw, ch, cx, cy = plan["crop"]
    ch_eff = int(ch * (1 - plan.get("crop_bottom", 0.17))) // 2 * 2
    vw = int(ch_eff * 9 / 16) // 2 * 2
    fps = plan.get("fps", 30)
    beat = 60 / plan["bpm"]
    tmp = tempfile.mkdtemp()

    # 1. cut + grade every shot to an exact frame count on the beat grid
    parts, t_beats = [], 0
    for i, (start, nb) in enumerate(plan["shots"]):
        f0 = round(t_beats * beat * fps)
        f1 = round((t_beats + nb) * beat * fps)
        nfr = f1 - f0
        shift = float(plan.get("x_shift", {}).get(str(i), 0))
        x = int(cx + (cw - vw) / 2 + shift * (cw - vw)) // 2 * 2
        x = max(cx, min(cx + cw - vw, x))
        out = os.path.join(tmp, f"s{i:03d}.mp4")
        vf = (f"crop={vw}:{ch_eff}:{x}:{cy},scale={WW}:{HH}:flags=lanczos,fps={fps},"
              f"eq=contrast=1.12:saturation={a.saturation},unsharp=5:5:0.5,format=gbrp,split[m][g];"
              f"[g]scale={WW // 4}:{HH // 4},gblur=sigma=6,scale={WW}:{HH}[gl];"
              f"[m][gl]blend=all_mode=screen:all_opacity={a.glow},format=yuv420p")
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-i", src, "-an",
             "-filter_complex", vf, "-frames:v", str(nfr), "-c:v", "libx264", "-preset", "fast",
             "-crf", "14", out])
        parts.append(out)
        t_beats += nb
    total = round(t_beats * beat * fps) / fps
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{q}'\n" for q in parts))
    cat = os.path.join(tmp, "cat.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", cat])

    # 2. kinetic words on a transparent layer with glow, flashes, music, upscale
    words = sorted(plan.get("words", []))
    draws = []
    for k, (b, text) in enumerate(words):
        if not text:
            continue
        t0 = b * beat
        t1 = words[k + 1][0] * beat if k + 1 < len(words) else total
        tf = os.path.join(tmp, f"w{k}.txt")
        open(tf, "w").write(text)
        size = min(240, int(WW * 0.86 / (0.78 * max(1, len(text)))))
        draws.append(f"drawtext=fontfile={FONT}:textfile={tf}:fontsize={size}:fontcolor=white:"
                     f"x=(w-tw)/2:y=(h-th)/2-{HH // 8}:enable='between(t,{t0:.3f},{t1 - 0.01:.3f})':"
                     f"alpha='min((t-{t0:.3f})/0.08,1)'")
    flashes = [f"drawbox=x=0:y=0:w=iw:h=ih:color=white@0.8:t=fill:enable='between(t,{b * beat:.3f},{b * beat + 0.07:.3f})'"
               for b in plan.get("flash_beats", [])]
    txt = ",".join(draws) if draws else "null"
    fc = (f"color=c=black@0.0:s={WW}x{HH}:r={fps}:d={total:.3f},format=rgba,{txt},split[t1][t2];"
          f"[t2]gblur=sigma=18[tg];[tg][t1]overlay[tx];"
          f"[0:v][tx]overlay=format=auto{',' + ','.join(flashes) if flashes else ''},"
          f"scale=2160:3840:flags=lanczos,format=yuv420p[v];"
          f"[1:a]atrim=0:{total:.3f},afade=t=out:st={max(0, total - 0.8):.3f}:d=0.8,"
          f"loudnorm=I=-14:TP=-1.5[a]")
    run(["ffmpeg", "-v", "error", "-stats", "-y", "-i", cat, "-i", os.path.join(base, plan["music"]),
         "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium",
         "-crf", "19", "-maxrate", "16M", "-bufsize", "32M", "-r", str(fps), "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", a.output])
    print(json.dumps({"output": a.output, "duration": total, "shots": len(parts)}))


if __name__ == "__main__":
    main()
