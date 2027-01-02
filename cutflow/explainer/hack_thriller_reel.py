"""45-48s 9:16 kinetic thriller (v2): vibe-coded app gets hacked then locked down.

Run:
    python -m cutflow.explainer.hack_thriller_reel
"""
from __future__ import annotations

import asyncio, math, shutil, subprocess, wave, json, sys, random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 60
BG = (250, 251, 253)
INK = (17, 24, 39)
MUTED = (107, 114, 128)

COBALT = (37, 99, 235)
CRIMSON = (220, 38, 38)
ORANGE = (234, 88, 12)
MAGENTA = (190, 18, 60)
AMBER = (217, 119, 6)
EMERALD = (5, 150, 105)
SKY = (14, 165, 233)

# Hard layout zones
WM_X0, WM_Y0, WM_X1, WM_Y1 = 56, 62, 960, 148
HL_X0, HL_Y0, HL_X1, HL_Y1 = 56, 168, 960, 268
APP_X0, APP_Y0, APP_X1, APP_Y1 = 56, 292, 988, 1140  # outer frame
CHROME_Y0, CHROME_Y1 = 292, 346
INNER_X0, INNER_Y0 = 56, 346
INNER_W, INNER_H = 932, 794  # clipped content canvas
MASCOT_X0, MASCOT_X1 = 56, 230
MASCOT_Y0, MASCOT_Y1 = 1165, 1335
TRACK_Y = 1325
TERM_X0, TERM_Y0, TERM_X1, TERM_Y1 = 56, 1355, 988, 1545

ACTS = [
    {"name":"SHIPPED IN ONE NIGHT","hud_left":"LAUNCH","hud_right":"00:00","accent":COBALT},
    {"name":"1. LEAKED KEY","hud_left":"THREAT 1/3","hud_right":"00:08","accent":CRIMSON},
    {"name":"2. RUNAWAY BILL","hud_left":"THREAT 2/3","hud_right":"00:19","accent":ORANGE},
    {"name":"3. FAKE $0 CHECKOUT","hud_left":"THREAT 3/3","hud_right":"00:31","accent":MAGENTA},
    {"name":"REWIND. FIX ALL 3.","hud_left":"PAUSE","hud_right":"REWIND","accent":AMBER},
    {"name":"3-SHIELD LOCKDOWN","hud_left":"FIXED 3/3","hud_right":"LOCKED","accent":EMERALD},
    {"name":"SEND TO A BUILDER","hud_left":"SAFE","hud_right":"SAFE","accent":EMERALD},
]

# ASCII only, no em dashes, no truncation
TERMINAL = [
    ("> Deploying PayMate.app ... LIVE", "watch what hackers hit first"),
    ("> git push  (included .env)", "key exposed in public repo"),
    ("> POST /api/ai (10,000 req/min)", "no limit - bill hits $4,200"),
    ("> body: { price: 0 } -> 200 OK", "server trusted the browser"),
    ("> Rewinding to clean deploy ...", "locking all 3 holes"),
    ("1. Server secrets  2. Rate limit: 60/min", "3. Verify price on backend (3/3 locked)"),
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
def cam_shake(local, impact_t, dur=0.2, mag=5.0):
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

def shadow_box(img, box, r=24, fill=(255,255,255,255), outline=None, width=3, shadow=(17,24,39,30), off=(7,7), blur=10):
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

def _font(size, bold=False, mono=False):
    if mono:
        cands=[r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\cour.ttf"]
    else:
        cands = [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf"] if bold else [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf"]
    for c in cands:
        if Path(c).exists():
            return ImageFont.truetype(c, size=size)
    return ImageFont.load_default()

def F():
    return {"big":_font(78,True),"mid":_font(52,True),"body":_font(36,False),"bodyb":_font(36,True),"small":_font(28,False),"smallb":_font(28,True),"mono":_font(30,False,True),"monob":_font(30,True,True),"tiny":_font(24,True),"tiny2":_font(22,False)}

def tw(d,text,font):
    b=d.textbbox((0,0),text,font=font); return b[2]-b[0], b[3]-b[1]

PILL_AUDIT = []

def draw_auto_pill(draw, x, y, text, font, fill, border, text_color, pad_x=20, pad_y=10, radius=None, align="left", max_x=None):
    """Auto-sized pill. Records bounds for audit."""
    bbox = draw.textbbox((0,0), text, font=font)
    tw_ = bbox[2]-bbox[0]
    th_ = bbox[3]-bbox[1]
    w = tw_ + 2*pad_x
    h = th_ + 2*pad_y
    if align == "right" and max_x is not None:
        x = max_x - w
    if align == "center":
        x = x - w/2
    # clamp
    if max_x is not None and x + w > max_x:
        x = max_x - w
    if x < 0: x = 0
    r = radius if radius is not None else max(8, h//2)
    draw.rounded_rectangle([x,y,x+w,y+h], radius=r, fill=fill, outline=border, width=2)
    tx = x + pad_x - bbox[0]
    ty = y + pad_y - bbox[1]
    draw.text((tx,ty), text, font=font, fill=text_color)
    pill_box = (x,y,x+w,y+h)
    text_box = (tx+bbox[0], ty+bbox[1], tx+bbox[2], ty+bbox[3])
    h_pad = min(text_box[0]-pill_box[0], pill_box[2]-text_box[2])
    v_pad = min(text_box[1]-pill_box[1], pill_box[3]-text_box[3])
    PILL_AUDIT.append({'text':text,'pill_box':pill_box,'text_box':text_box,'min_h_padding_px':float(h_pad),'min_v_padding_px':float(v_pad)})
    if h_pad < 8:
        raise ValueError(f"pill overflow: {text} h_pad={h_pad}")
    return pill_box

def draw_wrapped_text(draw, text, font, max_width, x, y, line_gap=6, color=(17,24,39,255), max_lines=2):
    words=text.split()
    lines=[]; cur=''
    for w in words:
        test = (cur + ' ' + w).strip()
        if draw.textbbox((0,0), test, font=font)[2] <= max_width:
            cur=test
        else:
            if cur: lines.append(cur)
            cur=w
    if cur: lines.append(cur)
    lines=lines[:max_lines]
    yy=y
    for line in lines:
        draw.text((x,yy), line, font=font, fill=color)
        bb=draw.textbbox((x,yy), line, font=font)
        yy = bb[3] + line_gap
    return yy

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
    txt=p.stderr + "\n" + p.stdout
    js=None
    for m in range(len(txt)-1,-1,-1):
        if txt[m]=='}':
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
    img = Image.new("RGBA",(W,H),(251,252,253,255))
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(0,H,44):
        for x in range(0,W,44):
            d.ellipse([x-1,y-1,x+1,y+1], fill=(17,24,39,8))
    return img

def draw_header(img, d, fnt, act_idx, act, local, global_t):
    d.text((56,72), "@carnoba_dev", font=fnt["small"], fill=(120,130,145,120))
    # progress 4 segments
    seg_map=[0,1,1,1,2,2,3]
    seg=seg_map[act_idx]
    x=56; y=118; w=178; h=14; gap=14
    for i in range(4):
        d.rounded_rectangle([x,y,x+w,y+h], radius=7, fill=(229,231,235,255))
        if i < seg:
            d.rounded_rectangle([x,y,x+w,y+h], radius=7, fill=act['accent']+(255,))
        elif i == seg:
            seg_acts=[[0],[1,2,3],[4,5],[6]][i]
            pos=seg_acts.index(act_idx)
            frac=(pos + clamp01(local/max(act['dur'],0.01))) / len(seg_acts)
            d.rounded_rectangle([x,y,x+int(w*frac),y+h], radius=7, fill=act['accent']+(255,))
        x+=w+gap
    # stopwatch pill
    if act_idx >= 6 and local > 0.4:
        label="SAFE"; bg,fg,bd=(220,252,231,255),(5,150,105,255),(5,150,105,255)
    else:
        tsec = min(45.0, max(0.0, global_t))
        mm=int(tsec//60); ss=int(tsec%60)
        label=f"{mm:02d}:{ss:02d}"
        if act_idx in (1,2,3) or (act_idx==0 and local>2.8):
            bg,fg,bd=(254,226,226,255),(220,38,38,255),(220,38,38,255)
        elif act_idx==4:
            bg,fg,bd=(254,243,199,255),(180,83,9,255),(180,83,9,255)
        else:
            bg,fg,bd=(219,234,254,255),(37,99,235,255),(37,99,235,255)
    bx,by,bw,bh = 820,100,140,42
    rr(d,[bx,by,bx+bw,by+bh],14,fill=bg,outline=bd,width=2)
    tww,thh=tw(d,label,fnt["smallb"])
    d.text((bx+(bw-tww)/2, by+(bh-thh)/2-2), label, font=fnt["smallb"], fill=fg)
    # title
    tx,ty=56,176
    title=act['name']
    d.text((tx,ty), title, font=fnt["big"], fill=INK+(255,))
    bb=d.textbbox((tx,ty), title, font=fnt["big"])
    bar_y = bb[3] + 12
    rr(d,[tx,bar_y,tx+220,bar_y+8],4,fill=act['accent']+(255,))
    return bb[3], bar_y

def draw_terminal(img, fnt, line1, line2, accent, local):
    shadow_box(img,[TERM_X0,TERM_Y0,TERM_X1,TERM_Y1],r=24,fill=(17,24,39,255),outline=accent+(255,),width=4,shadow=(17,24,39,28),off=(6,6))
    d=ImageDraw.Draw(img,'RGBA')
    n1=max(0,int(local*44))
    n2=max(0,int((local-0.6)*38))
    s1=line1[:n1]; s2=line2[:max(0,n2)]
    d.text((TERM_X0+28, TERM_Y0+34), s1, font=fnt["mono"], fill=(110,231,183,255))
    if int(local*2)%2==0:
        cx = TERM_X0+28 + tw(d,s1,font=fnt["mono"])[0] + 4
        d.rectangle([cx,TERM_Y0+36,cx+10,TERM_Y0+72], fill=(110,231,183,220))
    d.text((TERM_X0+28, TERM_Y0+112), s2, font=fnt["mono"], fill=(203,213,225,255))

def draw_mascot(img, fnt, t, act_idx, amp, local):
    # dedicated lane x:56..230 y:1165..1335
    cx, cy = 140, 1255
    bob = math.sin(t*2.6)*3
    hop = abs(math.sin(t*2.8))*4*(0.3+0.7*amp)
    if act_idx in (5,6): hop += 5*math.exp(-((local%0.8)-0.2)**2*30)
    cy += bob - hop
    d=ImageDraw.Draw(img,'RGBA')
    # dashed track
    for gx in range(MASCOT_X0, MASCOT_X1, 18):
        d.line([(gx,TRACK_Y),(gx+10,TRACK_Y)], fill=(17,24,39,45), width=2)
    # shadow
    shw=46 + hop*0.8
    d.ellipse([cx-shw,TRACK_Y-8,cx+shw,TRACK_Y+10], fill=(17,24,39,30))
    # legs
    leg=2*math.sin(t*2.6)
    d.line([(cx-14-leg,cy+46),(cx-14,TRACK_Y-2)], fill=(17,24,39,255), width=5)
    d.line([(cx+14+leg,cy+46),(cx+14,TRACK_Y-2)], fill=(17,24,39,255), width=5)
    # body (clay/kumo style - rounded, no antenna)
    rr(d,[cx-54,cy-50,cx+54,cy+50],24,fill=(255,255,255,255),outline=(17,24,39,255),width=4)
    # visor screen
    rr(d,[cx-40,cy-28,cx+40,cy+18],14,fill=(30,41,59,255),outline=(17,24,39,255),width=2)
    look = -2 + 1.2*math.sin(t*1.5)
    surprised = act_idx in (1,2,3) or (act_idx==0 and local>2.7)
    if surprised:
        # surprised O O
        for ex in (-14,14):
            d.ellipse([cx+ex-7,cy-14,cx+ex+7,cy], fill=(255,255,255,255), outline=(148,163,184,255), width=1)
            d.ellipse([cx+ex-2,cy-9+look,cx+ex+2,cy-5+look], fill=(255,255,255,255))
        # sweat drop
        sd=5*abs(math.sin(t*3))
        d.ellipse([cx+40,cy-28+sd,cx+48,cy-16+sd], fill=(147,197,253,220), outline=(59,130,246,255), width=1)
    elif act_idx in (5,6):
        d.arc([cx-24,cy-16,cx-6,cy+2],200,340, fill=(255,255,255,255), width=3)
        d.arc([cx+6,cy-16,cx+24,cy+2],200,340, fill=(255,255,255,255), width=3)
    else:
        blink=(int(t*2.2)%8)==0
        if blink:
            d.line([(cx-20,cy-8),(cx-8,cy-8)], fill=(255,255,255,255), width=3)
            d.line([(cx+8,cy-8),(cx+20,cy-8)], fill=(255,255,255,255), width=3)
        else:
            for ex in (-14,14):
                d.ellipse([cx+ex-6,cy-14,cx+ex+6,cy-2], fill=(255,255,255,255))
                d.ellipse([cx+ex-2,cy-11+look,cx+ex+1,cy-8+look], fill=(30,41,59,255))
    # mouth RMS
    a=float(clamp01(amp))
    if act_idx in (5,6) and a < 0.15:
        d.arc([cx-10,cy+24,cx+10,cy+38],20,160, fill=(17,24,39,255), width=2)
    elif a < 0.12:
        d.arc([cx-10,cy+28,cx+10,cy+38],20,160, fill=(17,24,39,255), width=2)
    elif a < 0.28:
        rr(d,[cx-8,cy+28,cx+8,cy+36],3,fill=(17,24,39,255))
    elif a < 0.45:
        rr(d,[cx-10,cy+26,cx+10,cy+38],4,fill=(17,24,39,255)); rr(d,[cx-6,cy+30,cx+6,cy+36],3,fill=(239,68,68,255))
    elif a < 0.65:
        rr(d,[cx-12,cy+24,cx+12,cy+42],5,fill=(17,24,39,255)); rr(d,[cx-7,cy+30,cx+7,cy+38],3,fill=(239,68,68,255))
    else:
        d.ellipse([cx-9,cy+26,cx+9,cy+42], fill=(17,24,39,255)); d.ellipse([cx-5,cy+31,cx+5,cy+39], fill=(239,68,68,255))
    # small arm
    wavey=math.sin(t*4.2)*8
    d.line([(cx+54,cy+10),(cx+78,cy-8+wavey)], fill=(17,24,39,255), width=4)
    d.ellipse([cx+74,cy-14+wavey,cx+88,cy+0+wavey], fill=(255,255,255,255), outline=(17,24,39,255), width=2)

def make_inner():
    img = Image.new('RGBA',(INNER_W, INNER_H),(255,255,255,255))
    d = ImageDraw.Draw(img,'RGBA')
    # faint grid inside
    for y in range(0,INNER_H,44):
        for x in range(0,INNER_W,44):
            d.ellipse([x-1,y-1,x+1,y+1], fill=(17,24,39,6))
    return img, d

def paste_inner(frame, inner):
    # rounded bottom mask
    mask = Image.new('L',(INNER_W,INNER_H),0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([0,0,INNER_W,INNER_H], radius=20, fill=255)
    # but top corners should square (meet chrome)? easier just rounded all
    frame.paste(inner.convert('RGB'), (INNER_X0, INNER_Y0), mask)

def draw_app_frame(img, d, fnt, url, status, accent, shake=(0,0)):
    sx,sy = int(shake[0]), int(shake[1])
    x0,y0,x1,y1 = APP_X0+sx, APP_Y0+sy, APP_X1+sx, APP_Y1+sy
    shadow_box(img,[x0,y0,x1,y1],r=20,fill=(255,255,255,255),outline=(17,24,39,255),width=4,shadow=(17,24,39,20),off=(4,4),blur=6)
    d=ImageDraw.Draw(img,'RGBA')
    # chrome bar
    rr(d,[x0,y0,x1,y0+54],20,fill=(248,250,252,255))
    d.rectangle([x0,y0+40,x1,y0+54], fill=(248,250,252,255)) # square bottom of chrome
    d.line([(x0,y0+54),(x1,y0+54)], fill=(229,231,235,255), width=2)
    for i,c in enumerate([(239,68,68,255),(245,158,11,255),(34,197,94,255)]):
        d.ellipse([x0+18+i*26,y0+18,x0+32+i*26,y0+32], fill=c)
    # url bar
    ux0,ux1 = x0+210, x1-170
    rr(d,[ux0,y0+10,ux1,y0+44],10,fill=(243,244,246,255),outline=(229,231,235,255),width=1)
    utw,_=tw(d,url,fnt["small"])
    d.text((ux0+14,y0+14), url, font=fnt["small"], fill=(75,85,99,255))
    # status pill
    if status=='LIVE':
        bc,fc=(219,234,254,255),(37,99,235,255)
    elif status=='AT RISK':
        bc,fc=(254,226,226,255),(220,38,38,255)
    else:
        bc,fc=(220,252,231,255),(5,150,105,255)
    bw=120; bx=x1-28-bw; by=y0+11
    rr(d,[bx,by,bx+bw,by+34],10,fill=bc,outline=fc,width=2)
    stw,_=tw(d,status,fnt["tiny2"])
    d.text((bx+(bw-stw)/2,by+5), status, font=fnt["tiny2"], fill=fc)
    # clip content area (clear)
    d.rectangle([x0+2,y0+55,x1-2,y1-2], fill=(255,255,255,255))


def scene1(inner, d, fnt, local, t):
    # dashboard
    d.text((40,30), "Dashboard", font=fnt["mid"], fill=INK+(255,))
    # metrics
    rr(d,[40,110,420,270],18,fill=(248,250,252,255),outline=(229,231,235,255),width=2)
    d.text((64,132), "Bill today", font=fnt["small"], fill=MUTED+(255,))
    d.text((64,186), "$0.00", font=fnt["mid"], fill=INK+(255,))
    rr(d,[450,110,860,270],18,fill=(248,250,252,255),outline=(229,231,235,255),width=2)
    d.text((474,132), "Attacks", font=fnt["small"], fill=MUTED+(255,))
    d.text((474,186), "0", font=fnt["mid"], fill=INK+(255,))
    rr(d,[40,310,860,450],18,fill=(255,255,255,255),outline=(229,231,235,255),width=2)
    d.text((64,342), "PRO PLAN", font=fnt["bodyb"], fill=INK+(255,))
    d.text((64,392), "$49 / month", font=fnt["small"], fill=MUTED+(255,))
    # deploy bar
    p = clamp01(local/2.0)
    rr(d,[40,500,860,562],14,fill=(243,244,246,255),outline=(229,231,235,255),width=2)
    rr(d,[40,500,40+int(820*p),562],14,fill=(37,99,235,220))
    d.text((60,576), f"Deploying... {int(p*100)}%", font=fnt["small"], fill=MUTED+(255,))
    # sparkline (taller, thicker, subtle fill)
    pts=[]
    for i in range(24):
        x=60+i*33
        y=740 - int(34*math.sin(i*0.35 + t*0.8)) - int(i*1.5)
        pts.append((x,y))
    if len(pts)>1:
        d.line(pts, fill=(96,165,250,220), width=4)
        poly = pts + [(pts[-1][0],760),(pts[0][0],760)]
        d.polygon(poly, fill=(219,234,254,120))

def scene2(inner, d, fnt, local, t):
    # GitHub-like view
    d.rectangle([0,0,INNER_W,72], fill=(246,248,250,255))
    d.line([(0,72),(INNER_W,72)], fill=(209,213,219,255), width=1)
    d.text((24,20), "you / paymate", font=fnt["bodyb"], fill=(37,99,235,255))
    draw_auto_pill(d, 0, 16, "Public", fnt["smallb"], (254,226,226,255), (220,38,38,255), (220,38,38,255), pad_x=16, pad_y=6, align="right", max_x=900)
    # file tabs
    rr(d,[24,92,140,132],8,fill=(255,255,255,255),outline=(209,213,219,255),width=1)
    d.text((48,100), ".env", font=fnt["smallb"], fill=(220,38,38,255))
    # code area
    rr(d,[24,150,900,560],12,fill=(255,255,255,255),outline=(209,213,219,255),width=2)
    d.rectangle([24,150,90,560], fill=(248,250,252,255))
    d.line([(90,150),(90,560)], fill=(229,231,235,255), width=1)
    lines=[
        (1,"APP_NAME=PayMate",(31,41,55,255),None),
        (2,"PORT=3000",(31,41,55,255),None),
        (3,"OPENAI_API_KEY=sk_live_9f8a7c2e...",(185,28,28,255),(254,242,242,255)),
        (4,"NODE_ENV=production",(31,41,55,255),None),
        (5,"DB_URL=postgres://...",(31,41,55,255),None),
        (6,"# TODO: rotate keys",(107,114,128,255),None),
    ]
    for i,(ln,text,col,bg) in enumerate(lines):
        yy=180+i*58
        if bg:
            d.rectangle([92,yy-10,898,yy+42], fill=bg)
        d.text((48,yy), str(ln), font=fnt["mono"], fill=(156,163,175,255))
        d.text((110,yy), text, font=fnt["mono"], fill=col)
    # scanner beam
    scan_p = clamp01((local-0.6)/1.2)
    beam_y = 180 + 2*58 + 16
    bx = 110 + int(680*scan_p)
    if local>0.6:
        d.line([(110,beam_y),(bx,beam_y)], fill=(220,38,38,140), width=2)
        d.ellipse([bx-10,beam_y-10,bx+10,beam_y+10], outline=(220,38,38,200), width=2)
        d.line([(bx-22,beam_y),(bx+22,beam_y)], fill=(220,38,38,100), width=1)
        d.line([(bx,beam_y-22),(bx,beam_y+22)], fill=(220,38,38,100), width=1)
    # match callout (below line 6 / banner row, not over key)
    if local>1.8:
        draw_auto_pill(d, 0, 588, "BOT SCANNER MATCH: 1.8s", fnt["smallb"], (254,226,226,255), (220,38,38,255), (220,38,38,255), pad_x=18, pad_y=8, align="right", max_x=900)
    # EXPOSED stamp (below code block, in open bottom margin)
    if local>2.4:
        shx,shy = cam_shake(local,2.5,dur=0.18,mag=4)
        stamp=Image.new('RGBA',(420,140),(0,0,0,0))
        sd=ImageDraw.Draw(stamp,'RGBA')
        draw_auto_pill(sd, 10, 10, "EXPOSED", fnt["mid"], (254,226,226,235), (220,38,38,255), (220,38,38,255), pad_x=34, pad_y=18, radius=14)
        stamp=stamp.rotate(-8, expand=1, resample=Image.BICUBIC)
        inner.alpha_composite(stamp,(int(260+shx), int(620+shy)))
    # pulsing radar ring
    if local>1.2:
        rr0 = 30 + ((local*100)%140)
        alpha=max(0,100-int(rr0*0.6))
        d.ellipse([420-rr0,296-rr0,420+rr0,296+rr0], outline=(220,38,38,alpha), width=2)

def scene3(inner, d, fnt, local, t):
    # top: logs
    rr(d,[24,20,900,310],16,fill=(15,23,42,255),outline=(51,65,85,255),width=2)
    d.text((44,36), "Live requests", font=fnt["smallb"], fill=(148,163,184,255))
    draw_auto_pill(d, 0, 32, "10,000 req/min", fnt["tiny2"], (127,29,29,255), (239,68,68,255), (252,165,165,255), pad_x=14, pad_y=6, align="right", max_x=880)
    base = int(local*8)
    for i in range(6):
        ln = base + i
        yy = 84 + i*34
        txt = f"POST /api/ai   200 OK   ({10 + (ln*7)%30}ms)   bot-{1000+ln%90}"
        col = (252,165,165,255) if i%3==0 else (203,213,225,255)
        d.text((44,yy), txt, font=fnt["tiny2"], fill=col)
    # bottom chart + gauge (larger)
    d.text((24,335), "Usage cost", font=fnt["smallb"], fill=INK+(255,))
    rr(d,[24,370,640,760],16,fill=(255,255,255,255),outline=(229,231,235,255),width=2)
    for gy in [430,500,570,640,710]:
        d.line([(44,gy),(620,gy)], fill=(243,244,246,255), width=1)
    p = clamp01(local/4.0)
    pts=[]
    for i in range(30):
        frac=i/29
        x=44+frac*560
        yv = (frac**1.8) * (0.3 + 0.7*p)
        y=730 - yv*280
        pts.append((x,y))
    if len(pts)>1:
        d.line(pts, fill=(239,68,68,255), width=4)
        poly = pts + [(pts[-1][0],730),(pts[0][0],730)]
        d.polygon(poly, fill=(254,226,226,180))
        d.ellipse([pts[-1][0]-7,pts[-1][1]-7,pts[-1][0]+7,pts[-1][1]+7], fill=(239,68,68,255))
    val = int(lerp(0,4200, ease_in_out_cubic(clamp01(local/3.8))))
    d.text((44,386), f"${val:,}", font=fnt["mid"], fill=(220,38,38,255))
    if val >= 4000:
        draw_auto_pill(d, 260, 390, "NO LIMIT HIT!", fnt["smallb"], (254,226,226,255), (220,38,38,255), (220,38,38,255), pad_x=16, pad_y=8)
    else:
        d.text((260,404), "and rising", font=fnt["small"], fill=MUTED+(255,))
    # thermometer
    gx,gy0 = 700,400
    rr(d,[gx,gy0,gx+70,gy0+320],20,fill=(243,244,246,255),outline=(17,24,39,255),width=3)
    for tick,lab in [(0,"$0"),(130,"$2K"),(260,"$4K")]:
        ty = gy0+300-tick
        d.line([(gx-10,ty),(gx,ty)], fill=(107,114,128,255), width=2)
        d.text((gx-54,ty-10), lab, font=fnt["tiny2"], fill=MUTED+(255,))
    fillh=int(280*clamp01(val/4200))
    rr(d,[gx+10,gy0+300-fillh,gx+60,gy0+302],12,fill=(239,68,68,255))
    d.ellipse([gx-2,gy0+286,gx+72,gy0+360], fill=(239,68,68,255), outline=(17,24,39,255), width=3)
    if val>1500:
        for i in range(3):
            py = gy0+30 - ((t*50+i*35)%100)
            px = gx+35 + math.sin(t*3+i)*10
            aa=max(0,120-int(((t*50+i*35)%100)))
            d.ellipse([px-10,py-8,px+10,py+8], fill=(203,213,225,aa))

def scene4(inner, d, fnt, local, t):
    # Top checkout pane y_in 0..315
    d.rectangle([0,0,INNER_W,315], fill=(255,255,255,255))
    d.text((40,20), "Checkout", font=fnt["smallb"], fill=MUTED+(255,))
    rr(d,[40,52,892,300],20,fill=(255,255,255,255),outline=(229,231,235,255),width=2)
    d.text((74,76), "PRO PLAN", font=fnt["bodyb"], fill=INK+(255,))
    d.text((74,112), "Everything you need to ship fast", font=fnt["small"], fill=MUTED+(255,))
    # price
    price = "$49" if local < 3.0 else "$0"
    pcol = (17,24,39,255) if local < 3.0 else (220,38,38,255)
    d.text((74,156), price, font=fnt["big"], fill=pcol)
    d.text((200,178), "/ month", font=fnt["body"], fill=MUTED+(255,))
    # buy button
    btn_fill = (37,99,235,255) if local < 4.4 else (29,78,216,255)
    rr(d,[560,150,840,218],14,fill=btn_fill,outline=(17,24,39,255),width=2)
    btw,_=tw(d,"BUY NOW",fnt["bodyb"])
    d.text((560+(280-btw)/2,168), "BUY NOW", font=fnt["bodyb"], fill=(255,255,255,255))

    # devtools panel slides up
    panel_y = 315
    panel_top = int(lerp(INNER_H, panel_y, ease_out_back(clamp01((local-1.0)/0.5),1.1))) if local>1.0 else INNER_H
    if local>1.0:
        d.rectangle([0,panel_top,INNER_W,INNER_H], fill=(255,255,255,255))
        d.line([(0,panel_top),(INNER_W,panel_top)], fill=(203,213,219,255), width=2)
        # tab strip
        ty0 = panel_top
        d.rectangle([0,ty0,INNER_W,ty0+46], fill=(243,244,246,255))
        d.line([(0,ty0+46),(INNER_W,ty0+46)], fill=(209,213,219,255), width=1)
        d.text((16,ty0+12), "[->]", font=fnt["tiny2"], fill=(107,114,128,255))
        tabs=["Elements","Console","Sources","Network"]
        tx=86
        for tab in tabs:
            col = (37,99,235,255) if (tab=="Elements" and local<4.4) else ((37,99,235,255) if (tab=="Network" and local>=4.4) else (75,85,99,255))
            d.text((tx,ty0+12), tab, font=fnt["small"], fill=col)
            tww,_=tw(d,tab,fnt["small"])
            if (tab=="Elements" and local<4.4) or (tab=="Network" and local>=4.4):
                d.rectangle([tx,ty0+42,tx+tww,ty0+45], fill=(37,99,235,255))
            tx += tww + 28
        # left DOM pane
        split_x = 610
        d.line([(split_x,ty0+46),(split_x,INNER_H)], fill=(229,231,235,255), width=1)
        dom_y = ty0+62
        dom = [
            ('  <div class="checkout-card">',(124,58,237,255)),
            ('    <h3>Pro Plan</h3>',(124,58,237,255)),
            ('    <div class="price-wrap">',(124,58,237,255)),
            ('      <span>$</span>',(124,58,237,255)),
            ('      <span class="price">49</span>',(180,83,9,255)),
            ('      <span>/ month</span>',(124,58,237,255)),
            ('    </div>',(124,58,237,255)),
            ('    <button class="btn-buy">BUY NOW</button>',(124,58,237,255)),
            ('  </div>',(124,58,237,255)),
        ]
        edited = local >= 3.4
        for i,(line,col) in enumerate(dom):
            yy = dom_y + i*40
            if yy > INNER_H-30: break
            if i==4:
                row_col = (219,234,254,255) if (1.6 < local < 4.4) else None
                if row_col: d.rectangle([8,yy-4,split_x-8,yy+32], fill=row_col)
                if edited:
                    line = '      <span class="price">0</span>'
                d.text((16,yy), line, font=fnt["mono"], fill=(220,38,38,255) if edited else col)
                if 2.6 < local < 3.4:
                    caret_x = 16 + tw(d,'      <span class="price">4',fnt["mono"])[0]
                    if int(local*4)%2==0:
                        d.rectangle([caret_x,yy-2,caret_x+2,yy+28], fill=(17,24,39,255))
            else:
                d.text((16,yy), line, font=fnt["mono"], fill=col)
        # right styles pane
        sx0 = split_x+14
        d.text((sx0,dom_y), "Styles", font=fnt["smallb"], fill=INK+(255,))
        d.text((sx0+90,dom_y), "Computed", font=fnt["small"], fill=MUTED+(255,))
        d.line([(sx0,dom_y+34),(INNER_W-16,dom_y+34)], fill=(229,231,235,255), width=1)
        style = [".price {", "  font-size: 32px;", "  font-weight: 700;", "  color: #111827;", "}"]
        for i,sl in enumerate(style):
            d.text((sx0, dom_y+50+i*34), sl, font=fnt["tiny2"], fill=(75,85,99,255))
        if local>3.2:
            draw_auto_pill(d, 0, INNER_H-58, "Edit as HTML: $49 -> $0", fnt["tiny2"], (255,255,255,255), (209,213,219,255), (75,85,99,255), pad_x=14, pad_y=6, align="right", max_x=INNER_W-20)

        # blue highlight box on top $49 (translucent, readable)
        if 1.6 < local < 4.2:
            overlay = Image.new('RGBA',(120,56),(14,165,233,42))
            inner.alpha_composite(overlay,(72,150))
            d=ImageDraw.Draw(inner,'RGBA')
            d.rectangle([72,150,192,206], outline=(2,132,199,255), width=2)
            # tooltip below $49 but above devtools panel
            tip_y = 228
            if tip_y < panel_top - 34:
                draw_auto_pill(d, 74, tip_y, "span.price | 68x34 | #111827", fnt["tiny2"], (2,132,199,255), (2,132,199,255), (255,255,255,255), pad_x=10, pad_y=6)

    # cursor animation
    if local > 0.4:
        if local < 1.2:
            p=clamp01((local-0.4)/0.8); cux=lerp(760,120,p); cuy=lerp(120,180,p)
        elif local < 2.6:
            # park off text while inspecting/editing
            cux,cuy=300,260
        elif local < 4.2:
            p=clamp01((local-2.6)/0.8); cux=lerp(300,700,p); cuy=lerp(260,184,p)
        elif local < 4.6:
            cux,cuy=700,184 + (3 if int(local*10)%2==0 else 0)
        else:
            # rest >=36px right of PRO UNLOCKED pill (pill ends around 860)
            p=clamp01((local-4.6)/0.6); cux=lerp(700,900,p); cuy=lerp(184,250,p)
        cursor=[(cux,cuy),(cux,cuy+34),(cux+10,cuy+26),(cux+16,cuy+38),(cux+22,cuy+36),(cux+15,cuy+24),(cux+28,cuy+24)]
        d.polygon(cursor, fill=(17,24,39,255), outline=(255,255,255,255))

    # aftermath in dedicated result strip below BUY NOW (no overlap)
    if local > 4.8:
        if local < 5.1:
            d.rectangle([40,52,892,62], fill=(255,0,0,60))
            d.rectangle([40,290,892,300], fill=(0,120,255,60))
        draw_auto_pill(d, 430, 232, "PAID: $0.00", fnt["smallb"], (254,226,226,240), (220,38,38,255), (220,38,38,255), pad_x=16, pad_y=8)
        draw_auto_pill(d, 640, 232, "PRO UNLOCKED", fnt["smallb"], (220,252,231,240), (5,150,105,255), (5,150,105,255), pad_x=16, pad_y=8)
    # continuous motion
    pr = 4 + 2*math.sin(t*6)
    d.ellipse([520-pr, 339-pr, 520+pr, 339+pr], fill=(239,68,68,200))

def scene5(inner, d, fnt, local, t):
    # always show dashboard base (never blank)
    d.text((40,30), "Dashboard", font=fnt["mid"], fill=INK+(255,))
    rr(d,[40,110,420,260],18,fill=(248,250,252,255),outline=(229,231,235,255),width=2)
    d.text((64,130), "Bill today", font=fnt["small"], fill=MUTED+(255,))
    # bill rolls back
    if local < 1.2:
        val = int(lerp(4200, 0, clamp01(local/1.0)))
        d.text((64,180), f"${val:,}", font=fnt["mid"], fill=(220,38,38,255))
    else:
        d.text((64,180), "$0.00", font=fnt["mid"], fill=(5,150,105,255))
    rr(d,[450,110,860,260],18,fill=(248,250,252,255),outline=(229,231,235,255),width=2)
    d.text((474,130), "Attacks", font=fnt["small"], fill=MUTED+(255,))
    atk = "breach" if local < 1.0 else "0"
    col = (220,38,38,255) if local < 1.0 else (5,150,105,255)
    d.text((474,180), atk, font=fnt["mid"], fill=col)
    rr(d,[40,300,860,430],18,fill=(255,255,255,255),outline=(229,231,235,255),width=2)
    d.text((64,330), "PRO PLAN", font=fnt["bodyb"], fill=INK+(255,))
    d.text((64,378), "$49 / month", font=fnt["small"], fill=MUTED+(255,))
    # amber overlay tint (translucent, not blank)
    overlay = Image.new('RGBA',(INNER_W,INNER_H),(254,243,199,55))
    inner.alpha_composite(overlay)
    d=ImageDraw.Draw(inner,'RGBA')
    # timeline scrub bar
    rr(d,[60,520,872,620],18,fill=(255,255,255,240),outline=(217,119,6,255),width=3)
    d.text((90,548), "00:00", font=fnt["smallb"], fill=(5,150,105,255))
    d.text((760,548), "00:45", font=fnt["smallb"], fill=(180,83,9,255))
    # progress back across full act
    p = clamp01(local / max(0.01, 5.2))  # full act duration normalized
    # smooth across actual local range
    p = clamp01(local / 4.8)
    x = int(lerp(760,170, ease_in_out_cubic(p)))
    d.line([(170,580),(760,580)], fill=(229,231,235,255), width=6)
    d.line([(x,580),(760,580)], fill=(217,119,6,255), width=6)
    d.ellipse([x-14,566,x+14,594], fill=(217,119,6,255), outline=(17,24,39,255), width=2)
    d.text((max(80,min(700,x-30)),598), "<< REWIND", font=fnt["tiny2"], fill=(180,83,9,255))
    # spinning rewind dial
    cx,cy=466,700
    r=54
    rr(d,[cx-r-10,cy-r-10,cx+r+10,cy+r+10],r+10,fill=(254,243,199,255),outline=(217,119,6,255),width=4)
    ang = -local*6
    for i in range(3):
        a=ang+i*math.pi*2/3
        d.arc([cx-r,cy-r,cx+r,cy+r], math.degrees(a), math.degrees(a)+40, fill=(217,119,6,200), width=5)
    d.polygon([(cx-12,cy),(cx+8,cy-14),(cx+8,cy+14)], fill=(217,119,6,255))
    d.polygon([(cx+8,cy),(cx+28,cy-14),(cx+28,cy+14)], fill=(217,119,6,255))
    return d

def scene6(inner, d, fnt, local, t):
    # header
    d.text((24,18), "PayMate.app Security Checklist", font=fnt["bodyb"], fill=INK+(255,))
    done = 0
    for st in [0.2,1.5,2.8]:
        if local > st+0.35: done += 1
    pill = f"{done}/3 locked"
    draw_auto_pill(d, 0, 12, pill, fnt["smallb"], (220,252,231,255) if done==3 else (254,243,199,255), (5,150,105,255) if done==3 else (217,119,6,255), (5,150,105,255) if done==3 else (180,83,9,255), pad_x=18, pad_y=8, align="right", max_x=908)

    rows=[
        ("1. SECRETS ON SERVER","Move .env keys to backend vault", 0.2),
        ("2. 60/min RATE LIMIT","Cap abusive traffic automatically", 1.5),
        ("3. VERIFY PRICE","Ignore browser-edited prices", 2.8),
    ]
    for i,(title,sub,st) in enumerate(rows):
        y0 = 78 + i*232
        y1 = y0 + 212
        rr(d,[24,y0,908,y1],18,fill=(255,255,255,255),outline=(229,231,235,255),width=2)
        # left column x 24..450 (width 426)
        d.text((50,y0+24), title, font=fnt["bodyb"], fill=INK+(255,))
        draw_wrapped_text(d, sub, fnt["small"], 380, 50, y0+72, line_gap=6, color=MUTED+(255,), max_lines=2)
        locked = local > st+0.35
        sc = (220,252,231,255) if locked else (243,244,246,255)
        se = (5,150,105,255) if locked else (209,213,219,255)
        stxt = "LOCKED" if locked else "OPEN"
        draw_auto_pill(d, 50, y0+142, stxt, fnt["smallb"], sc, se, (5,150,105,255) if locked else MUTED+(255,), pad_x=22, pad_y=8)
        # right column x 474..860
        ax0,ay0,ax1,ay1 = 474,y0+18,860,y1-18
        rr(d,[ax0,ay0,ax1,ay1],14,fill=(248,250,252,255),outline=(229,231,235,255),width=1)
        if i==0:
            d.text((494,ay0+60), "sk_live_...", font=fnt["mono"], fill=(220,38,38,255) if not locked else (156,163,175,255))
            door_p = clamp01((local-st)/0.4)
            dx = int(lerp(ax0+10, ax0+150, ease_out_back(door_p,1.2)))
            rr(d,[ax0+10,ay0+20,dx,ay1-20],10,fill=(236,253,245,255),outline=(5,150,105,255),width=3)
            if door_p>0.9:
                draw_auto_pill(d, ax0+36, ay0+62, "VAULTED", fnt["smallb"], (220,252,231,255), (5,150,105,255), (5,150,105,255), pad_x=20, pad_y=8)
        elif i==1:
            gate_x = ax0+150
            draw_auto_pill(d, gate_x-74, ay0+6, "60/min", fnt["smallb"], (254,243,199,255), (217,119,6,255), (5,150,105,255), pad_x=14, pad_y=6)
            d.rectangle([gate_x,ay0+44,gate_x+14,ay1-14], fill=(5,150,105,255), outline=(17,24,39,255))
            for k in range(6):
                tt=((local*1.3)+k*0.16)%1.0
                bx = lerp(ax0+20, gate_x-10, tt)
                by = ay0+56 + (k%3)*34
                is_bot = k%2==0
                if is_bot and bx > gate_x-40 and local>st+0.2:
                    bx = gate_x-40 - (tt-0.6)*180
                    d.line([(bx-6,by-6),(bx+6,by+6)], fill=(220,38,38,200), width=2)
                    d.line([(bx+6,by-6),(bx-6,by+6)], fill=(220,38,38,200), width=2)
                else:
                    col=(220,38,38,200) if is_bot else (5,150,105,220)
                    d.line([(bx-14,by),(bx+10,by)], fill=col, width=3)
            for k in range(3):
                tt=((local*0.9)+k*0.33)%1.0
                gx = lerp(gate_x+30, ax1-20, tt)
                gy = ay1-20
                d.ellipse([gx-5,gy-5,gx+5,gy+5], fill=(5,150,105,220))
        else:
            p = clamp01((local-st)/0.5)
            px = lerp(ax0+20, ax0+150, min(1,p*1.5))
            blocked = p>0.5
            if not blocked:
                draw_auto_pill(d, px, ay0+55, "{price:0}", fnt["tiny2"], (254,226,226,255), (220,38,38,255), (220,38,38,255), pad_x=12, pad_y=6)
            else:
                draw_auto_pill(d, ax0+20, ay0+104, "BLOCKED", fnt["smallb"], (254,226,226,255), (220,38,38,255), (220,38,38,255), pad_x=16, pad_y=8)
            sx,sy2=ax0+190,ay0+86
            d.polygon([(sx,sy2-30),(sx+30,sy2-12),(sx+30,sy2+16),(sx,sy2+38),(sx-30,sy2+16),(sx-30,sy2-12)], fill=(220,252,231,255), outline=(5,150,105,255), width=3)
            d.line([(sx-10,sy2+4),(sx-2,sy2+14),(sx+14,sy2-8)], fill=(5,150,105,255), width=3)
            if p>0.7:
                draw_auto_pill(d, ax0+230, ay0+56, "$49 VERIFIED", fnt["smallb"], (220,252,231,255), (5,150,105,255), (5,150,105,255), pad_x=16, pad_y=8)

def scene7(inner, d, fnt, local, t):
    # clean centered outro card inside viewport (no dashboard)
    cx,cy=INNER_W//2, 170
    d.polygon([(cx,cy-70),(cx+70,cy-30),(cx+70,cy+40),(cx,cy+95),(cx-70,cy+40),(cx-70,cy-30)], fill=(220,252,231,255), outline=(5,150,105,255), width=5)
    d.line([(cx-24,cy+10),(cx-4,cy+34),(cx+34,cy-18)], fill=(5,150,105,255), width=6)
    # APP SECURED auto pill
    draw_auto_pill(d, INNER_W//2, 240, "APP SECURED", fnt["mid"], (220,252,231,255), (5,150,105,255), (5,150,105,255), pad_x=28, pad_y=12, align="center")
    d.text((INNER_W//2-150,330), "3 fixes before you ship.", font=fnt["body"], fill=MUTED+(255,))
    # SAVE + SHARE (48px gap)
    draw_auto_pill(d, 250, 400, "SAVE", fnt["bodyb"], (254,243,199,255), (217,119,6,255), (120,53,15,255), pad_x=44, pad_y=14)
    # bookmark icon
    ix,iy=276,418
    d.line([(ix,iy),(ix,iy+38),(ix+12,iy+28),(ix+24,iy+38),(ix+24,iy),(ix,iy)], fill=(180,83,9,255), width=2)
    draw_auto_pill(d, 478, 400, "SHARE", fnt["bodyb"], (224,242,254,255), (14,165,233,255), (3,105,161,255), pad_x=44, pad_y=14)
    pxp,pyp=506,438
    d.polygon([(pxp-14,pyp),(pxp+18,pyp-8),(pxp-2,pyp+14)], fill=(14,165,233,255))
    # FOLLOW button
    bw,bh=340,76
    bx,by=INNER_W//2-bw//2,525
    clicked = local>1.8
    shadow_box(inner,[bx,by,bx+bw,by+bh],r=20,fill=((5,150,105,255) if clicked else (17,24,39,255)),outline=(17,24,39,255),width=3,shadow=(17,24,39,25),off=(5,5))
    d=ImageDraw.Draw(inner,'RGBA')
    label="FOLLOWING" if clicked else "FOLLOW"
    tww,_=tw(d,label,fnt["bodyb"])
    tx=INNER_W//2-tww/2 - (18 if clicked else 0)
    d.text((tx,by+20), label, font=fnt["bodyb"], fill=(255,255,255,255))
    if clicked:
        cxk=tx+tww+26
        d.line([(cxk-10,by+40),(cxk,by+52),(cxk+18,by+26)], fill=(255,255,255,255), width=4)
    # cursor
    def _bez(p0,p1,p2,tt):
        u=1-tt
        return (u*u*p0[0]+2*u*tt*p1[0]+tt*tt*p2[0], u*u*p0[1]+2*u*tt*p1[1]+tt*tt*p2[1])
    rest_x = bx+bw+60
    rest_y = by+38
    click_x,click_y = INNER_W//2, by+38
    if local < 1.6:
        p=ease_out(clamp01((local-0.6)/0.8))
        cux,cuy=_bez((860,700),(820,420),(click_x,click_y),p); press=False
    elif local < 1.9:
        cux,cuy=click_x,click_y+(3 if int(local*12)%2==0 else 0); press=True
    else:
        p=ease_out(clamp01((local-1.9)/0.4))
        cux,cuy=_bez((click_x,click_y),(760,420),(rest_x,rest_y),p); press=False
    if local>0.5:
        cursor=[(cux,cuy),(cux,cuy+36),(cux+10,cuy+28),(cux+18,cuy+42),(cux+24,cuy+38),(cux+16,cuy+24),(cux+30,cuy+24)]
        d.polygon(cursor, fill=(17,24,39,255), outline=(255,255,255,255))
        if press:
            d.ellipse([cux-16,cuy-16,cux+16,cuy+16], outline=(124,58,237,180), width=2)

def scene5_dispatch(inner, d, fnt, local, t):
    return scene5(inner,d,fnt,local,t)

SCENE_FUNCS = [scene1, scene2, scene3, scene4, scene5_dispatch, scene6, scene7]


def assemble_frame(act_idx, act, local, global_t, fnt, amp):
    frame = make_canvas()
    d = ImageDraw.Draw(frame,'RGBA')
    # header
    draw_header(frame, d, fnt, act_idx, act, local, global_t)
    # confetti behind window on outer margins only (act 7)
    if act_idx == 6:
        rng=random.Random(77)
        cols=[(37,99,235),(234,88,12),(5,150,105),(124,58,237),(217,119,6),(236,72,153)]
        for i in range(26):
            x = rng.choice(list(range(10,50)) + list(range(1000,1070)))
            y0c=rng.randint(160,1500)
            yy=(y0c + global_t*120 + i*30) % 1500
            col=cols[i%len(cols)]; sz=rng.randint(4,8)
            d.rectangle([x-sz,yy-sz//2,x+sz,yy+sz//2], fill=col+(160,))
    # app frame + inner clipped content
    url_map=["paymate.app","github.com/you/paymate/blob/main/.env","paymate.app/usage","paymate.app/checkout","paymate.app","paymate.app","paymate.app"]
    status_map=["LIVE","AT RISK","AT RISK","AT RISK","REWINDING","SECURED","SECURED"]
    if act_idx==0 and local>2.7: status_map=["AT RISK"]+status_map[1:]
    # small camera shake for key moments
    shake=(0,0)
    if act_idx==0 and local>3.0: shake=cam_shake(local,3.0,0.2,5)
    if act_idx==1 and local>2.5: shake=cam_shake(local,2.5,0.18,5)
    if act_idx==3 and local>5.0: shake=cam_shake(local,5.0,0.2,5)
    if act_idx==5:
        for st in [0.55,1.85,3.15]:
            if abs(local-st)<0.2: shake=cam_shake(local,st,0.16,5)
    draw_app_frame(frame, ImageDraw.Draw(frame,'RGBA'), fnt, url_map[act_idx], status_map[act_idx], act['accent'], shake=shake)
    inner, idr = make_inner()
    SCENE_FUNCS[act_idx](inner, idr, fnt, local, global_t)
    paste_inner(frame, inner)
    # mascot (single)
    draw_mascot(frame, fnt, global_t, act_idx, amp, local)
    # status label right of mascot
    status_label = ["STATUS: LIVE","STATUS: EXPOSED","STATUS: LEAKING","STATUS: HACKED","STATUS: REWINDING","STATUS: FIXING","STATUS: SAFE"][act_idx]
    if act_idx==0 and local>2.7: status_label = "STATUS: AT RISK"
    if act_idx==4: status_label = "STATUS: REWINDING" 
    sl_col = (220,38,38,180) if act_idx in (1,2,3) else ((180,83,9,180) if act_idx==4 else (5,150,105,180))
    d=ImageDraw.Draw(frame,'RGBA')
    d.text((260,1255), status_label, font=fnt["smallb"], fill=sl_col)
    # terminal
    line1,line2 = TERMINAL[act_idx]
    draw_terminal(frame, fnt, line1, line2, act['accent'], local)
    return frame.convert('RGB')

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
    total = round(total + 0.2, 3)

    print('ACT TABLE (act_idx | tts_sec | act_sec | first_words ... last_words)')
    for i,s in enumerate(planned):
        words=s['spoken'].split()
        head=' '.join(words[:4]); tail=' '.join(words[-4:])
        print(f"{i} | {s['tts']:.3f} | {s['dur']:.3f} | {head} ... {tail}")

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
    bed = work/'bed.wav'
    make_bed(bed, total)
    seg_wavs=[(s['wav'], s['start']) for s in planned]
    mix = work/'mix.mp3'
    mix_audio(seg_wavs, bed, sfx_wav, mix, total)

    fnt=F()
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
        seg = planned[-1]
        for s in planned:
            if s['start'] <= gt < s['start']+s['dur'] + 0.1:
                seg=s; break
        local = max(0.0, min(seg['dur'], gt - seg['start']))
        act_idx = seg['act']
        act = dict(ACTS[act_idx]); act['dur']=seg['dur']
        rms = seg.get('_rms')
        amp = float(rms[min(len(rms)-1,int(local*FPS))]) if rms is not None and len(rms)>0 else 0.0
        frame = assemble_frame(act_idx, act, local, gt, fnt, amp)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    rc=proc.wait()
    if rc!=0:
        raise RuntimeError(f'ffmpeg failed rc={rc}')
    return {'out':str(out), 'duration':total, 'frames':total_frames}


def main():
    out = Path(r"F:\agentic-videos\exports\vibe_coded_app_hacked_45s_white_v3.mp4")
    work = Path(r"F:\agentic-videos\exports\vibe_coded_app_hacked_assets\work_v3")
    report = render(out, work)
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    main()
