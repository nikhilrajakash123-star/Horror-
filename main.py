import os, json, random, re, math, subprocess, asyncio, glob, pathlib, time
from urllib.parse import quote
import requests

W = pathlib.Path("work"); W.mkdir(exist_ok=True)
OUT = pathlib.Path("out"); OUT.mkdir(exist_ok=True)

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
PEXELS_KEY = os.environ.get("PEXELS_API_KEY", "")
PIXABAY_KEY = os.environ.get("PIXABAY_API_KEY", "")
POLL_KEY = os.environ.get("POLLINATIONS_API_KEY", "")  # optional, free
# Free tier models. Pehla na chale to agla try hota hai.
MODELS = [m for m in [os.environ.get("GEMINI_MODEL"), "gemini-3.5-flash-lite",
                      "gemini-3.8-flash", "gemini-3.5-flash"] if m]
UPLOAD = os.environ.get("UPLOAD", "false").lower() == "true"
PRIVACY = os.environ.get("PRIVACY", "private")  # private / unlisted / public
VOICE = os.environ.get("VOICE", "hi-IN-MadhurNeural")  # ya hi-IN-SwaraNeural
VISUAL_MODE = os.environ.get("VISUAL_MODE", "cartoon")  # cartoon / stock

STYLE = ("dark spooky 2D cartoon illustration, bold black outlines, flat colors, "
         "moody blue and purple night palette, Indian village setting, cinematic, "
         "vertical composition, no text, no watermark")

THEMES = [
    "purani haveli me raat ka ek ajeeb waqya",
    "gaon ke bahar bani purani kuyein ki kahani",
    "hostel me raat ko 3 baje hone wali ghatna",
    "raat ki duty pe akele guard ka anubhav",
    "ek anjaan number se aati phone call",
    "sunsaan highway pe lift maangta aadmi",
    "purane ghar ke bandh kamre ka rahasya",
    "railway station pe aakhri train ka darawna anubhav",
    "shamshaan ke paas wale khet ki kahani",
    "naye kiraye ke ghar me raat ko aati awaazein",
    "jungle ke raste ek raat ka safar",
    "purani gudiya ya photo se judi daravni kahani",
]


def run(cmd):
    subprocess.run(cmd, check=True)


def duration(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


# ---------------------------------------------------------------- 1. KAHANI
def generate_story():
    theme = random.choice(THEMES)
    prompt = f"""Tum ek Hindi horror kahani likhne wale ho YouTube Shorts (cartoon style video) ke liye.
Theme: {theme}

Rules:
- Kahani poori ORIGINAL ho, Hindi (Devanagari) me, kul 110 se 140 shabd.
- Kahani ko exactly 6 parts me baanto. Har part 2-3 chhote vaakya ka ho.
- Pehle part me strong hook. Aakhri part me chhota twist ya darawna ending.
- Narrator style ("main"), jaise koi sach me sunaa raha ho.
- Koi graphic hinsa, khoon-kharaba ya gandi bhasha nahi. Darr suspense se aaye.
- Chhote vaakya, bolne me aasan.
- "character": mukhya patra ka ek English description (umar, kapde, baal), jo har image me same rahega.
- Har part ka "image_prompt": English me us scene ka cartoon drawing description (kya dikh raha hai, jagah, mood). Isme koi text/likhawat nahi.

Sirf ek valid JSON do, aur kuch nahi:
{{
  "title": "Hindi title, hook wala, 60 akshar se kam",
  "character": "English character description",
  "parts": [
    {{"text": "Hindi part 1", "image_prompt": "English scene 1"}},
    {{"text": "Hindi part 2", "image_prompt": "English scene 2"}}
  ],
  "keywords": ["5 English phrases stock video ke liye, dark horror mood"],
  "description": "2 line Hindi description",
  "tags": ["8-12 tags, Hindi aur English mix, bina # ke"]
}}"""
    for attempt in range(3):
        text = None
        for model in MODELS:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": GEMINI_KEY,
                         "content-type": "application/json"},
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"temperature": 1.0,
                                           "responseMimeType": "application/json"}},
                timeout=120)
            if r.status_code == 200:
                try:
                    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    break
                except Exception as e:
                    print(model, "bad response:", e)
            else:
                print(model, "error", r.status_code, r.text[:200])
        if not text:
            continue
        try:
            data = json.loads(text[text.index("{"): text.rindex("}") + 1])
            parts = [p for p in data["parts"] if p.get("text") and p.get("image_prompt")]
            assert len(parts) >= 3 and data["title"]
            data["parts"] = parts
            data["story"] = " ".join(p["text"].strip() for p in parts)
            data.setdefault("keywords", ["dark foggy forest night", "abandoned house dark"])
            data.setdefault("character", "a young Indian person in simple clothes")
            return data
        except Exception as e:
            print("JSON parse fail, retry:", e)
    raise RuntimeError("Story generate nahi hui")


# ---------------------------------------------------------------- 2. AWAAZ
async def _edge(text, path):
    import edge_tts
    await edge_tts.Communicate(text, VOICE, rate="-8%", pitch="-4Hz").save(path)


def make_voice(text):
    path = str(W / "voice.mp3")
    try:
        asyncio.run(_edge(text, path))
        if os.path.getsize(path) < 1000:
            raise RuntimeError("empty audio")
    except Exception as e:
        print("edge-tts fail, gTTS fallback:", e)
        from gtts import gTTS
        gTTS(text, lang="hi").save(path)
    return path


# ---------------------------------------------------------------- 3. SUBTITLES
def srt_time(t):
    ms = int(t * 1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


def make_subs(story, dur, offset=0.7):
    sentences = [s.strip() for s in re.split(r"[।.?!\n]+", story) if s.strip()]
    chunks = []
    for s in sentences:
        words = s.split()
        for i in range(0, len(words), 5):
            chunks.append(" ".join(words[i:i + 5]))
    total = sum(len(c) for c in chunks) or 1
    t, lines = offset, []
    for i, c in enumerate(chunks, 1):
        d = dur * len(c) / total
        lines.append(f"{i}\n{srt_time(t)} --> {srt_time(t + d)}\n{c}\n")
        t += d
    (W / "subs.srt").write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------- 4A. CARTOON VISUALS
def gen_image(prompt, path, seed):
    full = f"{STYLE}. {prompt}"
    q = quote(full[:900])
    params = {"width": 720, "height": 1280, "model": "flux",
              "seed": seed, "nologo": "true"}
    if POLL_KEY:
        url = f"https://gen.pollinations.ai/image/{q}"
        params["key"] = POLL_KEY
    else:
        url = f"https://image.pollinations.ai/prompt/{q}"
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, timeout=150)
            ctype = r.headers.get("content-type", "")
            if r.status_code == 200 and ctype.startswith("image") and len(r.content) > 5000:
                path.write_bytes(r.content)
                return True
            print("image fail:", r.status_code, ctype)
        except Exception as e:
            print("image error:", e)
        time.sleep(20)
    return False


def fetch_cartoon_images(parts, character):
    seed0 = random.randint(1, 10**6)
    imgs = []
    for i, p in enumerate(parts):
        path = W / f"img_{i}.jpg"
        prompt = f"{character}. Scene: {p['image_prompt']}"
        ok = gen_image(prompt, path, seed0)
        imgs.append(path if ok else None)
        print(f"Image {i+1}/{len(parts)}:", "ok" if ok else "FAIL")
        # bina key ke Pollinations 15 sec me 1 request allow karta hai
        time.sleep(3 if POLL_KEY else 16)
    good = [x for x in imgs if x]
    if not good:
        return []
    # fail hui image ki jagah paas wali image use karo
    last = good[0]
    for i in range(len(imgs)):
        if imgs[i]:
            last = imgs[i]
        else:
            imgs[i] = last
    return imgs


def build_cartoon_track(images, durs):
    segs = []
    for i, (img, d) in enumerate(zip(images, durs)):
        frames = max(int(d * 30), 30)
        step = 0.2 / frames
        kind = i % 3
        if kind == 0:   # dheere zoom in
            zp = (f"z='min(zoom+{step:.6f},1.2)':x='iw/2-(iw/zoom/2)':"
                  f"y='ih/2-(ih/zoom/2)'")
        elif kind == 1:  # zoom out
            zp = (f"z='if(lte(on,1),1.2,max(zoom-{step:.6f},1.0))':"
                  f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'")
        else:            # side pan
            zp = (f"z='1.15':x='(iw-iw/zoom)*on/{frames}':"
                  f"y='ih/2-(ih/zoom/2)'")
        vf = (f"scale=1620:2880:flags=lanczos,"
              f"zoompan={zp}:d={frames}:s=1080x1920:fps=30,"
              f"eq=brightness=-0.04:contrast=1.08,vignette=PI/4,format=yuv420p")
        out = W / f"seg_{i}.mp4"
        run(["ffmpeg", "-y", "-i", str(img), "-vf", vf, "-frames:v", str(frames),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", str(out)])
        segs.append(out)
    lst = W / "list.txt"
    lst.write_text("\n".join(f"file '{s.name}'" for s in segs))
    raw = W / "video_raw.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c", "copy", str(raw)])
    return raw


def part_durations(parts, vdur):
    lens = [max(len(p["text"]), 1) for p in parts]
    tot = sum(lens)
    durs = [vdur * l / tot for l in lens]
    durs[0] += 0.7   # shuru ki khamoshi (voice 0.7s late shuru hoti hai)
    durs[-1] += 1.8  # ant ki khamoshi
    return durs


# ---------------------------------------------------------------- 4B. STOCK VISUALS (fallback)
def download(url, path):
    with requests.get(url, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        with open(path, "wb") as fh:
            for part in resp.iter_content(1 << 20):
                fh.write(part)


def fetch_pixabay(keywords):
    clips = []
    for i, kw in enumerate(keywords):
        try:
            r = requests.get("https://pixabay.com/api/videos/",
                             params={"key": PIXABAY_KEY, "q": kw[:90],
                                     "per_page": 10, "safesearch": "true"},
                             timeout=30)
            hits = r.json().get("hits", [])
        except Exception as e:
            print("Pixabay error:", e)
            continue
        random.shuffle(hits)
        for h in hits:
            for size in ("large", "medium", "small"):
                url = h.get("videos", {}).get(size, {}).get("url")
                if url:
                    p = W / f"clip_{i}.mp4"
                    try:
                        download(url, p)
                        clips.append(p)
                    except Exception as e:
                        print("download fail:", e)
                        continue
                    break
            if len(clips) > i:
                break
    return clips


def fetch_clips(keywords):
    if PIXABAY_KEY:
        clips = fetch_pixabay(keywords)
        if clips:
            return clips
    if PEXELS_KEY:
        return fetch_pexels(keywords)
    return []


def fetch_pexels(keywords):
    clips = []
    for i, kw in enumerate(keywords):
        try:
            r = requests.get(
                "https://api.pexels.com/videos/search",
                headers={"Authorization": PEXELS_KEY},
                params={"query": kw, "orientation": "portrait", "per_page": 8},
                timeout=30)
            vids = r.json().get("videos", [])
        except Exception as e:
            print("Pexels error:", e)
            continue
        random.shuffle(vids)
        for v in vids:
            mp4 = [f for f in v["video_files"] if f.get("file_type") == "video/mp4" and f.get("height")]
            if not mp4:
                continue
            good = [f for f in mp4 if f["height"] >= 1280]
            f = min(good, key=lambda x: x["height"]) if good else max(mp4, key=lambda x: x["height"])
            p = W / f"clip_{i}.mp4"
            download(f["link"], p)
            clips.append(p)
            break
    return clips


def build_video_track(clips, total):
    n = max(len(clips), math.ceil(total / 5), 1)
    seg = total / n
    vf = ("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
          "setsar=1,fps=30,eq=brightness=-0.10:contrast=1.1:saturation=0.55,"
          "vignette=PI/4,noise=alls=8:allf=t")
    segs = []
    for i in range(n):
        out = W / f"seg_{i}.mp4"
        if clips:
            src = ["-stream_loop", "-1", "-i", str(clips[i % len(clips)])]
        else:  # fallback: kaali screen
            src = ["-f", "lavfi", "-i", "color=c=black:s=1080x1920:r=30"]
        run(["ffmpeg", "-y", *src, "-t", f"{seg:.3f}", "-vf", vf, "-an",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
             "-pix_fmt", "yuv420p", str(out)])
        segs.append(out)
    lst = W / "list.txt"
    lst.write_text("\n".join(f"file '{s.name}'" for s in segs))
    raw = W / "video_raw.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c", "copy", str(raw)])
    return raw


# ---------------------------------------------------------------- 5. MUSIC
def get_music(total):
    mp3s = glob.glob("music/*.mp3")
    if mp3s:
        return random.choice(mp3s)
    out = W / "drone.wav"
    run(["ffmpeg", "-y",
         "-f", "lavfi", "-i", f"sine=frequency=55:duration={total}",
         "-f", "lavfi", "-i", f"anoisesrc=color=brown:amplitude=0.4:duration={total}",
         "-f", "lavfi", "-i", f"sine=frequency=82:duration={total}",
         "-filter_complex",
         "[0:a]volume=0.5[a];[1:a]lowpass=f=300[b];"
         "[2:a]tremolo=f=0.3:d=0.6,volume=0.25[c];"
         "[a][b][c]amix=inputs=3:normalize=0,lowpass=f=400",
         "-ac", "2", str(out)])
    return str(out)


# ---------------------------------------------------------------- 6. FINAL
def final_video(raw, voice, music, total):
    style = ("FontName=Noto Sans Devanagari,FontSize=20,Bold=1,"
             "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
             "Outline=2,Alignment=2,MarginV=90")
    fc = (f"[0:v]subtitles={W}/subs.srt:force_style='{style}'[v];"
          f"[1:a]adelay=700|700,volume=1.4[vo];"
          f"[2:a]volume=0.18,afade=t=in:d=2,afade=t=out:st={total-2:.2f}:d=2[m];"
          f"[vo][m]amix=inputs=2:duration=longest:normalize=0[a]")
    out = OUT / "video.mp4"
    run(["ffmpeg", "-y", "-i", str(raw), "-i", voice,
         "-stream_loop", "-1", "-i", music,
         "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
         "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
         "-movflags", "+faststart", str(out)])
    return out


# ---------------------------------------------------------------- 7. UPLOAD
def yt_token():
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"],
        "grant_type": "refresh_token"}, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


def upload(video, d):
    tags, size = [], 0
    for t in d.get("tags", []):
        if size + len(t) > 400:
            break
        tags.append(t)
        size += len(t) + 1
    title = d["title"][:90]
    if "#Shorts" not in title:
        title += " #Shorts"
    desc = (d.get("description", "") + "\n\n#Shorts #HindiHorror #BhootiyaKahani "
            "#HorrorStories #Cartoon\n\nYe kahani aur visuals AI ki madad se banaye gaye hain.")
    body = {
        "snippet": {"title": title, "description": desc, "tags": tags,
                    "categoryId": "24", "defaultLanguage": "hi",
                    "defaultAudioLanguage": "hi"},
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    tok = yt_token()
    init = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos"
        "?uploadType=resumable&part=snippet,status",
        headers={"Authorization": f"Bearer {tok}",
                 "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4"},
        data=json.dumps(body).encode("utf-8"), timeout=60)
    init.raise_for_status()
    with open(video, "rb") as f:
        r = requests.put(init.headers["Location"], data=f,
                         headers={"Content-Type": "video/mp4"}, timeout=900)
    r.raise_for_status()
    print("Uploaded! Video ID:", r.json()["id"], "| privacy:", PRIVACY)


# ---------------------------------------------------------------- MAIN
if __name__ == "__main__":
    data = generate_story()
    (OUT / "story.json").write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
    print("Title:", data["title"])

    voice = make_voice(data["story"])
    vdur = duration(voice)
    total = vdur + 2.5  # shuru me 0.7s, ant me 1.8s khamoshi
    make_subs(data["story"], vdur)

    raw = None
    if VISUAL_MODE == "cartoon":
        images = fetch_cartoon_images(data["parts"], data["character"])
        if images:
            raw = build_cartoon_track(images, part_durations(data["parts"], vdur))
        else:
            print("Cartoon images nahi bani, stock video fallback use ho raha hai")
    if raw is None:
        clips = fetch_clips(data["keywords"])
        print("Clips mile:", len(clips))
        raw = build_video_track(clips, total)

    music = get_music(total)
    video = final_video(raw, voice, music, total)
    print("Video ready:", video, f"({total:.1f}s)")

    if UPLOAD:
        upload(video, data)
    else:
        print("UPLOAD=false, isliye upload skip. Video 'out' artifact me hai.")
