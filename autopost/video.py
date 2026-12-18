"""Make a 1080x1920 Reel: product photos with slow zoom, zh-TW voiceover, subtitles."""

import asyncio
import io
import os
import subprocess
import tempfile

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FPS = 30
VOICE = os.environ.get("TTS_VOICE", "zh-TW-HsiaoChenNeural")
FONT_PATHS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
]
TC_INDEX = 3  # Traditional Chinese face inside the Noto CJK collection
GAP = 0.25  # seconds of silence between lines
END_CARD = 2.0


def _font(size):
    for p in FONT_PATHS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size, index=TC_INDEX)
    raise RuntimeError("找不到中文字型 Noto Sans CJK")


def _run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def _duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        check=True, capture_output=True, text=True,
    )
    return float(out.stdout.strip())


def _download_images(urls, workdir):
    paths = []
    for i, url in enumerate(urls[:4]):
        r = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
        p = os.path.join(workdir, f"img{i}.png")
        img.save(p)
        paths.append(p)
    if not paths:
        raise RuntimeError("沒有商品圖片")
    return paths


def _wrap(text, font, max_width, draw):
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) > max_width and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def _text_png(text, path, size, color, y_center, stroke=8, box=False):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = _font(size)
    lines = _wrap(text, font, W - 140, d)
    lh = int(size * 1.3)
    top = y_center - lh * len(lines) // 2
    if box:
        widths = [d.textlength(l, font=font) for l in lines]
        bw = max(widths) + 80
        d.rounded_rectangle(
            [(W - bw) / 2, top - 30, (W + bw) / 2, top + lh * len(lines) + 30],
            radius=36, fill=(0, 0, 0, 150),
        )
    for i, line in enumerate(lines):
        d.text((W / 2, top + i * lh + lh / 2), line, font=font, fill=color, anchor="mm",
               stroke_width=stroke, stroke_fill=(0, 0, 0))
    img.save(path)


def _backgrounds(img_paths, workdir):
    """Blurred, darkened full-screen background and a framed foreground per photo."""
    out = []
    for i, p in enumerate(img_paths):
        img = Image.open(p)
        scale = max(W / img.width, H / img.height)
        bg = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1))
        left, top = (bg.width - W) // 2, (bg.height - H) // 2
        bg = bg.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(40))
        bg = Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.35)
        bgp = os.path.join(workdir, f"bg{i}.png")
        bg.save(bgp)
        fw = 940
        fg = img.resize((fw, int(img.height * fw / img.width)))
        if fg.height > 1100:
            fg = img.resize((int(img.width * 1100 / img.height), 1100))
        fgp = os.path.join(workdir, f"fg{i}.png")
        fg.save(fgp)
        out.append((bgp, fgp))
    return out


async def _tts_one(text, path):
    import edge_tts

    await edge_tts.Communicate(text, VOICE, rate="+8%").save(path)


def _voiceover(lines, workdir):
    """One audio file per line; returns list of (path, duration)."""
    parts = []
    for i, line in enumerate(lines):
        mp3 = os.path.join(workdir, f"line{i}.mp3")
        try:
            asyncio.run(_tts_one(line, mp3))
            dur = _duration(mp3)
        except Exception as e:
            if os.environ.get("ALLOW_SILENT_TTS") != "1":
                raise
            print("TTS 失敗，用靜音代替（只在測試時）：", e)
            dur = max(1.5, len(line) * 0.22)
            _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", str(dur), mp3])
        parts.append((mp3, dur))
    return parts


def make_video(product, script, n, out_path):
    lines = script["lines"] + [f"想買的話，連結在個人簡介，找第 {n} 號"]
    with tempfile.TemporaryDirectory() as wd:
        imgs = _download_images(product["image_urls"], wd)
        scenes = _backgrounds(imgs, wd)
        parts = _voiceover(lines, wd)

        # Timeline for each spoken line.
        t, spans = 0.3, []
        for _, dur in parts:
            spans.append((t, t + dur))
            t += dur + GAP
        total = t + END_CARD

        # Audio track: lines placed at their start times.
        audio = os.path.join(wd, "voice.m4a")
        cmd = ["ffmpeg", "-y"]
        for mp3, _ in parts:
            cmd += ["-i", mp3]
        delays = "".join(
            f"[{i}:a]adelay={int(s * 1000)}|{int(s * 1000)},aformat=channel_layouts=stereo[a{i}];"
            for i, (s, _) in enumerate(spans)
        )
        mix = "".join(f"[a{i}]" for i in range(len(parts)))
        cmd += ["-filter_complex", f"{delays}{mix}amix=inputs={len(parts)}:normalize=0,apad[out]",
                "-map", "[out]", "-t", f"{total:.2f}", "-c:a", "aac", "-b:a", "160k", audio]
        _run(cmd)

        # Text overlays.
        overlays = []
        hook = os.path.join(wd, "hook.png")
        _text_png(script["hook"], hook, 92, (255, 226, 64), 330, stroke=10)
        overlays.append((hook, 0, min(4.0, total)))
        for i, (s, e) in enumerate(spans):
            p = os.path.join(wd, f"sub{i}.png")
            _text_png(lines[i], p, 64, (255, 255, 255), 1560, stroke=6, box=True)
            overlays.append((p, s, e + GAP))
        end = os.path.join(wd, "end.png")
        _text_png("連結在個人簡介", end, 96, (255, 255, 255), 190, stroke=10)
        end2 = os.path.join(wd, "end2.png")
        _text_png(f"找第 {n} 號", end2, 120, (255, 226, 64), 330, stroke=12)
        overlays.append((end, total - END_CARD - 0.5, total))
        overlays.append((end2, total - END_CARD - 0.5, total))

        # Each photo gets an equal share of the timeline, with a slow zoom.
        share = total / len(scenes)
        cmd = ["ffmpeg", "-y"]
        for bgp, fgp in scenes:
            cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{share:.3f}", "-i", bgp,
                    "-loop", "1", "-framerate", str(FPS), "-t", f"{share:.3f}", "-i", fgp]
        base = 2 * len(scenes)
        for p, _, _ in overlays:
            cmd += ["-i", p]
        cmd += ["-i", audio]
        fc = []
        for i in range(len(scenes)):
            b, f = 2 * i, 2 * i + 1
            fc.append(
                f"[{f}:v]scale=w='trunc(iw*(1+0.06*t/{share:.3f})/2)*2':h=-2:eval=frame[fz{i}];"
                f"[{b}:v][fz{i}]overlay=x=(W-w)/2:y=(H-h)/2-60:shortest=1,setsar=1,fps={FPS}[s{i}]"
            )
        fc.append("".join(f"[s{i}]" for i in range(len(scenes))) + f"concat=n={len(scenes)}:v=1:a=0[v0]")
        prev = "v0"
        for j, (_, s, e) in enumerate(overlays):
            fc.append(f"[{prev}][{base + j}:v]overlay=0:0:enable='between(t,{s:.2f},{e:.2f})'[v{j + 1}]")
            prev = f"v{j + 1}"
        cmd += ["-filter_complex", ";".join(fc), "-map", f"[{prev}]", "-map", f"{base + len(overlays)}:a",
                "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "21",
                "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "copy", "-movflags", "+faststart", out_path]
        try:
            _run(cmd)
        except subprocess.CalledProcessError as e:
            print(e.stderr.decode(errors="ignore")[-3000:])
            raise
    return total
