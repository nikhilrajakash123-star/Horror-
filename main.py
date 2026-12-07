import os, json, random, re, math, subprocess, asyncio, glob, pathlib, time, base64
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
SCENES = int(os.environ.get("SCENES", "10"))
VISUAL_MODE = os.environ.get("VISUAL_MODE", "cartoon")  # cartoon / stock

STYLE = ("dark spooky 2D cartoon illustration, bold outlines, flat colors, "
         "moody blue and purple night palette, Indian setting, cinematic, "
         "vertical composition, no text, no watermark")

# Har mood ke hisaab se awaaz: speed, pitch, scene ke baad ruk
MOOD = {
    "calm":       dict(rate="-4%",  pitch="+3Hz", pause=0.35),
    "mysterious": dict(rate="-12%", pitch="-1Hz", pause=0.50),
    "tense":      dict(rate="-8%",  pitch="-2Hz", pause=0.50),
    "scared":     dict(rate="+6%",  pitch="+5Hz", pause=0.30),
    "shock":      dict(rate="-14%", pitch="-5Hz", pause=0.80),
    "sad":        dict(rate="-14%", pitch="-1Hz", pause=0.50),
}


TTS_VOICE = os.environ.get("TTS_VOICE", "Leda")  # Gemini TTS: Leda (youthful), Aoede, Kore, Zephyr...
USE_GEMINI_TTS = os.environ.get("USE_GEMINI_TTS", "1") == "1"
TTS_MODELS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]

# Gemini TTS ko batane ke liye: har mood me kaise bolna hai
TTS_STYLE = {
    "calm": "soft, sweet young girl telling a spooky story slowly in a warm, gentle voice",
    "mysterious": "hushed, slow, mysterious whisper, drawing the listener closer",
    "tense": "low, trembling voice, slow, dread building, short breathless pauses",
    "scared": "frightened and breathless, whispering urgently, voice shaking with fear",
    "shock": "a sudden gasp, then a cold, slow, chilling whisper",
    "sad": "heavy, sorrowful, faint and slow, almost crying",
}

# Narrator ki awaaz par mood ke hisaab se echo/dar wala asar (ffmpeg)
MOOD_FX = {
    "calm": "aecho=0.8:0.6:45:0.12",
    "mysterious": "aecho=0.8:0.7:70|140:0.22|0.12",
    "tense": "lowpass=f=7500,aecho=0.8:0.7:60|120:0.22|0.12",
    "scared": "highpass=f=120,aecho=0.8:0.7:55:0.18",
    "shock": "lowpass=f=6500,aecho=0.8:0.8:300|600:0.35|0.2",
    "sad": "lowpass=f=7500,aecho=0.8:0.7:90:0.2",
}

# ---- Sound effects (sab ffmpeg se banti hain, koi download nahi)
# name: (source, filter chain, default length, volume)
SFX = {
    "wind":      ("anoisesrc=color=pink:amplitude=0.7:d={D}", "highpass=f=60,lowpass=f=850,tremolo=f=0.2:d=0.9,volume=1.4", 6, 0.5),
    "crickets":  ("aevalsrc='0.5*sin(2*PI*4300*t)*gt(sin(2*PI*14*t),0.35)*(0.6+0.4*sin(2*PI*0.5*t))':d={D}:s=44100", "lowpass=f=6000", 6, 0.35),
    "rain":      ("anoisesrc=color=white:amplitude=0.5:d={D}", "highpass=f=1200,lowpass=f=9000", 6, 0.45),
    "hum":       ("anoisesrc=color=brown:amplitude=0.3:d={D}", "lowpass=f=180", 6, 0.8),
    "clock":     ("aevalsrc='0.7*sin(2*PI*1700*t)*exp(-90*mod(t,1))':d={D}:s=44100", "volume=1", 6, 0.35),
    "heartbeat": ("aevalsrc='0.9*sin(2*PI*52*t)*(exp(-22*mod(t,0.9))+0.7*exp(-26*abs(mod(t,0.9)-0.3))*gt(mod(t,0.9),0.28))':d={D}:s=44100", "volume=1", 6, 0.95),
    "knock":     ("aevalsrc='0.9*sin(2*PI*110*t)*exp(-35*mod(t,0.28))*lt(t,0.9)':d={D}:s=44100", "volume=1", 1.0, 0.95),
    "footsteps": ("aevalsrc='0.8*sin(2*PI*70*t)*exp(-30*mod(t,0.6))+0.25*(random(0)-0.5)*exp(-60*mod(t,0.6))':d={D}:s=44100", "lowpass=f=600", 4, 0.8),
    "creak":     ("aevalsrc='0.5*sin(2*PI*(250+90*sin(2*PI*5*t)+100*t)*t)*exp(-1.1*t)':d={D}:s=44100", "lowpass=f=2500,aecho=0.8:0.6:80:0.3", 2.2, 0.7),
    "whisper":   ("anoisesrc=color=white:amplitude=0.8:d={D}", "highpass=f=1800,lowpass=f=6500,tremolo=f=6:d=1,tremolo=f=0.7:d=0.9", 4, 0.45),
    "breath":    ("anoisesrc=color=pink:amplitude=0.8:d={D}", "bandpass=f=900:width_type=h:w=800,tremolo=f=0.35:d=1", 4, 0.6),
    "thunder":   ("anoisesrc=color=brown:amplitude=0.9:d={D}", "lowpass=f=140,afade=t=out:st=0.3:d=2.5,volume=2", 3, 1.0),
    "stinger":   ("aevalsrc='(0.6*sin(2*PI*110*t)+0.6*sin(2*PI*116.5*t)+0.5*sin(2*PI*233*t)+0.3*sin(2*PI*880*t)+0.3*sin(2*PI*932*t))*exp(-2.5*t)':d={D}:s=44100", "aecho=0.8:0.8:90|230:0.5|0.3", 2.5, 0.9),
    "slam":      ("aevalsrc='(0.9*sin(2*PI*60*t)+0.4*(random(0)-0.5))*exp(-9*t)':d={D}:s=44100", "lowpass=f=900,aecho=0.8:0.6:120:0.3", 1.5, 1.0),
    "bell":      ("aevalsrc='(0.6*sin(2*PI*440*t)+0.4*sin(2*PI*1108*t)+0.3*sin(2*PI*1760*t))*exp(-1.3*t)':d={D}:s=44100", "aecho=0.8:0.7:200:0.3", 4, 0.6),
    "drip":      ("aevalsrc='0.6*sin(2*PI*1500*t)*exp(-60*mod(t,1.3))':d={D}:s=44100", "aecho=0.8:0.6:150:0.4", 5, 0.5),
    "swell":     ("aevalsrc='0.4*sin(2*PI*80*t)+0.4*sin(2*PI*84.5*t)':d={D}:s=44100", "afade=t=in:d={D}", 4, 0.7),
}
AMBIENCE = {
    "night": ["wind", "crickets"],
    "indoor": ["hum", "clock"],
    "rain": ["rain", "wind"],
    "forest": ["wind", "crickets"],
    "wind": ["wind"],
    "silence": [],
    "none": ["hum"],
}
FLASH_CUES = ("thunder", "stinger", "slam")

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
    prompt = f"""Tum ek mahir Hindi horror kahanikar ho, jaise 'Bhoot FM' ya raat ko dadi-nani se suni kahaniyan.
Ek poori kahani likho jo bol kar sunayi jaayegi. Narrator ek meethi ladki hai jo dheemi awaaz me suna rahi hai.
Idea: {theme}

KAHANI KE RULES:
- Hindi (Devanagari) me, kul 260 se 330 shabd, exactly {SCENES} parts (scenes) me.
- Sunane wala andaaz: "दोस्तों...", "सुनो...", chhote tute hue vaakya, sawaal, "..." se ruk, dohrav se darr badhana.
- Asli jagah aur samay (jaise "मंडला के पास का एक गाँव, बरसात की रात"), asli cheezein (lalten, purani almari, kuyein ki rassi).
- 2 se 4 patra, asli bhartiya naam, beech me unke chhote sanvaad ("...", usne kaha).
- Structure: shuru me normal zindagi, phir ek chhoti galat baat, phir teen baar badhta darr, phir charam,
  phir ek twist jo poori kahani ka matlab badal de, aur aakhri me ek thandi si chhoti line jo dimaag me atak jaye.
- Darr awaaz, khamoshi, thand, gandh, parchhai se banao. Koi graphic hinsa, khoon-kharaba ya gandi bhasha nahi.
- Chaunkane wale pal se pehle ek vaakya ki khamoshi ya dheemi awaaz rakho.

HAR PART ME:
- "text": Hindi narration (2-4 vaakya).
- "mood": calm, mysterious, tense, scared, shock, sad me se ek (isi se awaaz aur animation badlegi).
- "characters": is scene ke patron ke "id" (khali bhi ho sakta hai).
- "image_prompt": English me cartoon drawing ka scene description (jagah, action, mood). Koi text nahi.
- "ambience": night, indoor, rain, forest, wind, silence me se ek (silence tab jab jump-scare aane wala ho).
- "sfx": 0 se 2 awaazein, har ek {{"name": ..., "at": 0 se 1}} (0 = scene ki shuruaat, 1 = ant).
  name inme se: heartbeat, knock, footsteps, creak, whisper, breath, thunder, stinger, slam, bell, drip, swell.

Sirf valid JSON do, aur kuch nahi:
{{
  "title": "Hindi title, hook wala, 60 akshar se kam",
  "description": "2 line Hindi description",
  "tags": ["8-12 tags, Hindi aur English mix, bina # ke"],
  "cast": [
    {{"id": "reena", "look": "English me: umar, kapde, baal, ek khaas pehchaan"}}
  ],
  "parts": [
    {{"text": "...", "mood": "calm", "characters": ["reena"], "image_prompt": "...",
      "ambience": "night", "sfx": [{{"name": "knock", "at": 0.5}}]}}
  ],
  "keywords": ["5 English phrases stock video ke liye, dark horror mood"]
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
                timeout=180)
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
            assert len(parts) >= 5 and data["title"]
            for p in parts:
                if p.get("mood") not in MOOD:
                    p["mood"] = "calm"
                p.setdefault("characters", [])
                if p.get("ambience") not in AMBIENCE:
                    p["ambience"] = "night"
                cues = []
                for c in p.get("sfx") or []:
                    try:
                        if c["name"] in SFX and c["name"] not in ("wind", "crickets", "rain", "hum", "clock"):
                            cues.append({"name": c["name"], "at": min(max(float(c.get("at", 0.5)), 0), 1)})
                    except Exception:
                        pass
                p["sfx"] = cues[:2]
            data["parts"] = parts
            data["story"] = " ".join(p["text"].strip() for p in parts)
            data.setdefault("cast", [])
            data.setdefault("keywords", ["dark foggy forest night", "abandoned house dark"])
            return data
        except Exception as e:
            print("JSON parse fail, retry:", e)
    raise RuntimeError("Story generate nahi hui")


# ---------------------------------------------------------------- 2. AWAAZ (har scene alag mood me)
_gemini_tts_ok = [USE_GEMINI_TTS]


def gemini_tts(text, mood, out_wav):
    """Gemini TTS: style prompt ke saath, emotion wali awaaz. True = ban gayi."""
    style = TTS_STYLE.get(mood, TTS_STYLE["calm"])
    body = {
        "contents": [{"role": "user",
                      "parts": [{"text": text, "speechMetadata": {"style": style}}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"voice": TTS_VOICE}}},
    }
    for model in TTS_MODELS:
        for attempt in range(2):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": GEMINI_KEY,
                             "content-type": "application/json"},
                    json=body, timeout=180)
            except Exception as e:
                print("tts error:", e)
                break
            if r.status_code == 429:
                print(model, "rate limit, 30s ruk raha hoon")
                time.sleep(30)
                continue
            if r.status_code != 200:
                print(model, "tts", r.status_code, r.text[:200])
                break
            try:
                inline = r.json()["candidates"][0]["content"]["parts"][0]
                inline = inline.get("inlineData") or inline.get("inline_data")
                mime = (inline.get("mimeType") or inline.get("mime_type") or "").lower()
                raw = base64.b64decode(inline["data"])
                tmp = W / "tts_raw.bin"
                tmp.write_bytes(raw)
                if "wav" in mime:
                    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp),
                         "-ar", "44100", "-ac", "1", str(out_wav)])
                else:  # raw PCM (audio/L16;rate=24000)
                    m = re.search(r"rate=(\d+)", mime)
                    rate = m.group(1) if m else "24000"
                    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le",
                         "-ar", rate, "-ac", "1", "-i", str(tmp),
                         "-ar", "44100", str(out_wav)])
                if duration(out_wav) > 0.5:
                    return True
            except Exception as e:
                print(model, "tts parse fail:", e)
            break
    return False


async def _edge(text, rate, pitch, path):
    import edge_tts
    await edge_tts.Communicate(text, "hi-IN-SwaraNeural", rate=rate, pitch=pitch).save(path)


def edge_or_gtts(text, mood, out_wav):
    m = MOOD.get(mood, MOOD["calm"])
    mp3 = str(W / "tts_fallback.mp3")
    try:
        asyncio.run(_edge(text, m["rate"], m["pitch"], mp3))
        if os.path.getsize(mp3) < 1000:
            raise RuntimeError("empty audio")
    except Exception as e:
        print("edge-tts fail, gTTS fallback:", e)
        from gtts import gTTS
        gTTS(text, lang="hi").save(mp3)
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3,
         "-ar", "44100", "-ac", "1", str(out_wav)])


def make_voice(parts):
    """Har part ki awaaz alag banti hai, phir sab jud jaati hai.
    Return: (voice.wav path, har part ka (start, awaaz_dur, pura_dur))"""
    raws, pauses = [], []
    for i, p in enumerate(parts):
        wav = W / f"vr_{i}.wav"
        ok = False
        if _gemini_tts_ok[0]:
            ok = gemini_tts(p["text"], p["mood"], wav)
            if not ok:
                print(f"Part {i+1}: Gemini TTS nahi chali, Edge awaaz use ho rahi hai")
                _gemini_tts_ok[0] = False  # baaki parts me time waste na ho
            else:
                print(f"Part {i+1}: Gemini TTS ok ({p['mood']})")
                time.sleep(6)
        if not ok:
            edge_or_gtts(p["text"], p["mood"], wav)
        raws.append(wav)
        pauses.append(MOOD[p["mood"]]["pause"])
    durs = [duration(w) for w in raws]

    # Short video ki limit (3 min) ke andar rakhne ke liye zaroorat padne par thoda tez
    budget = 176 - 2.5 - sum(pauses)
    if sum(durs) > budget:
        f = min(sum(durs) / budget, 1.3)
        print(f"Awaaz {f:.2f}x tez ki ja rahi hai (length limit)")
        for i, w in enumerate(raws):
            fast = W / f"vf_{i}.wav"
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(w),
                 "-af", f"atempo={f:.3f}", str(fast)])
            raws[i] = fast
        durs = [duration(w) for w in raws]

    padded = []
    for i, w in enumerate(raws):
        out = W / f"vpad_{i}.wav"
        fx = MOOD_FX.get(parts[i]["mood"], MOOD_FX["calm"])
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(w),
             "-af", f"apad=pad_dur={pauses[i]},{fx},alimiter=limit=0.95",
             "-ar", "44100", "-ac", "1", str(out)])
        padded.append(out)
    lst = W / "alist.txt"
    lst.write_text("\n".join(f"file '{p.name}'" for p in padded))
    voice = W / "voice.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(lst), "-c", "copy", str(voice)])

    timeline, t = [], 0.7  # voice 0.7s late shuru hoti hai
    for i in range(len(parts)):
        full = durs[i] + pauses[i]
        timeline.append((t, durs[i], full))
        t += full
    return str(voice), timeline


# ---------------------------------------------------------------- 3. SUBTITLES
def srt_time(t):
    ms = int(t * 1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


def make_subs(parts, timeline):
    lines, n = [], 1
    for p, (start, adur, _) in zip(parts, timeline):
        sentences = [s.strip() for s in re.split(r"[।.?!\n]+", p["text"]) if s.strip()]
        chunks = []
        for s in sentences:
            words = s.split()
            for i in range(0, len(words), 5):
                chunks.append(" ".join(words[i:i + 5]))
        total = sum(len(c) for c in chunks) or 1
        t = start
        for c in chunks:
            d = adur * len(c) / total
            lines.append(f"{n}\n{srt_time(t)} --> {srt_time(t + d)}\n{c}\n")
            n += 1
            t += d
    (W / "subs.srt").write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------- 4A. CARTOON VISUALS + ANIMATION
def scene_prompt(part, cast):
    looks = []
    for cid in part.get("characters", []):
        for c in cast:
            if c.get("id") == cid and c.get("look"):
                looks.append(f"{cid}: {c['look']}")
    chars = (" Characters: " + "; ".join(looks) + ".") if looks else ""
    return f"{part['image_prompt']}.{chars}"


def gen_image(prompt, path, seed):
    full = f"{prompt} {STYLE}"
    q = quote(full[:1100])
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


def fetch_cartoon_images(parts, cast):
    seed0 = random.randint(1, 10**6)  # same seed = style zyada milta-julta
    imgs = []
    for i, p in enumerate(parts):
        path = W / f"img_{i}.jpg"
        ok = gen_image(scene_prompt(p, cast), path, seed0)
        imgs.append(path if ok else None)
        print(f"Image {i+1}/{len(parts)}:", "ok" if ok else "FAIL")
        # bina key ke Pollinations 15 sec me 1 request allow karta hai
        time.sleep(3 if POLL_KEY else 16)
    good = [x for x in imgs if x]
    if not good:
        return []
    last = good[0]
    for i in range(len(imgs)):
        if imgs[i]:
            last = imgs[i]
        else:
            imgs[i] = last
    return imgs


FOCI = [(0.5, 0.45), (0.25, 0.35), (0.75, 0.4), (0.5, 0.8), (0.3, 0.65), (0.7, 0.65)]


def shot_motion(mood, frames, scene_idx, k):
    """Ek shot ka camera: kisi khaas point (chehra/cheez) par zoom, pull-out ya drift."""
    fx, fy = FOCI[(scene_idx * 2 + k) % len(FOCI)]
    intense = mood in ("scared", "shock")
    zmax = 1.5 if intense else 1.38 if mood == "tense" else 1.28
    step = (zmax - 1.0) / frames
    amp = 9 if intense else 4 if mood == "tense" else 0
    shake = (f"+{amp}*sin(on*1.9)", f"+{amp}*cos(on*2.3)") if amp else ("", "")
    mode = (scene_idx + k) % 3
    if mode == 0:     # focus point par zoom in
        z = f"min(zoom+{step:.6f},{zmax})"
        x = f"(iw-iw/zoom)*{fx}{shake[0]}"
        y = f"(ih-ih/zoom)*{fy}{shake[1]}"
    elif mode == 1:   # focus point se pull out
        z = f"if(lte(on,1),{zmax},max(zoom-{step:.6f},1.0))"
        x = f"(iw-iw/zoom)*{fx}{shake[0]}"
        y = f"(ih-ih/zoom)*{fy}{shake[1]}"
    else:             # side drift
        z = "1.22"
        x = f"(iw-iw/zoom)*(on/{frames})" if (scene_idx + k) % 2 == 0 else f"(iw-iw/zoom)*(1-on/{frames})"
        y = f"(ih-ih/zoom)*{fy}{shake[1]}"
    return f"z='{z}':x='{x}':y='{y}'"


def build_cartoon_track(images, parts, durs):
    """Har scene ko 4 sec ke chhote shots me todta hai (alag alag camera angle = cuts)."""
    segs = []
    for i, (img, p, d) in enumerate(zip(images, parts, durs)):
        n = max(1, round(d / 4.0))
        sd = d / n
        for k in range(n):
            frames = max(int(sd * 30), 30)
            zp = shot_motion(p["mood"], frames, i, k)
            fades = ""
            if k == 0:
                fades += "fade=t=in:st=0:d=0.25,"
            if k == n - 1:
                fades += f"fade=t=out:st={sd-0.25:.2f}:d=0.25,"
            vf = (f"scale=1620:2880:flags=lanczos,"
                  f"zoompan={zp}:d={frames}:s=1080x1920:fps=30,"
                  f"eq=contrast=1.08:brightness=-0.03,{fades}"
                  f"vignette=PI/4,format=yuv420p")
            out = W / f"seg_{i}_{k}.mp4"
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(img), "-vf", vf,
                 "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "22", str(out)])
            segs.append(out)
    lst = W / "list.txt"
    lst.write_text("\n".join(f"file '{s.name}'" for s in segs))
    raw = W / "video_raw.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(lst), "-c", "copy", str(raw)])
    return raw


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


# ---------------------------------------------------------------- 5. SOUND DESIGN (ambience + SFX)
def scene_audio(i, d, part, lead, adur, out):
    """Ek scene ki awaazein: ambience + sfx cues. Return: (flash_times_in_scene,)"""
    comps = [(n, 0, SFX[n][3] * (0.15 if part["ambience"] == "silence" else 1.0))
             for n in AMBIENCE.get(part["ambience"], [])]
    if part["ambience"] == "silence":
        comps = [("hum", 0, 0.12)]
    cues = list(part["sfx"])
    # zaroori awaazein khud jod do
    names = [c["name"] for c in cues]
    if part["mood"] == "shock" and not any(n in FLASH_CUES for n in names):
        cues.append({"name": "stinger", "at": 0.0})
    if part["mood"] in ("tense", "scared") and "heartbeat" not in names and len(cues) < 3:
        cues.append({"name": "heartbeat", "at": 0.0})
    flashes = []
    inputs, chains = [], []
    k = 0
    for name, delay, vol in comps:
        src, af, _, _ = SFX[name]
        inputs += ["-f", "lavfi", "-i", src.format(D=f"{d:.2f}")]
        chains.append(f"[{k}:a]{af.format(D=f'{d:.2f}')},volume={vol}[a{k}]")
        k += 1
    for c in cues:
        name = c["name"]
        src, af, clen, vol = SFX[name]
        start = lead + c["at"] * adur
        length = min(clen, max(0.5, d - start))
        inputs += ["-f", "lavfi", "-i", src.format(D=f"{length:.2f}")]
        ms = int(start * 1000)
        chains.append(f"[{k}:a]{af.format(D=f'{length:.2f}')},adelay={ms}|{ms},volume={vol}[a{k}]")
        if name in FLASH_CUES:
            flashes.append(start)
        k += 1
    if k == 0:
        inputs += ["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=mono:d={d:.2f}"]
        chains.append("[0:a]volume=0[a0]")
        k = 1
    mix = "".join(f"[a{j}]" for j in range(k))
    graph = (";".join(chains) + f";{mix}amix=inputs={k}:normalize=0:duration=longest,"
             f"apad=whole_dur={d:.3f},atrim=0:{d:.3f},"
             f"afade=t=in:d=0.2,afade=t=out:st={max(d-0.2,0):.3f}:d=0.2[out]")
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", graph,
         "-map", "[out]", "-ar", "44100", "-ac", "2", str(out)])
    return flashes


def build_sfx_track(parts, timeline, durs):
    """Sab scenes ki awaazein jod kar ek track. Return: (path, flash_times, rain_spans)"""
    files, flashes, rain = [], [], []
    gstart = 0.0
    for i, (p, d) in enumerate(zip(parts, durs)):
        out = W / f"sfx_{i}.wav"
        lead = 0.7 if i == 0 else 0.0
        fl = scene_audio(i, d, p, lead, timeline[i][1], out)
        flashes += [gstart + t for t in fl]
        if p["ambience"] == "rain":
            rain.append((gstart, gstart + d))
        files.append(out)
        gstart += d
    lst = W / "slist.txt"
    lst.write_text("\n".join(f"file '{f.name}'" for f in files))
    track = W / "sfx_track.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(lst), "-c", "copy", str(track)])
    return str(track), flashes, rain


def get_music(total):
    mp3s = glob.glob("music/*.mp3")
    if mp3s:
        return random.choice(mp3s)
    out = W / "drone.wav"
    run(["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", f"sine=frequency=55:duration={total}",
         "-f", "lavfi", "-i", f"anoisesrc=color=brown:amplitude=0.4:duration={total}",
         "-f", "lavfi", "-i", f"sine=frequency=82:duration={total}",
         "-filter_complex",
         "[0:a]volume=0.5[a];[1:a]lowpass=f=300[b];"
         "[2:a]tremolo=f=0.3:d=0.6,volume=0.25[c];"
         "[a][b][c]amix=inputs=3:normalize=0,lowpass=f=400",
         "-ac", "2", str(out)])
    return str(out)


# ---------------------------------------------------------------- 6. FINAL (overlays: kohra, baarish, bijli)
def final_video(raw, voice, sfx_track, music, total, flashes=(), rain=()):
    style = ("FontName=Noto Sans Devanagari,FontSize=20,Bold=1,"
             "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
             "Outline=2,Alignment=2,MarginV=90")
    flash_expr = "+".join(f"if(between(t,{t:.2f},{t+0.14:.2f}),0.55,0)" for t in flashes) or "0"
    fog = (f"color=c=0x808080:s=135x240:r=15:d={total:.2f},noise=alls=100:allf=u,"
           f"format=gray,gblur=sigma=3,eq=contrast=14:brightness=-0.3,"
           f"scroll=horizontal=0.004:vertical=0.0015,scale=1080:1920:flags=bicubic,"
           f"format=gbrp")
    inputs = ["-i", str(raw), "-i", voice, "-i", sfx_track,
              "-stream_loop", "-1", "-i", music,
              "-f", "lavfi", "-i", fog]
    vg = (f"[0:v]noise=alls=6:allf=t,"
          f"eq=brightness='0.012*sin(t*31)+{flash_expr}':eval=frame,format=gbrp[v0];"
          f"[v0][4:v]blend=all_mode=screen:all_opacity=0.35:shortest=1[v1]")
    last = "v1"
    if rain:
        rain_src = (f"color=c=0x808080:s=270x480:r=30:d={total:.2f},noise=alls=100:allf=u,"
                    f"format=gray,gblur=sigma=0.3:sigmaV=14,eq=contrast=10:brightness=-0.3,"
                    f"scroll=vertical=-0.05,scale=1080:1920:flags=bicubic,format=gbrp")
        inputs += ["-f", "lavfi", "-i", rain_src]
        en = "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in rain)
        vg += (f";[v1][5:v]blend=all_mode=screen:all_opacity=0.3:"
               f"enable='{en}':shortest=1[v2]")
        last = "v2"
    vg += f";[{last}]subtitles={W}/subs.srt:force_style='{style}'[v]"
    ag = (f"[1:a]adelay=700|700,volume=1.5[vo];"
          f"[2:a]volume=0.95[sx];"
          f"[3:a]volume=0.10,afade=t=in:d=2,afade=t=out:st={total-2:.2f}:d=2[m];"
          f"[vo][sx][m]amix=inputs=3:duration=longest:normalize=0,"
          f"alimiter=limit=0.95[a]")
    out = OUT / "video.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs,
         "-filter_complex", vg + ";" + ag, "-map", "[v]", "-map", "[a]",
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
    print("Title:", data["title"], "| scenes:", len(data["parts"]))

    voice, timeline = make_voice(data["parts"])
    make_subs(data["parts"], timeline)
    # video ka total = shuru 0.7s + sab parts + ant 1.8s
    total = timeline[-1][0] + timeline[-1][2] + 1.8
    print(f"Total length: {total:.1f}s")

    durs = [t[2] for t in timeline]
    durs[0] += 0.7
    durs[-1] += 1.8
    sfx_track, flashes, rain = build_sfx_track(data["parts"], timeline, durs)

    raw = None
    if VISUAL_MODE == "cartoon":
        images = fetch_cartoon_images(data["parts"], data["cast"])
        if images:
            raw = build_cartoon_track(images, data["parts"], durs)
        else:
            print("Cartoon images nahi bani, stock video fallback use ho raha hai")
    if raw is None:
        clips = fetch_clips(data["keywords"])
        print("Clips mile:", len(clips))
        raw = build_video_track(clips, total)

    music = get_music(total)
    video = final_video(raw, voice, sfx_track, music, total, flashes, rain)
    print("Video ready:", video, f"({total:.1f}s)")

    if UPLOAD:
        upload(video, data)
    else:
        print("UPLOAD=false, isliye upload skip. Video 'out' artifact me hai.")
