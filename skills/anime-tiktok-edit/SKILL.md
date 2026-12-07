---
name: anime-tiktok-edit
description: Turn an anime scene (screen recording or clip the user provides) into a vertical 9:16 4K TikTok edit with a hook caption, punch-in zooms, a flash and camera shake on the climax, a blurred background and TikTok-level loudness, plus optional ducked music. Also covers researching which anime moments are trending on TikTok. Use when the user sends an anime clip and asks for TikTok, Reels or Shorts format, "4K", "viral" or "edit" versions of it.
---

# Anime → TikTok 4K edit

## Requirements

- `ffmpeg` / `ffprobe` (6.x) and `python3`. No pip packages are needed.
- Optional: a bold font. The script uses Inter Black, or falls back to DejaVu Sans Bold.
- Optional: music generation through muapi.ai (`suno-create-music`, instrumental). This costs
  credits, so ask the user before calling it.

## Source footage

Only edit footage the user supplies: their own screen recordings or clips. Do not download
episodes from streaming or pirate sites, and do not rip videos from YouTube or TikTok. Tell the
user that reposting copyrighted anime can get the sound muted or the video removed.

## Workflow

1. **Inspect** the clip: `python3 scripts/tiktok_edit.py IN --analyze`. This prints the detected
   crop (black bars from screen recordings are removed automatically), the scene cuts, the climax
   and the punch-in times. Extract 3–4 frames, look at them, and check the crop and the climax.
2. **Pick a hook.** Write 2 short lines in the viewer's language, in capitals, under 20 characters
   per line, built on the scene's emotion ("QUAND ELLE DÉCIDE|DE TOUT DONNER..."). Read the burned-in
   subtitles for context. Never guess the anime's name.
3. **Render**:

   ```bash
   python3 scripts/tiktok_edit.py IN -o OUT.mp4 --hook "LINE 1|LINE 2" --clean [--start S --end E]
   ```

   - **Use `--clean` by default**: no zooms, flashes, shake or other effects. The user found the
     zooms and effects looked bad. Add effects (and music) only when explicitly asked.

   - The default style is `blur`: the picture at full width over a blurred copy of itself. It
     keeps burned-in subtitles whole. Use `--style crop` for full-screen footage without subtitles.
   - Zooms are anchored to the bottom of the picture, so the subtitles stay visible.
   - Output: 2160×3840, H.264 CRF 16, 60 fps, AAC 192k, -14 LUFS, faststart.
   - It renders at about 0.12× real time. Use `--preset medium` for a faster preview.

4. **Verify**: extract frames at the punch-in times and at the climax, and check that the
   subtitles are not cut and the text is readable. To check the sound too (you cannot hear it),
   run `python3 scripts/check_render.py OUT.mp4 --lang ja` (`pip install faster-whisper
   matplotlib`; Demucs optional, see below). It writes `OUT_report.png` (frames, voice vs.
   music+sfx levels per second, spectrogram) and prints a transcript to compare with the
   subtitles. Use `--lang ja` for Japanese audio with French subtitles: forcing `fr` makes Whisper
   invent French lines. Aim for the voice at least level with the music during dialogue.
5. **Music** (optional): `--music track.mp3 --music-start <offset> --music-volume 0.35`. The music
   is ducked under the voice with a sidechain compressor and faded out over the last second. Tell
   the user that a trending sound added in the TikTok app usually gets more reach than music baked
   into the file.

## Short viral cut

For a long scene, offer a 15–20 s version: open on the action or a strong line (not on blurry
transition shots), keep only the key beats, and end on the aftermath so the loop back to the
start feels natural (rewatches count). Cut each segment with its own `ffmpeg -ss/-t` run
(re-encode at CRF 10, 60 fps, 20 ms audio fades), join them with the concat demuxer, then render.
`--captions "s:e:TEXT[|LINE 2];..."` draws big yellow captions for the key lines in the blurred
band under the picture (times after trimming). A question as the hook ("ASTA EST FINI ?") brings
comments.

## Emotional montage with music

For a romance or sad scene, pick 6–8 moments with the key lines (open on the strongest line,
end on a calm shot such as the moon or the sky). Split the source audio with Demucs and keep only
`vocals.wav`, so the anime's own score does not clash with the added piano. Snap each segment's
end to the nearest detected beat of the music (librosa `beat_track`, within ±0.4 s), cut video
plus vocals per segment, join them, render with `--captions` for 3–4 key lines, then remux the
music. Piano tracks need a lot of gain (about `volume=4` for "Touching Moments Two - Higher")
with `sidechaincompress=threshold=0.08:ratio=2`: check with `check_render.py` that the voice sits
about 4–6 dB above the music.

## Colour

- `--vivid [LEVEL]` adds vibrance to the whole clip (default 0.25). The user likes more vivid
  colours. For sports anime with a lot of visible skin (Haikyuu, Kuroko), use about `0.12` to
  avoid orange skin.
- `--vivid-ranges "a:b,c:d"` adds extra vibrance and saturation on action passages (magic,
  explosions). Compare a frame before and after on each show.

## Effects and free music

- `--fx heavy` adds an RGB split on punch-ins and the climax, small white flashes on punch-ins,
  a vignette and a longer camera shake.
- `--beat-grid "start:end:period,..."` adds small zoom pulses on a beat grid (for example
  `9:30:0.5` for 120 bpm). Align it with the music's beats.
- `--punches t1,t2` and `--climax T` set the zoom, flash and shake times by hand.
- `scripts/make_trailer_music.py --duration D --hits t1,t2 --drop T -o music.wav` synthesizes an
  original, royalty-free epic trailer percussion bed (taiko, risers, braams, sub booms, a silence
  gap before the drop) synced to the edit. It needs numpy and scipy (`pip install numpy scipy`).
  It prints the taiko beat times. Mix it in with `--music music.wav --music-volume 0.5`; it is
  ducked under the voice.

## Beat-synced multi-shot edits (AMV style)

`scripts/beat_edit.py plan.json -o out.mp4` builds a vertical compilation: every shot is cut
exactly on the music's beat grid, filled to 9:16 (subtitles cropped off), graded with a soft glow,
and big serif words appear on chosen beats (lyrics, or the characters' lines). The plan lists
`source`, `crop`, `bpm`, `music`, `shots` ([start_seconds, beats]), `words` ([beat, text]) and
optional `flash_beats`. Use 4-beat shots for the intro, 2-beat shots for the build, 1-beat or
half-beat shots after the drop. Generate a matching royalty-free bed with
`make_trailer_music.py --bpm <bpm>`, or use the user's song file. Glow is blended in RGB
(`format=gbrp`); blending in YUV turns everything pink.

## Real royalty-free music on request

When the user asks for background music (e.g. soft or sad piano for an emotional scene), prefer
real tracks over synthesized ones: Kevin MacLeod's library downloads directly from
`https://incompetech.com/music/royalty-free/mp3-royaltyfree/<Title>.mp3` (CC BY 4.0, so the
caption must credit "Music: <Title> by Kevin MacLeod (incompetech.com), CC BY 4.0"). Soft or
emotional ones: "Heartwarming", "Touching Moments Two - Higher" (starts very quiet, needs about
+4 dB), "Peaceful Desolation", "Sad Trio", "Lasting Hope". To add music to a finished edit,
remux only the audio (`-c:v copy`) with the music ducked under the original audio by sidechain,
so there is no re-render. Offer 2–3 versions to choose from. Dark or epic ones for fight scenes:
"Darkest Child", "Volatile Reaction" (much louder after 30 s), "Impact Prelude". On loud action
scenes the default ducking (threshold 0.04, ratio 4) buries the music about 15 dB under; use
`threshold=0.1:ratio=2.5` and set the volume so the ducked music sits about 5 dB under the original
audio (measure on an extracted WAV, not the 4K file, which is slow to decode).

## Louder original soundtrack

To raise the anime's own background music without covering the dialogue, split the audio with
Demucs (`pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu` then
`pip install demucs soundfile`; `python3 -m demucs --two-stems=vocals -n htdemucs audio.wav`,
about 40 s for 100 s of audio on CPU). Extract the audio from the same start time as the render,
remix with `[no_vocals]volume=1.6` (+4 dB) over the vocals, run loudnorm, and remux with
`-c:v copy`.

## Screen recording artefacts

Check the first seconds for iPhone player controls (play/pause, ±10 s buttons, volume bar). A
±10 s jump also repeats footage: start after the controls fade out.

## Finding viral moments

Search the web for current trends: TikTok discover pages ("trending anime edits"), the TikTok
Creative Center, this season's episode threads on Reddit/MyAnimeList, and episode scores on
Anime News Network. Report the series, the episode and the moment (fight climax, transformation,
emotional speech, power-up reveal) with sources. Clips that work well are short (8–20 s), start
on the action or a strong line within the first second, and end on an impact or a cliffhanger,
which encourages rewatches.

## Posting checklist for the user

- Caption: a question that invites comments, plus #anime #animeedit and the series name.
- Turn on "Upload HD" in TikTok's posting settings.
- Add a trending sound in the app at 20–30% volume and keep the original audio at 100%.
