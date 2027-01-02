"""45-48s 9:16 kinetic thriller: vibe-coded app gets hacked then locked down.

Run:
    python -m cutflow.explainer.hack_thriller_reel
"""
from __future__ import annotations

import asyncio, math, shutil, subprocess, wave, json, sys, random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 60
WHITE = (255, 255, 255)
BG = (251, 252, 253)
INK = (17, 24, 39)
MUTED = (107, 114, 128)

# accents
COBALT = (37, 99, 235)
CRIMSON = (220, 38, 38)
ORANGE = (234, 88, 12)
MAGENTA = (190, 18, 60)
AMBER = (217, 119, 6)
EMERALD = (5, 150, 105)
SKY = (14, 165, 233)

ACTS = [
    {"name":"SHIPPED IN ONE NIGHT","hud_left":"LAUNCH","hud_right":"00:00","accent":COBALT},
    {"name":"1. LEAKED KEY","hud_left":"THREAT 1/3","hud_right":"00:08","accent":CRIMSON},
    {"name":"2. RUNAWAY BILL","hud_left":"THREAT 2/3","hud_right":"00:19","accent":ORANGE},
    {"name":"3. FAKE $0 CHECKOUT","hud_left":"THREAT 3/3","hud_right":"00:31","accent":MAGENTA},
    {"name":"REWIND. FIX ALL 3.","hud_left":"PAUSE","hud_right":"REWIND","accent":AMBER},
    {"name":"3-SHIELD LOCKDOWN","hud_left":"FIXED 3/3","hud_right":"LOCKED","accent":EMERALD},
    {"name":"SEND TO A BUILDER","hud_left":"SAFE","hud_right":"SAFE","accent":EMERALD},
]

TERMINAL = [
    ("> Deploying PayMate.app... LIVE", "watch what hackers hit first"),
    ("> git push  (included .env)", "key exposed in public repo"),
    ("> POST /api/ai  (10,000 req/min)", "no limit ? bill hits $4,200"),
    ("> body: { price: 0 }  ->  200 OK", "server trusted the browser"),
    ("> Rewinding to clean deploy...", "locking all 3 holes"),
    ("1. Secrets in server env", "2. Rate limit 60/min  3. Verify price backend"),
    ("> Follow @carnoba_dev", "next: 6 bad vs pro prompts"),
]

TTS = [
    "You ship your vibe-coded app at midnight. Forty-five seconds later, it's already getting wrecked.",
    "First, you pushed a secret API key to GitHub. Scanners find it in seconds, and strangers own your account.",
    "Second, no rate limits. Bots hammer your AI endpoint all night, and your bill rockets past four thousand dollars.",
    "Third, your app trusts the browser price. One edit in dev tools turns forty-nine dollars into zero, and unlocks everything free.",
    "Now rewind. Three tiny fixes stop all of it cold.",
    "One, keep secrets strictly on the server. Two, cap requests with rate limits. Three, calculate every price on the backend.",
    "Share this with a friend shipping this week, and follow for the next breakdown.",
]

# ---------- helpers ----------
def clamp01(x): return max(0.0, min(1.0, float(x)))
def lerp(a,b,t): return a + (b-a)*t

def ease_out(t): t=clamp01(t); return 1-(1-t)*(1-t)
def ease_in_out_cubic(t):
    t=clamp01(t); return 4*t*t*t if t<0.5 else 1-pow(-2*t+2,3)/2
def ease_out_expo(t):
    t=clamp01(t); return 1 if t>=1 else 1-pow(2,-10*t)
def ease_out_back(t,s=1.65):
    t=clamp01(t)-1; return 1+(s+1)*t*t*t + s*t*t
def spring(t,stiffness=180.0,damping=14.0,mass=1.0):
    t=max(0.0,float(t))
    w0=math.sqrt(max(stiffness,0.01)/max(mass,0.01))
    z=damping/(2*math.sqrt(max(stiffness*mass,0.01)))
    if z>=1: return 1-math.exp(-w0*t)
    wd=w0*math.sqrt(1-z*z)
    return 1-math.exp(-z*w0*t)*(math.cos(wd*t)+(z*w0/wd)*math.sin(wd*t))

def cam_shake(local, impact_t, dur=0.2, mag=8.0):
    dt=local-impact_t
    if dt<0 or dt>dur: return 0.0,0.0
    k=1-dt/dur
    return math.sin(dt*95)*mag*k, math.cos(dt*120)*mag*0.6*k

def rr(d, box, r, fill=None, outline=None, width=1):
    x0,y0,x1,y1 = box
    if x1<x0: x0,x1=x1,x0
    if y1<y0: y0,y1=y1,y0
    if x1-x0<1 or y1-y0<1: return
    d.rounded_rectangle([x0,y0,x1,y1], radius=r, fill=fill, outline=outline, width=width)

def shadow_box(img, box, r=24, fill=(255,255,255,255), outline=None, width=4, shadow=(17,24,39,35), off=(8,8), blur=8):
    x0,y0,x1,y1=[int(v) for v in box]
    pad=40
    layer=Image.new("RGBA",(x1-x0+pad*2, y1-y0+pad*2+40),(0,0,0,0))
    ld=ImageDraw.Draw(layer)
    ld.rounded_rectangle([pad+off[0],pad+off[1],pad+off[0]+(x1-x0),pad+off[1]+(y1-y0)], radius=r, fill=shadow)
    layer=layer.filter(__import__("PIL.ImageFilter",fromlist=["GaussianBlur"]).GaussianBlur(blur))
    img.alpha_composite(layer,(x0-pad,y0-pad))
    d=ImageDraw.Draw(img,"RGBA")
    rr(d,[x0,y0,x1,y1],r,fill=fill,outline=outline,width=width)
    return d

def _font(size, bold=False):
    cands = [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf"] if bold else [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf"]
    for c in cands:
        if Path(c).exists():
            return ImageFont.truetype(c, size=size)
    return ImageFont.load_default()

def F():
    return {"big":_font(82,True),"mid":_font(54,True),"body":_font(38,False),"bodyb":_font(38,True),"small":_font(30,False),"smallb":_font(30,True),"mono":_font(34,False),"monob":_font(36,True),"tiny":_font(24,True)}

def tw(d,text,font):
    b=d.textbbox((0,0),text,font=font); return b[2]-b[0], b[3]-b[1]

def ffmpeg():
    here = Path(__file__).resolve()
    for c in [here.parents[2] / "bin" / "ffmpeg.exe", here.parents[2] / "bin" / "ffmpeg"]:
        if c.exists(): return str(c)
    return shutil.which("ffmpeg") or "ffmpeg"


# ---------- TTS / audio ----------
async def _synth_one(text, out_mp3, voice, rate, pitch):
    from edge_tts import Communicate
    comm = Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await comm.save(str(out_mp3))

def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / wf.getframerate()

def wav_rms_envelope(path: Path, fps=FPS):
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate(); n = wf.getnframes(); ch = wf.getnchannels()
        data = np.frombuffer(wf.readframes(n), dtype=np.int16)
    if ch > 1: data = data.reshape(-1, ch).mean(axis=1)
    data = data.astype(np.float32) / 32768.0
    win = max(1, sr // fps)
    nframes = int(math.ceil(len(data) / win))
    rms = np.zeros(nframes, dtype=np.float32)
    for i in range(nframes):
        seg = data[i*win:(i+1)*win]
        if len(seg): rms[i] = float(np.sqrt(np.mean(seg*seg)))
    mx = float(rms.max()) if len(rms) else 0.0
    if mx > 0: rms = rms / mx
    return rms

def synth_segments(segments, voice_dir: Path, rate="+14%"):
    voice_dir.mkdir(parents=True, exist_ok=True)
    out=[]
    for i, seg in enumerate(segments):
        mp3 = voice_dir / f"seg_{i:02d}.mp3"
        wav = mp3.with_suffix('.wav')
        if not wav.exists():
            if not mp3.exists() or mp3.stat().st_size < 1000:
                last=None
                for attempt in range(5):
                    try:
                        asyncio.run(_synth_one(seg['spoken'], mp3, "en-US-AndrewMultilingualNeural", rate, "+0Hz"))
                        if mp3.exists() and mp3.stat().st_size > 1000: break
                    except Exception as e:
                        last=e
                        import time as _t; _t.sleep(2+attempt)
                if not mp3.exists() or mp3.stat().st_size < 1000:
                    raise RuntimeError(f"TTS failed for segment {i}: {last}")
            af = ("silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.03,"
                  "areverse,silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.05,areverse")
            subprocess.run([ffmpeg(),"-nostdin","-v","error","-y","-i",str(mp3),"-af",af,"-ar","48000","-ac","2",str(wav)], check=True)
        out.append({**seg, "mp3":str(mp3), "wav":str(wav), "tts_dur": wav_duration(wav)})
    return out

def make_bed(path: Path, duration: float, sr=48000):
    n=int(duration*sr)+sr
    t=np.arange(n)/sr
    sig=np.zeros(n,dtype=np.float32)
    # base pulse
    bpm=118; beat=60/bpm
    for i in range(int(duration/beat)+2):
        bt=i*beat; bi=int(bt*sr); duri=int(0.09*sr)
        if bi+duri>=n: break
        tt=np.arange(duri)/sr
        freq=440 if i%4 in (0,2) else 554.37
        note=np.sin(2*np.pi*freq*tt)*np.exp(-tt*18)
        sig[bi:bi+duri]+=note*0.12
        if i%4==0:
            durb=int(0.18*sr)
            if bi+durb<n:
                tt2=np.arange(durb)/sr
                bass=np.sin(2*np.pi*110*tt2)*np.exp(-tt2*10)
                sig[bi:bi+durb]+=bass*0.10
    # tension ticks for mid section (simple overlay)
    sig += 0.008*np.sin(2*np.pi*220*t) * (0.6+0.4*np.sin(2*np.pi*0.25*t))
    sig=np.clip(sig,-1,1)
    stereo=np.stack([sig,sig],axis=1)
    pcm=(stereo*32767).astype(np.int16)
    with wave.open(str(path),'wb') as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes(pcm.tobytes())

def make_sfx_wav(path: Path, events, duration: float, sr=48000):
    n=int(duration*sr)+sr
    audio=np.zeros((n,2),dtype=np.float32)
    def add_tone(t,freq,dur,vol=0.2,kind='sine'):
        i0=int(t*sr); i1=min(n,i0+int(dur*sr))
        if i1<=i0: return
        tt=np.arange(i1-i0)/sr
        sig=np.random.uniform(-1,1,size=len(tt)) if kind=='noise' else np.sin(2*np.pi*freq*tt)
        env=np.exp(-tt*max(8,1/max(dur,0.01)))
        audio[i0:i1,0]+=sig*env*vol; audio[i0:i1,1]+=sig*env*vol
    for t,kind in events:
        if kind in ('pop','deploy_pop'): add_tone(t,520,0.08,0.18)
        elif kind in ('type','key_clack'): add_tone(t,1800,0.02,0.05,'noise')
        elif kind in ('crack','glass_crack','stamp_slam','heavy_vault_clunk','gate_thud'): add_tone(t,120,0.12,0.22,'noise'); add_tone(t,420,0.10,0.12)
        elif kind in ('scan','radar_ping'): add_tone(t,1400,0.08,0.10); add_tone(t+0.05,900,0.08,0.08)
        elif kind in ('alarm','alarm_rise','rapid_tick'): add_tone(t,900,0.05,0.09,'noise')
        elif kind in ('glitch','glitch_zap'): add_tone(t,300,0.06,0.16,'noise'); add_tone(t+0.02,1200,0.04,0.10,'noise')
        elif kind in ('rewind','rewind_zip'): 
            for j in range(6): add_tone(t+j*0.03, 900-j*90, 0.05, 0.08)
        elif kind in ('lock','shield_lock_chime'):
            add_tone(t,660,0.16,0.12); add_tone(t+0.06,990,0.14,0.10)
        elif kind in ('ricochet','ricochet_ping'): add_tone(t,1200,0.04,0.10,'noise')
        elif kind in ('chime','sparkle_chime','confetti_chime','button_click'):
            add_tone(t,880,0.18,0.12); add_tone(t+0.05,1320,0.16,0.10)
        elif kind in ('whoosh','whip_whoosh'): add_tone(t,260,0.12,0.10,'noise')
    audio=np.clip(audio,-1,1)
    pcm=(audio*32767).astype(np.int16)
    with wave.open(str(path),'wb') as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes(pcm.tobytes())

def loudnorm(in_wav: Path, out_wav: Path):
    cmd=[ffmpeg(),"-nostdin","-v","error","-y","-i",str(in_wav),"-af","loudnorm=I=-14:TP=-1.8:LRA=11:print_format=json","-f","null","-"]
    p=subprocess.run(cmd,capture_output=True,text=True)
    # parse last json block
    txt=p.stderr + "\n" + p.stdout
    js=None
    for m in range(len(txt)-1,-1,-1):
        if txt[m]=='}':
            # find matching
            depth=0
            for k in range(m,-1,-1):
                if txt[k]=='}': depth+=1
                elif txt[k]=='{': depth-=1
                if depth==0:
                    try:
                        js=json.loads(txt[k:m+1]); break
                    except: pass
            if js: break
    if not js:
        # fallback simple loudnorm
        subprocess.run([ffmpeg(),"-nostdin","-v","error","-y","-i",str(in_wav),"-af","loudnorm=I=-14:TP=-1.8:LRA=11","-ar","48000","-ac","2",str(out_wav)], check=True)
        return
    filt=("loudnorm=I=-14:TP=-1.8:LRA=11:measured_I={}:measured_TP={}:measured_LRA={}:measured_thresh={}:offset={}:linear=true:print_format=summary".format(
        js['input_i'], js['input_tp'], js['input_lra'], js['input_thresh'], js['target_offset']))
    subprocess.run([ffmpeg(),"-nostdin","-v","error","-y","-i",str(in_wav),"-af",filt,"-ar","48000","-ac","2",str(out_wav)], check=True)

def mix_audio(seg_wavs, bed_wav: Path, sfx_wav: Path, out_mp3: Path, total_dur: float):
    inputs=["-i", str(bed_wav), "-i", str(sfx_wav)]
    filters=["[0:a]volume=-24dB[bed]","[1:a]volume=-16dB[sfx]"]
    mix_inputs=["[bed]","[sfx]"]
    for i,(w,start) in enumerate(seg_wavs):
        inputs += ["-i", str(w)]
        delay_ms = int(start*1000)
        filters.append(f"[{i+2}:a]adelay={delay_ms}|{delay_ms},volume=1.0[v{i}]")
        mix_inputs.append(f"[v{i}]")
    filters.append(f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=longest:normalize=0[mix]")
    filter_complex = ";".join(filters)
    cmd=[ffmpeg(),"-nostdin","-v","error","-y",*inputs,"-filter_complex",filter_complex,"-map","[mix]","-t",f"{total_dur:.3f}","-ar","48000","-ac","2","-c:a","pcm_s16le", str(out_mp3.with_suffix('.tmp.wav'))]
    subprocess.run(cmd, check=True)
    loudnorm(out_mp3.with_suffix('.tmp.wav'), out_mp3.with_suffix('.wav'))
    subprocess.run([ffmpeg(),"-nostdin","-v","error","-y","-i",str(out_mp3.with_suffix('.wav')),"-c:a","libmp3lame","-b:a","192k",str(out_mp3)], check=True)


# ---------- visual ----------
def make_canvas():
    img = Image.new("RGBA",(W,H),BG+(255,))
    d = ImageDraw.Draw(img, "RGBA")
    # ultra-faint dot grid
    for y in range(0,H,44):
        for x in range(0,W,44):
            d.ellipse([x-1,y-1,x+1,y+1], fill=(17,24,39,8))
    # subtle top wash (very light)
    for y in range(0,260):
        a = int(10 * (1-y/260))
        d.line([(0,y),(W,y)], fill=(37,99,235,a))
    return img

def draw_header(d, fnt, act_idx, act, local, global_t):
    # watermark
    d.text((68,72), "@carnoba_dev", font=fnt["small"], fill=(120,130,145,120))
    # progress pills (4 act segments)
    # map 7 acts into 4 segments: [0],[1,2,3],[4,5],[6]
    seg_map = [0,1,1,1,2,2,3]
    seg = seg_map[act_idx]
    x=68; y=118; w=210; h=16; gap=16
    for i in range(4):
        col = (229,231,235,255)
        d.rounded_rectangle([x,y,x+w,y+h], radius=8, fill=col)
        fill_col = act['accent'] if i <= seg else None
        if i < seg:
            d.rounded_rectangle([x,y,x+w,y+h], radius=8, fill=act['accent']+(255,))
        elif i == seg:
            # smooth fill by local progress
            prog = clamp01((act_idx/7) + (local/max(0.01,1.0))*0.12)
            # simpler: fill by act within segment
            seg_acts = [ [0],[1,2,3],[4,5],[6] ][i]
            pos = seg_acts.index(act_idx)
            frac = (pos + clamp01(local/act['dur'])) / len(seg_acts)
            d.rounded_rectangle([x,y,x+int(w*frac),y+h], radius=8, fill=act['accent']+(255,))
        x += w+gap
    # right stopwatch badge
    # ticking 00:00 -> 00:45 across acts 0-6, turns SAFE in act 6
    total = 45.0
    # global_t mapped
    tsec = min(total, max(0.0, global_t))
    if act_idx >= 6 and local > 0.5:
        label = "SAFE"
        bg = (220,252,231,255); fg=(5,150,105,255); bd=(5,150,105,255)
    else:
        mm = int(tsec//60); ss = int(tsec%60)
        label = f"{mm:02d}:{ss:02d}"
        # red ticking when threats
        if 1 <= act_idx <= 3:
            bg=(254,226,226,255); fg=(220,38,38,255); bd=(220,38,38,255)
        elif act_idx == 0:
            bg=(254,226,226,255) if local>2.8 else (219,234,254,255)
            fg=(220,38,38,255) if local>2.8 else (37,99,235,255)
            bd=fg
        elif act_idx == 4:
            bg=(254,243,199,255); fg=(180,83,9,255); bd=fg
        else:
            bg=(220,252,231,255); fg=(5,150,105,255); bd=fg
    bw=150; bh=44; bx=W-68-bw; by=108
    rr(d,[bx,by,bx+bw,by+bh],14,fill=bg,outline=bd,width=2)
    tw_,th_ = tw(d,label,fnt["smallb"])
    d.text((bx+(bw-tw_)/2, by+(bh-th_)/2-2), label, font=fnt["smallb"], fill=fg)
    # title
    title = act['name']
    # wrap not needed
    tx=68; ty=180
    d.text((tx,ty), title, font=fnt["big"], fill=INK+(255,))
    bb = d.textbbox((tx,ty), title, font=fnt["big"])
    bar_y = bb[3] + 14
    d.rounded_rectangle([tx, bar_y, tx+220, bar_y+8], radius=4, fill=act['accent']+(255,))
    return bb[3], bar_y

def draw_terminal(img, fnt, line1, line2, accent, local):
    x0,y0,x1,y1 = 68,1345,1012,1545
    shadow_box(img,[x0,y0,x1,y1],r=24,fill=(17,24,39,255),outline=accent+(255,),width=4,shadow=(17,24,39,28),off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    # prompt line typewriter
    n1 = max(0, int(local*42))
    n2 = max(0, int((local-0.6)*36))
    s1 = line1[:n1]
    s2 = line2[:max(0,n2)]
    d.text((x0+28, y0+34), s1, font=fnt["mono"], fill=(110,231,183,255))
    # cursor
    if int(local*2) % 2 == 0:
        cx = x0+28 + tw(d,s1,font=fnt["mono"])[0] + 4
        d.rectangle([cx, y0+36, cx+10, y0+72], fill=(110,231,183,220))
    d.text((x0+28, y0+112), s2, font=fnt["mono"], fill=(203,213,225,255))

def draw_mascot(img, fnt, t, act_idx, amp, local):
    cx, cy = 150, 1245
    bob = math.sin(t*2.6)*4
    hop = abs(math.sin(t*2.8))*5*(0.3+0.7*amp)
    # reaction hops
    if act_idx in (5,6): hop += 6*math.exp(-((local%0.8)-0.2)**2*30)
    if act_idx in (1,2,3): hop += 2*math.sin(t*4)
    cy += bob - hop
    d = ImageDraw.Draw(img,'RGBA')
    # shadow
    shw = 52 + hop*0.8
    sha = max(18,int(38-hop*1.5))
    d.ellipse([cx-shw,1288,cx+shw,1310], fill=(17,24,39,sha))
    # dashed ground track
    for gx in range(70,240,18):
        d.line([(gx,1296),(gx+10,1296)], fill=(17,24,39,50), width=2)
    # legs
    leg = 2*math.sin(t*2.6)
    d.line([(cx-16-leg,cy+54),(cx-16,1288)], fill=(17,24,39,255), width=5)
    d.line([(cx+16+leg,cy+54),(cx+16,1288)], fill=(17,24,39,255), width=5)
    # arm wave
    wave = math.sin(t*4.2)*10
    d.line([(cx+58,cy+8),(cx+92,cy-20+wave)], fill=(17,24,39,255), width=5)
    d.ellipse([cx+88,cy-28+wave,cx+104,cy-12+wave], fill=(255,255,255,255), outline=(17,24,39,255), width=3)
    # body
    rr(d,[cx-58,cy-54,cx+58,cy+58],22,fill=(255,255,255,255),outline=(17,24,39,255),width=4)
    rr(d,[cx-42,cy-32,cx+42,cy+20],14,fill=(243,244,246,255),outline=(17,24,39,255),width=2)
    # eyes by act
    look = -3 + 1.2*math.sin(t*1.5)
    if act_idx in (1,2,3):
        # surprised O O
        for ex in (-18,18):
            d.ellipse([cx+ex-9,cy-18,cx+ex+9,cy], fill=(255,255,255,255), outline=(17,24,39,255), width=2)
            d.ellipse([cx+ex-3,cy-12+look,cx+ex+3,cy-6+look], fill=(17,24,39,255))
        # sweat drop
        sd = 6*abs(math.sin(t*3))
        d.ellipse([cx+44,cy-30+sd,cx+54,cy-16+sd], fill=(147,197,253,220), outline=(59,130,246,255), width=2)
        d.polygon([(cx+49,cy-38+sd),(cx+44,cy-28+sd),(cx+54,cy-28+sd)], fill=(147,197,253,220))
    elif act_idx in (5,6):
        # happy ^ ^
        d.arc([cx-28,cy-20,cx-8,cy+2],200,340, fill=(17,24,39,255), width=3)
        d.arc([cx+8,cy-20,cx+28,cy+2],200,340, fill=(17,24,39,255), width=3)
    elif act_idx == 4:
        # determined / dizzy-to-focused (simple focused)
        for ex in (-18,18):
            d.ellipse([cx+ex-7,cy-16,cx+ex+7,cy-2], fill=(17,24,39,255))
            d.ellipse([cx+ex-3+1,cy-13+look,cx+ex+1,cy-9+look], fill=(255,255,255,255))
        # brow
        d.line([(cx-30,cy-24),(cx-10,cy-20)], fill=(17,24,39,255), width=2)
        d.line([(cx+10,cy-20),(cx+30,cy-24)], fill=(17,24,39,255), width=2)
    else:
        # excited/neutral blink
        blink = (int(t*2.2)%8)==0
        if blink:
            d.line([(cx-24,cy-10),(cx-10,cy-10)], fill=(17,24,39,255), width=3)
            d.line([(cx+10,cy-10),(cx+24,cy-10)], fill=(17,24,39,255), width=3)
        else:
            for ex in (-18,18):
                d.ellipse([cx+ex-7,cy-16,cx+ex+7,cy-2], fill=(17,24,39,255))
                d.ellipse([cx+ex-3+1,cy-13+look,cx+ex+1,cy-9+look], fill=(255,255,255,255))
    # mouth RMS 5-shape
    a = float(clamp01(amp))
    if act_idx in (5,6) and a < 0.15:
        d.arc([cx-10,cy-2,cx+10,cy+14],20,160, fill=(17,24,39,255), width=2)
    elif a < 0.12:
        d.arc([cx-12,cy+2,cx+12,cy+14],20,160, fill=(17,24,39,255), width=2)
    elif a < 0.28:
        d.rounded_rectangle([cx-10,cy+4,cx+10,cy+14],3, fill=(17,24,39,255))
    elif a < 0.45:
        d.rounded_rectangle([cx-12,cy+2,cx+12,cy+18],4, fill=(17,24,39,255))
        d.rounded_rectangle([cx-8,cy+6,cx+8,cy+14],3, fill=(239,68,68,255))
    elif a < 0.65:
        d.rounded_rectangle([cx-14,cy, cx+14,cy+20],5, fill=(17,24,39,255))
        d.rounded_rectangle([cx-9,cy+6,cx+9,cy+16],3, fill=(239,68,68,255))
    else:
        d.ellipse([cx-10,cy+2,cx+10,cy+20], fill=(17,24,39,255))
        d.ellipse([cx-6,cy+8,cx+6,cy+18], fill=(239,68,68,255))

def draw_paymate_base(img, d, fnt, accent, local, t, state='live'):
    # persistent hero app window
    x0,y0,x1,y1 = 120, 500, 960, 1180
    bob = math.sin(t*1.4)*4
    y0+=bob; y1+=bob
    shadow_box(img,[x0,y0,x1,y1],r=28,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,35),off=(8,8))
    d=ImageDraw.Draw(img,'RGBA')
    # top bar
    rr(d,[x0,y0,x1,y0+74],28,fill=(248,250,252,255),outline=None)
    d.line([(x0,y0+74),(x1,y0+74)], fill=(229,231,235,255), width=2)
    # dots
    for i,c in enumerate([(239,68,68,255),(245,158,11,255),(34,197,94,255)]):
        d.ellipse([x0+26+i*28,y0+26,x0+42+i*28,y0+42], fill=c)
    d.text((x0+140,y0+20), "PayMate.app", font=fnt["bodyb"], fill=INK+(255,))
    # status badge
    if state=='hacked':
        btxt,bc,fc = 'AT RISK', (254,226,226,255),(220,38,38,255)
    elif state=='secured':
        btxt,bc,fc = 'SECURED', (220,252,231,255),(5,150,105,255)
    else:
        btxt,bc,fc = 'LIVE', (219,234,254,255),(37,99,235,255)
    bw=120; bx=x1-28-bw; by=y0+18
    rr(d,[bx,by,bx+bw,by+54],14,fill=bc,outline=fc,width=2)
    tww=d.textbbox((0,0),btxt,font=fnt["smallb"])
    d.text((bx+(bw-(tww[2]-tww[0]))/2, by+6), btxt, font=fnt["smallb"], fill=fc)
    # body
    d.text((x0+36,y0+110), "Dashboard", font=fnt["mid"], fill=INK+(255,))
    # metric cards
    # bill
    rr(d,[x0+36,y0+190,x0+390,y0+360],18,fill=(248,250,252,255),outline=(229,231,235,255),width=2)
    d.text((x0+60,y0+210), "Bill today", font=fnt["small"], fill=MUTED+(255,))
    # attacks
    rr(d,[x0+420,y0+190,x1-36,y0+360],18,fill=(248,250,252,255),outline=(229,231,235,255),width=2)
    d.text((x0+444,y0+210), "Attacks", font=fnt["small"], fill=MUTED+(255,))
    # plan row
    rr(d,[x0+36,y0+400,x1-36,y0+560],18,fill=(255,255,255,255),outline=(229,231,235,255),width=2)
    d.text((x0+60,y0+430), "PRO PLAN", font=fnt["bodyb"], fill=INK+(255,))
    d.text((x0+60,y0+480), "$49 / month", font=fnt["small"], fill=MUTED+(255,))
    return (x0,y0,x1,y1)


def scene_act1(img,d,fnt,local,t,accent):
    x0,y0,x1,y1 = draw_paymate_base(img, ImageDraw.Draw(img,'RGBA'), fnt, accent, local, t, state='live')
    d=ImageDraw.Draw(img,'RGBA')
    # $0.00 and 0 attacks
    d.text((x0+60,y0+260), "$0.00", font=fnt["mid"], fill=INK+(255,))
    d.text((x0+444,y0+260), "0", font=fnt["mid"], fill=INK+(255,))
    # launch burst
    if local < 1.0:
        r = 20 + local*120
        a = int(120*(1-local))
        d.ellipse([W/2-r, 780-r, W/2+r, 780+r], outline=(37,99,235,a), width=4)
    # stopwatch drops at ~3s
    st = 3.0
    if local > st-0.2:
        p = clamp01((local-st)/0.35)
        sy = lerp(320, y0-40, ease_out_back(p,1.4))
        sx = x1-170
        # shake after landing
        shx,shy = cam_shake(local, st+0.35, dur=0.2, mag=8)
        sx+=shx; sy+=shy
        shadow_box(img,[sx,sy,sx+150,sy+150],r=75,fill=(255,255,255,255),outline=(220,38,38,255),width=4,shadow=(17,24,39,30),off=(6,6))
        d=ImageDraw.Draw(img,'RGBA')
        d.ellipse([sx+10,sy+10,sx+140,sy+140], outline=(220,38,38,255), width=4)
        d.line([(sx+75,sy+75),(sx+75,sy+35)], fill=(17,24,39,255), width=4)
        d.line([(sx+75,sy+75),(sx+110,sy+85)], fill=(220,38,38,255), width=4)
        d.rectangle([sx+62,sy-10,sx+88,sy+10], fill=(220,38,38,255))
        d.text((sx+28,sy+102), "00:45", font=fnt["smallb"], fill=(220,38,38,255))
        # crack lines
        if local > st+0.35:
            for ang,lenl in [(25,40),(70,28),(-20,34)]:
                a1=math.radians(ang)
                x2=sx+75+math.cos(a1)*lenl; y2=sy+75+math.sin(a1)*lenl
                d.line([(sx+75,sy+75),(x2,y2)], fill=(220,38,38,180), width=2)

def scene_act2(img,d,fnt,local,t,accent):
    x0,y0,x1,y1 = draw_paymate_base(img, ImageDraw.Draw(img,'RGBA'), fnt, accent, local, t, state='hacked')
    d=ImageDraw.Draw(img,'RGBA')
    d.text((x0+60,y0+260), "$12.40", font=fnt["mid"], fill=INK+(255,))
    d.text((x0+444,y0+260), "1", font=fnt["mid"], fill=(220,38,38,255))
    # git push box sliding right
    p = ease_out_back(clamp01((local-0.2)/0.6),1.2)
    bx = lerp(x0+40, x0+420, p)
    by = y0+620
    rr(d,[bx,by,bx+260,by+86],16,fill=(248,250,252,255),outline=(17,24,39,255),width=3)
    d.text((bx+18,by+24), "git push", font=fnt["monob"], fill=INK+(255,))
    # .env badge + key slipping out
    ex = bx+280
    rr(d,[ex,by,ex+120,by+86],16,fill=(254,243,199,255),outline=(245,158,11,255),width=3)
    d.text((ex+22,by+24), ".env", font=fnt["monob"], fill=(180,83,9,255))
    # key
    kp = clamp01((local-0.8)/0.8)
    kx = lerp(ex+20, ex+170, ease_out_expo(kp))
    ky = lerp(by+96, by+130, ease_out(kp))
    rr(d,[kx,ky,kx+260,ky+54],12,fill=(254,226,226,255),outline=(220,38,38,255),width=3)
    d.text((kx+12,ky+12), "sk_live_9f...", font=fnt["mono"], fill=(220,38,38,255))
    # radar ring
    if local>1.2:
        rr0 = 40 + ((local*120)%180)
        alpha = max(0, 140-int((rr0-40)))
        d.ellipse([kx+100-rr0,ky+27-rr0,kx+100+rr0,ky+27+rr0], outline=(220,38,38,alpha), width=3)
        d.line([(kx-60,ky+27),(kx+320,ky+27)], fill=(220,38,38,60), width=1)
        d.line([(kx+100,ky-120),(kx+100,ky+160)], fill=(220,38,38,60), width=1)
        if local>1.6:
            rr(d,[kx+170,ky-56,kx+340,ky-10],10,fill=(254,226,226,255),outline=(220,38,38,255),width=2)
            d.text((kx+182,ky-48), "MATCH FOUND!", font=fnt["smallb"], fill=(220,38,38,255))
    # EXPOSED stamp slam
    if local>2.2:
        sp = ease_out_back(clamp01((local-2.2)/0.25),1.8)
        shx,shy = cam_shake(local,2.25,dur=0.18,mag=8)
        sx,sy = x0+180+shx, y0+620+shy
        ang = -12
        # draw stamp as rotated overlay
        stamp = Image.new('RGBA',(420,160),(0,0,0,0))
        sd = ImageDraw.Draw(stamp,'RGBA')
        rr(sd,[10,10,410,150],16,fill=(254,226,226,230),outline=(220,38,38,255),width=5)
        sd.text((60,52), "EXPOSED", font=fnt["mid"], fill=(220,38,38,255))
        stamp = stamp.rotate(ang, expand=1, resample=Image.BICUBIC)
        img.alpha_composite(stamp,(int(sx), int(sy)))
        # sparks
        for i in range(8):
            a2 = i*math.pi/4
            r2 = 20 + (local-2.2)*90
            px = sx+160 + math.cos(a2)*r2
            py = sy+70 + math.sin(a2)*r2
            d.line([(px,py),(px+math.cos(a2)*12,py+math.sin(a2)*12)], fill=(220,38,38,180), width=3)

def scene_act3(img,d,fnt,local,t,accent):
    x0,y0,x1,y1 = draw_paymate_base(img, ImageDraw.Draw(img,'RGBA'), fnt, accent, local, t, state='hacked')
    d=ImageDraw.Draw(img,'RGBA')
    # rolling bill
    p = ease_in_out_cubic(clamp01(local/3.2))
    val = int(lerp(12, 4200, p))
    if local<0.5: val = 12
    elif local<1.2: val = int(lerp(12,480,clamp01((local-0.5)/0.7)))
    elif local<2.0: val = int(lerp(480,1840,clamp01((local-1.2)/0.8)))
    else: val = int(lerp(1840,4200,clamp01((local-2.0)/1.2)))
    # shake on surges
    shx,shy = cam_shake(local,1.2,dur=0.16,mag=6)
    shx2,shy2 = cam_shake(local,2.0,dur=0.16,mag=7)
    shx3,shy3 = cam_shake(local,3.0,dur=0.2,mag=8)
    d=ImageDraw.Draw(img,'RGBA')
    d.text((x0+60+int(shx+shx2+shx3), y0+260), f"${val:,}", font=fnt["mid"], fill=(220,38,38,255))
    d.text((x0+444,y0+260), "10,000/min", font=fnt["smallb"], fill=(220,38,38,255))
    # bot cannon
    cxp, cyp = x0+140, y0+690
    rr(d,[cxp-60,cyp-50,cxp+90,cyp+50],16,fill=(254,226,226,255),outline=(220,38,38,255),width=3)
    d.text((cxp-40,cyp-14), "BOTS", font=fnt["smallb"], fill=(220,38,38,255))
    # barrel
    d.rectangle([cxp+90,cyp-12,cxp+170,cyp+12], fill=(75,85,99,255), outline=(17,24,39,255), width=2)
    # arrows firing
    for i in range(12):
        tt = (local*2.2 + i*0.18) % 1.0
        ax = lerp(cxp+170, x1-60, tt)
        ay = cyp + math.sin(local*4+i)*18 + (i%3-1)*20
        col=(220,38,38,230)
        d.line([(ax-30,ay),(ax+18,ay)], fill=col, width=4)
        d.polygon([(ax+18,ay-8),(ax+34,ay),(ax+18,ay+8)], fill=col)
    # endpoint
    rr(d,[x1-140,y0+640,x1-30,y0+740],14,fill=(254,242,242,255),outline=(220,38,38,255),width=3)
    d.text((x1-128,y0+674), "/api/ai", font=fnt["smallb"], fill=(220,38,38,255))
    # thermometer / gauge
    gx,gy = x0+620, y0+430
    rr(d,[gx,gy,gx+60,gy+260],20,fill=(243,244,246,255),outline=(17,24,39,255),width=3)
    fillh = int(240*clamp01(val/4200))
    rr(d,[gx+8,gy+250-fillh,gx+52,gy+252],14,fill=(239,68,68,255))
    d.ellipse([gx-6,gy+240,gx+66,gy+312], fill=(239,68,68,255), outline=(17,24,39,255), width=3)
    # steam puffs
    if val>1500:
        for i in range(4):
            py = gy+20 - ((local*60+i*30)%120)
            px = gx+30 + math.sin(local*3+i)*18
            aa = max(0, 120-int(((local*60+i*30)%120)))
            d.ellipse([px-14,py-10,px+14,py+10], fill=(203,213,225,aa))

def scene_act4(img,d,fnt,local,t,accent):
    x0,y0,x1,y1 = draw_paymate_base(img, ImageDraw.Draw(img,'RGBA'), fnt, accent, local, t, state='hacked')
    d=ImageDraw.Draw(img,'RGBA')
    d.text((x0+60,y0+260), "$4,200", font=fnt["mid"], fill=(220,38,38,255))
    d.text((x0+444,y0+260), "breach", font=fnt["smallb"], fill=(220,38,38,255))
    # checkout card
    cxp,cyc = x0+420, y0+520
    rr(d,[x0+80,y0+600,x1-80,y0+860],22,fill=(255,255,255,255),outline=(17,24,39,255),width=4)
    d.text((x0+120,y0+630), "PRO PLAN", font=fnt["bodyb"], fill=INK+(255,))
    # price
    price = "$49" if local < 1.6 else ("$4" if local < 1.9 else ("$" if local < 2.1 else "$0"))
    pcol = (17,24,39,255) if local < 2.1 else (220,38,38,255)
    d.text((x0+120,y0+700), price, font=fnt["big"], fill=pcol)
    # buy button
    btn_col = (37,99,235,255) if local < 2.8 else (190,18,60,255)
    rr(d,[x0+420,y0+700,x1-120,y0+780],18,fill=btn_col,outline=(17,24,39,255),width=3)
    d.text((x0+470,y0+724), "BUY NOW", font=fnt["bodyb"], fill=(255,255,255,255))
    # devtools drawer
    if local > 0.5:
        dy = y0+890
        rr(d,[x0+80,dy,x1-80,dy+170],16,fill=(31,41,55,255),outline=(75,85,99,255),width=3)
        d.text((x0+110,dy+18), "DevTools", font=fnt["smallb"], fill=(147,197,253,255))
        code = 'body: { price: 0 }'
        shown = code[:max(0,int((local-1.0)*18))]
        d.text((x0+110,dy+74), shown, font=fnt["mono"], fill=(110,231,183,255))
    # cursor click
    if 2.4 < local < 3.2:
        cux = x0+560 + math.sin(local*20)*2
        cuy = y0+740 + (3 if int(local*8)%2==0 else 0)
        cursor=[(cux,cuy),(cux,cuy+36),(cux+10,cuy+28),(cux+18,cuy+42),(cux+24,cuy+38),(cux+16,cuy+24),(cux+30,cuy+24)]
        d.polygon(cursor, fill=(17,24,39,255), outline=(255,255,255,255))
    # glitch + PAID $0.00
    if local > 3.2:
        # brief RGB split overlay
        if local < 3.6:
            off = int(5*math.sin(local*40))
            d.rectangle([x0+80+off,y0+600,x1-80+off,y0+610], fill=(255,0,0,60))
            d.rectangle([x0+80-off,y0+850,x1-80-off,y0+860], fill=(0,120,255,60))
        # stamps
        shx,shy = cam_shake(local,3.3,dur=0.18,mag=8)
        stamp = Image.new('RGBA',(360,120),(0,0,0,0))
        sd = ImageDraw.Draw(stamp,'RGBA')
        rr(sd,[8,8,352,112],14,fill=(254,226,226,235),outline=(220,38,38,255),width=4)
        sd.text((40,40), "PAID: $0.00", font=fnt["bodyb"], fill=(220,38,38,255))
        stamp=stamp.rotate(-10, expand=1, resample=Image.BICUBIC)
        img.alpha_composite(stamp,(int(x0+250+shx), int(y0+640+shy)))
        # unlocked badge
        if local>3.8:
            rr(d,[x0+500,y0+620,x1-100,y0+680],14,fill=(220,252,231,255),outline=(5,150,105,255),width=3)
            d.text((x0+520,y0+636), "PRO UNLOCKED", font=fnt["smallb"], fill=(5,150,105,255))


def scene_act5(img,d,fnt,local,t,accent):
    x0,y0,x1,y1 = draw_paymate_base(img, ImageDraw.Draw(img,'RGBA'), fnt, accent, local, t, state='hacked')
    d=ImageDraw.Draw(img,'RGBA')
    d.text((x0+60,y0+260), "$4,200", font=fnt["mid"], fill=(220,38,38,255))
    d.text((x0+444,y0+260), "breach", font=fnt["smallb"], fill=(220,38,38,255))
    # frozen chaos overlay
    if local < 0.6:
        for i in range(-2,18):
            yy = y0+420+i*40
            d.line([(x0+40,yy),(x0+280,yy+80)], fill=(217,119,6,50), width=8)
        rr(d,[x0+200,y0+560,x0+640,y0+650],18,fill=(254,243,199,240),outline=(217,119,6,255),width=4)
        d.text((x0+270,y0+588), "PAUSE", font=fnt["mid"], fill=(180,83,9,255))
    # rewind button slam
    if local >= 0.5:
        p = ease_out_back(clamp01((local-0.5)/0.3),1.8)
        cxp,cyp = (x0+x1)//2, (y0+y1)//2 + 40
        r = int(90*p)
        if r>5:
            shx,shy = cam_shake(local,0.8,dur=0.18,mag=8)
            cxp+=int(shx); cyp+=int(shy)
            shadow_box(img,[cxp-r,cyp-r,cxp+r,cyp+r],r=r,fill=(254,243,199,255),outline=(217,119,6,255),width=5,shadow=(17,24,39,30),off=(6,6))
            d=ImageDraw.Draw(img,'RGBA')
            # rewind icon
            d.polygon([(cxp-30,cyp),(cxp+10,cyp-34),(cxp+10,cyp+34)], fill=(217,119,6,255))
            d.polygon([(cxp+10,cyp),(cxp+50,cyp-34),(cxp+50,cyp+34)], fill=(217,119,6,255))
            # speed lines
            ang = local*6
            for i in range(6):
                a1=ang + i*math.pi/3
                d.arc([cxp-r-20,cyp-r-20,cxp+r+20,cyp+r+20], math.degrees(a1), math.degrees(a1)+28, fill=(217,119,6,160), width=4)
    # sweep clean
    if local > 1.4:
        sweep = clamp01((local-1.4)/0.8)
        sx = int(lerp(x0-60, x1+60, sweep))
        sx = max(x0, min(x1, sx))
        if sx > x0:
            d.rectangle([x0,y0+100,sx,y1-20], fill=(255,255,255,180))
        # clean card emerging
        d.text((x0+60,y0+260), "$0.00", font=fnt["mid"], fill=INK+(255,))
        d.text((x0+444,y0+260), "0", font=fnt["mid"], fill=(5,150,105,255))

def scene_act6(img,d,fnt,local,t,accent):
    x0,y0,x1,y1 = draw_paymate_base(img, ImageDraw.Draw(img,'RGBA'), fnt, accent, local, t, state='secured')
    d=ImageDraw.Draw(img,'RGBA')
    d.text((x0+60,y0+260), "$0.00", font=fnt["mid"], fill=(5,150,105,255,))
    d.text((x0+444,y0+260), "blocked", font=fnt["smallb"], fill=(5,150,105,255))
    # three shields timed
    items=[
        ("1. SECRET IN SERVER","env -> server vault", 0.2),
        ("2. 60/min RATE LIMIT","bots bounce off", 1.5),
        ("3. SERVER PRICE: $49","backend verifies", 2.8),
    ]
    for i,(title,sub,st) in enumerate(items):
        p = clamp01((local-st)/0.35)
        if p<=0: continue
        yy = y0+430 + i*150 + int((1-ease_out_back(p,1.3))*60)
        shx,shy = cam_shake(local, st+0.35, dur=0.16, mag=7)
        xx=x0+60+int(shx); yy+=int(shy)
        shadow_box(img,[xx,yy,x1-60,yy+120],r=18,fill=(236,253,245,255),outline=(5,150,105,255),width=4,shadow=(17,24,39,28),off=(6,6))
        d=ImageDraw.Draw(img,'RGBA')
        # shield icon
        sx,sy2 = xx+34, yy+60
        d.polygon([(sx,sy2-28),(sx+28,sy2-12),(sx+28,sy2+16),(sx,sy2+36),(sx-28,sy2+16),(sx-28,sy2-12)], fill=(220,252,231,255), outline=(5,150,105,255), width=3)
        d.line([(sx-10,sy2+4),(sx-2,sy2+14),(sx+14,sy2-8)], fill=(5,150,105,255), width=3)
        d.text((xx+80,yy+20), title, font=fnt["bodyb"], fill=INK+(255,))
        d.text((xx+80,yy+68), sub, font=fnt["small"], fill=MUTED+(255,))
        # sheen
        if p>0.9:
            sxn = int(lerp(xx, x1-60, ((local-st)%0.9)/0.9))
            d.line([(sxn,yy+6),(sxn+30,yy+114)], fill=(255,255,255,140), width=6)
        # particles
        if st+0.2 < local < st+0.8:
            for k in range(6):
                a1=k*math.pi/3 + local*2
                r1=20+(local-st-0.2)*80
                d.ellipse([xx+40+math.cos(a1)*r1-3, yy+60+math.sin(a1)*r1-3, xx+40+math.cos(a1)*r1+3, yy+60+math.sin(a1)*r1+3], fill=(5,150,105,180))
    # bot bounce illustration on right during 2nd
    if local>1.8:
        for i in range(5):
            tt=(local*1.4+i*0.2)%1.0
            ax = lerp(x1+60, x0+520, tt)
            ay = y0+700 + math.sin(i)*18
            bounced = ax < x0+560
            if bounced:
                ax = x0+560 + (x0+560-ax)
                d.line([(ax-8,ay-8),(ax+8,ay+8)], fill=(220,38,38,200), width=3)
                d.line([(ax+8,ay-8),(ax-8,ay+8)], fill=(220,38,38,200), width=3)
            else:
                d.line([(ax-18,ay),(ax+10,ay)], fill=(220,38,38,200), width=4)
        # green packets below
        for i in range(3):
            tt=(local*0.9+i*0.33)%1.0
            gx = lerp(x0+520, x1-80, tt)
            gy = y0+820 + math.sin(local+i)*8
            d.ellipse([gx-6,gy-6,gx+6,gy+6], fill=(5,150,105,220))

def scene_act7(img,d,fnt,local,t,accent):
    x0,y0,x1,y1 = draw_paymate_base(img, ImageDraw.Draw(img,'RGBA'), fnt, accent, local, t, state='secured')
    d=ImageDraw.Draw(img,'RGBA')
    d.text((x0+60,y0+260), "$0.00", font=fnt["mid"], fill=(5,150,105,255,))
    d.text((x0+444,y0+260), "0", font=fnt["mid"], fill=(5,150,105,255))
    # APP SECURED badge
    rr(d,[x0+200,y0+430,x1-200,y0+510],18,fill=(220,252,231,255),outline=(5,150,105,255),width=4)
    ttxt="APP SECURED"
    bb=d.textbbox((0,0),ttxt,font=fnt["bodyb"])
    d.text(((W-(bb[2]-bb[0]))/2, y0+454), ttxt, font=fnt["bodyb"], fill=(5,150,105,255))
    # SAVE ribbon and SHARE pill (>=36px apart)
    sy0 = y0+560
    rr(d,[x0+120,sy0,x0+330,sy0+86],18,fill=(254,243,199,255),outline=(217,119,6,255),width=4)
    # bookmark icon
    ix,iy=x0+150,sy0+18
    d.line([(ix,iy),(ix,iy+46),(ix+14,iy+34),(ix+28,iy+46),(ix+28,iy),(ix,iy)], fill=(180,83,9,255), width=3)
    d.text((x0+200,sy0+24), "SAVE", font=fnt["bodyb"], fill=(120,53,15,255))
    # gap 56px
    rr(d,[x0+386,sy0,x0+650,sy0+86],18,fill=(224,242,254,255),outline=(14,165,233,255),width=4)
    # paper plane
    pxp,pyp = x0+420, sy0+43
    d.polygon([(pxp-18,pyp),(pxp+20,pyp-10),(pxp-2,pyp+18)], fill=(14,165,233,255), outline=(14,165,233,255))
    d.text((x0+456,sy0+24), "SHARE", font=fnt["bodyb"], fill=(3,105,161,255))
    # FOLLOW button
    fy = y0+700
    bw2,bh2=360,96
    fx=(W-bw2)/2
    clicked = local>1.8
    shadow_box(img,[fx,fy,fx+bw2,fy+bh2],r=24,fill=((5,150,105,255) if clicked else (17,24,39,255)),outline=(17,24,39,255),width=4,shadow=(17,24,39,30),off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    label = "FOLLOWING" if clicked else "FOLLOW"
    bb=d.textbbox((0,0),label,font=fnt["mid"])
    tx=(W-(bb[2]-bb[0]))/2 - (22 if clicked else 0)
    d.text((tx, fy+22), label, font=fnt["mid"], fill=(255,255,255,255))
    if clicked:
        cxk = tx + (bb[2]-bb[0]) + 30
        d.line([(cxk-14,fy+50),(cxk-2,fy+64),(cxk+22,fy+30)], fill=(255,255,255,255), width=5)
    # cursor bezier
    def _bez(p0,p1,p2,tt):
        u=1-tt
        return (u*u*p0[0]+2*u*tt*p1[0]+tt*tt*p2[0], u*u*p0[1]+2*u*tt*p1[1]+tt*tt*p2[1])
    rest_x = tx + (bb[2]-bb[0]) + 72
    rest_y = fy + 140
    click_x,click_y = W/2, fy+44
    if local < 1.6:
        p=ease_out(clamp01((local-0.6)/0.8))
        cux,cuy=_bez((W-120,fy+180),(W-80,fy-40),(click_x,click_y),p); press=False
    elif local < 1.9:
        cux,cuy=click_x,click_y+(4 if int(local*12)%2==0 else 0); press=True
    else:
        p=ease_out(clamp01((local-1.9)/0.4))
        cux,cuy=_bez((click_x,click_y),(W-120,fy-10),(rest_x,rest_y),p); press=False
    if local>0.5:
        cursor=[(cux,cuy),(cux,cuy+40),(cux+12,cuy+30),(cux+20,cuy+46),(cux+28,cuy+42),(cux+18,cuy+26),(cux+34,cuy+26)]
        d.polygon(cursor, fill=(17,24,39,255), outline=(255,255,255,255))
        if press:
            d.ellipse([cux-18,cuy-18,cux+18,cuy+18], outline=(124,58,237,180), width=3)
    # confetti
    rng=random.Random(77)
    cols=[(37,99,235),(234,88,12),(5,150,105),(124,58,237),(217,119,6),(236,72,153)]
    for i in range(40):
        x=rng.randint(80,W-80); y0c=rng.randint(260,1250)
        yy = y0c + ((local*140 + i*30) % 980)
        col=cols[i%len(cols)]; sz=rng.randint(5,10)
        if i%3==0: d.ellipse([x-sz,yy-sz,x+sz,yy+sz], fill=col+(200,))
        elif i%3==1: d.rectangle([x-sz,yy-sz//2,x+sz,yy+sz//2], fill=col+(200,))
        else: d.polygon([(x,yy-sz),(x+sz,yy+sz),(x-sz,yy+sz)], fill=col+(190,))


SCENES = [scene_act1, scene_act2, scene_act3, scene_act4, scene_act5, scene_act6, scene_act7]

def assemble_frame(act_idx, act, local, global_t, fnt, amp):
    img = make_canvas()
    d = ImageDraw.Draw(img,'RGBA')
    # header
    title_bottom, bar_y = draw_header(d, fnt, act_idx, act, local, global_t)
    # scene
    SCENES[act_idx](img, d, fnt, local, global_t, act['accent'])
    # mascot (single, always on top-left bottom area)
    draw_mascot(img, fnt, global_t, act_idx, amp, local)
    # terminal
    line1,line2 = TERMINAL[act_idx]
    draw_terminal(img, fnt, line1, line2, act['accent'], local)
    # flatten
    flat = Image.new('RGBA',(W,H), (250,251,253,255))
    flat.alpha_composite(img)
    return flat.convert('RGB'), title_bottom, bar_y

def plan_timeline(metas):
    t=0.0
    planned=[]
    for i,m in enumerate(metas):
        tts=float(m['tts_dur'])
        pad = 0.55
        min_dur = 5.2 if i in (0,4,6) else 5.8
        dur = max(min_dur, tts + pad)
        planned.append({**m,'start':t,'dur':dur,'tts':tts})
        t += dur
    return planned, t

def build_segments():
    segs=[]
    for i in range(7):
        segs.append({'act':i,'name':ACTS[i]['name'],'spoken':TTS[i],'terminal':TERMINAL[i]})
    return segs

def render(out_path: str | Path, work_dir: str | Path | None = None):
    out=Path(out_path)
    work=Path(work_dir) if work_dir else out.parent / 'vibe_coded_app_hacked_assets' / 'work'
    frames_dir = work/'frames'
    voice_dir = work/'voice'
    if frames_dir.exists(): shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)
    voice_dir.mkdir(parents=True, exist_ok=True)

    segs=build_segments()
    metas=synth_segments(segs, voice_dir, rate="+14%")
    planned,total = plan_timeline(metas)
    # add tiny tail
    total = round(total + 0.2, 3)

    # proof table
    rows=[]
    print('ACT TABLE (act_idx | tts_sec | act_sec | first_words ... last_words)')
    for i,s in enumerate(planned):
        words=s['spoken'].split()
        head=' '.join(words[:4])
        tail=' '.join(words[-4:])
        print(f"{i} | {s['tts']:.3f} | {s['dur']:.3f} | {head} ... {tail}")
        rows.append({'act':i,'tts':round(s['tts'],3),'dur':round(s['dur'],3),'head':head,'tail':tail})

    # SFX
    sfx_events=[]
    for s in planned:
        st=s['start']; i=s['act']
        sfx_events.append((st,'pop'))
        if i==0: sfx_events.append((st+3.0,'crack'))
        if i==1: sfx_events.extend([(st+0.8,'scan'),(st+2.2,'stamp_slam')])
        if i==2: sfx_events.extend([(st+0.6,'alarm'),(st+1.4,'alarm'),(st+2.2,'alarm')])
        if i==3: sfx_events.extend([(st+1.0,'key_clack'),(st+2.8,'glitch'),(st+3.3,'stamp_slam')])
        if i==4: sfx_events.extend([(st+0.6,'rewind')])
        if i==5: sfx_events.extend([(st+0.3,'lock'),(st+1.6,'lock'),(st+2.9,'lock'),(st+2.0,'ricochet')])
        if i==6: sfx_events.extend([(st+1.7,'button_click'),(st+2.0,'chime')])
    sfx_wav = work/'sfx.wav'
    make_sfx_wav(sfx_wav, sfx_events, total)

    # bed
    bed = work/'bed.wav'
    make_bed(bed, total)

    # mix
    seg_wavs=[(s['wav'], s['start']) for s in planned]
    mix = work/'mix.mp3'
    mix_audio(seg_wavs, bed, sfx_wav, mix, total)

    # render frames via ffmpeg raw pipe
    fnt=F()
    # precompute rms
    for s in planned:
        s['_rms'] = wav_rms_envelope(Path(s['wav']), FPS)

    total_frames = int(total*FPS)
    cmd=[ffmpeg(),'-nostdin','-v','error','-y',
         '-f','rawvideo','-vcodec','rawvideo','-s',f'{W}x{H}','-pix_fmt','rgb24','-r',str(FPS),'-i','-',
         '-i',str(mix),
         '-map','0:v:0','-map','1:a:0',
         '-c:v','libx264','-preset','veryfast','-crf','20','-pix_fmt','yuv420p',
         '-c:a','aac','-b:a','192k','-movflags','+faststart', str(out)]
    proc=subprocess.Popen(cmd, stdin=subprocess.PIPE)

    for fi in range(total_frames):
        gt = fi/FPS
        # find act
        seg = planned[-1]
        for s in planned:
            if s['start'] <= gt < s['start']+s['dur'] + 0.1:
                seg=s; break
        local = max(0.0, gt - seg['start'])
        # clamp local to dur for stability
        if local > seg['dur']: local = seg['dur']
        act_idx = seg['act']
        act = dict(ACTS[act_idx]); act['dur']=seg['dur']
        rms = seg.get('_rms')
        amp = float(rms[min(len(rms)-1,int(local*FPS))]) if rms is not None and len(rms)>0 else 0.0
        frame,_,_ = assemble_frame(act_idx, act, local, gt, fnt, amp)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    rc=proc.wait()
    if rc!=0:
        raise RuntimeError(f'ffmpeg failed rc={rc}')
    return {'out':str(out), 'duration':total, 'frames':total_frames, 'acts':rows}


def main():
    out = Path(r"F:\agentic-videos\exports\vibe_coded_app_hacked_45s_white.mp4")
    work = Path(r"F:\agentic-videos\exports\vibe_coded_app_hacked_assets\work")
    report = render(out, work)
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    main()
