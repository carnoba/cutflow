import subprocess, json, sys, os
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, r"F:\amv-studio-team-repo")
from cutflow.explainer.hack_thriller_reel import build_segments, synth_segments, plan_timeline

VIDEO = Path(r"F:\agentic-videos\exports\vibe_coded_app_hacked_45s_white_v2.mp4")
OUT = Path(r"F:\agentic-videos\exports\vibe_coded_app_hacked_assets\verify_v2")
OUT.mkdir(parents=True, exist_ok=True)
FFMPEG = 'ffmpeg'
WORK = Path(r"F:\agentic-videos\exports\vibe_coded_app_hacked_assets\work_v2")

def run(cmd):
    r=subprocess.run(cmd, capture_output=True, text=True, shell=True)
    return r.stdout + r.stderr

def extract(t,name):
    out=OUT/name
    subprocess.run([FFMPEG,'-nostdin','-v','error','-y','-ss',str(t),'-i',str(VIDEO),'-frames:v','1',str(out)], check=True)
    return out

def frame_at(t):
    p=extract(t, f'_tmp_{int(t*1000)}.png')
    arr=np.array(Image.open(p).convert('RGB')).astype(np.float32)
    try: p.unlink()
    except: pass
    return arr

# timeline
segs=build_segments()
metas=synth_segments(segs, WORK/'voice', rate='+14%')
planned,total=plan_timeline(metas)
total=round(total+0.2,3)

# 1) dir /T:W
print('=== DIR /T:W ===')
print(run(r'cmd /c "dir /T:W F:\agentic-videos\exports\vibe_coded_app_hacked_45s_white_v2.mp4"'))

# QA
print('=== QA STRICT ===')
qa = run(r'cd /d F:\amv-studio-team-repo && set PYTHONPATH=F:\amv-studio-team-repo && python -m cutflow.cli qa F:\agentic-videos\exports\vibe_coded_app_hacked_45s_white_v2.mp4 --strict')
print(qa)

# 2) Bounds & overlap audit
print('=== BOUNDS AUDIT ===')
# sample frames across acts
samples = [planned[i]['start'] + min(planned[i]['dur']*0.6, planned[i]['dur']-0.2) for i in range(7)]
# Act 2 right edge check: x 990..1079 should be pure white
arr2 = frame_at(planned[1]['start']+2.8)
right_edge = arr2[:, 990:1080, :]
right_luma = (0.2126*right_edge[...,0]+0.7152*right_edge[...,1]+0.0722*right_edge[...,2])
non_white_right = int((right_luma < 245).sum())
print(f'Act2 right_edge_nonwhite_pixels(x990-1079)={non_white_right}')

# mascot lane should have no foreign box overlays: sample center of mascot lane outside mascot body
lane_ok = True
for si in [0,2,5]:
    arr = frame_at(samples[si])
    # check area right of mascot but inside lane zone: x 200..230, y 1170..1250 should be mostly white
    patch = arr[1170:1250, 200:230, :]
    lum = (0.2126*patch[...,0]+0.7152*patch[...,1]+0.0722*patch[...,2])
    non_white = int((lum < 245).sum())
    print(f'Act{si+1} mascot_lane_patch_nonwhite(200-230,1170-1250)={non_white}')
    if non_white > 200:
        lane_ok = False

# Act 5 rewind middle frames populated
arr5a = frame_at(planned[4]['start']+1.0)
arr5b = frame_at(planned[4]['start']+2.0)
arr5c = frame_at(planned[4]['start']+3.0)
def non_bg_pct(arr):
    # stage/content area
    region = arr[346:1140, 56:988, :]
    lum = 0.2126*region[...,0]+0.7152*region[...,1]+0.0722*region[...,2]
    return float((lum < 248).mean()*100)
for name,arr in [('t+1.0',arr5a),('t+2.0',arr5b),('t+3.0',arr5c)]:
    pct=non_bg_pct(arr)
    print(f'Act5 rewind {name} stage_non_bg_pct={pct:.2f}%')

# Act 6 rows above y=1140
arr6 = frame_at(planned[5]['start']+3.2)
# check y 1140..1340 in app x range for content that belongs to rows (should be mostly white except mascot lane)
below = arr6[1140:1340, 245:988, :]
lum_below = (0.2126*below[...,0]+0.7152*below[...,1]+0.0722*below[...,2])
non_white_below = int((lum_below < 248).sum())
print(f'Act6 nonwhite_below_y1140_x245-988={non_white_below}')

# terminal area check (no ? glyphs is a text/OCR thing; also check terminal is dark box)
arr_term = frame_at(planned[5]['start']+1.0)
term_region = arr_term[1355:1545,56:988,:]
term_lum = (0.2126*term_region[...,0]+0.7152*term_region[...,1]+0.0722*term_region[...,2]).mean()
print(f'terminal_mean_luma={term_lum:.2f} (dark box expected)')

# 3) Save 8 proof PNGs
print('=== SAVE PROOFS ===')
proofs = [
    (planned[0]['start']+2.5,'act1_launch.png'),
    (planned[1]['start']+2.8,'act2_github_leak.png'),
    (planned[2]['start']+2.8,'act3_bill_chart.png'),
    (planned[3]['start']+1.8,'act4_devtools_inspect.png'),
    (planned[3]['start']+5.8,'act4_devtools_edited.png'),
    (planned[4]['start']+1.8,'act5_rewind_mid.png'),
    (planned[5]['start']+3.2,'act6_shields_all3.png'),
    (planned[6]['start']+2.4,'act7_outro_settled.png'),
]
for t,name in proofs:
    p=extract(t,name)
    print('saved', p)

# OCR on act4_devtools_edited
print('=== OCR act4_devtools_edited ===')
try:
    from rapidocr_onnxruntime import RapidOCR
    ocr = RapidOCR()
    res, _ = ocr(str(OUT/'act4_devtools_edited.png'))
    texts = [r[1] for r in (res or [])]
    print('OCR_TEXTS:')
    for t in texts:
        print('-', t)
    needed = ['Elements','Styles','BUY NOW','PAID','PRO UNLOCKED']
    for n in needed:
        print(f'contains {n}:', any(n.lower() in t.lower() for t in texts))
except Exception as e:
    print('RapidOCR unavailable:', e)

# 4) Motion report
print('=== MOTION REPORT ===')
report={}
for i,s in enumerate(planned):
    start = s['start'] + max(0.0, s['dur']-1.5)
    end = s['start'] + s['dur'] - 0.05
    ts=[]; t=start
    while t <= end+1e-6:
        ts.append(t); t+=0.15
    diffs=[]; prev=None
    for t in ts:
        arr=frame_at(t)
        region = arr[346:1140, 56:988, :]
        if prev is not None:
            diffs.append(float(np.abs(region-prev).mean()))
        prev=region
    report[f'act_{i+1}']={'avg_frame_diff': round(sum(diffs)/len(diffs),3) if diffs else 0.0,
                          'min_frame_diff': round(min(diffs),3) if diffs else 0.0,
                          'max_frame_diff': round(max(diffs),3) if diffs else 0.0}
open(OUT/'motion_report.json','w',encoding='utf-8').write(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))

# 5) Whisper transcript
print('=== WHISPER ===')
try:
    import wave
    asr = OUT/'asr.wav'
    subprocess.run([FFMPEG,'-nostdin','-v','error','-y','-i',str(VIDEO),'-vn','-af','highpass=f=80,lowpass=f=8000','-ar','16000','-ac','1',str(asr)], check=True)
    from faster_whisper import WhisperModel
    with wave.open(str(asr),'rb') as wf:
        sr=wf.getframerate(); n=wf.getnframes(); data=wf.readframes(n)
    audio = np.frombuffer(data, dtype=np.int16).astype(np.float32)/32768.0
    model = WhisperModel('small', device='cpu', compute_type='int8')
    segments, info = model.transcribe(audio, beam_size=5, language='en', vad_filter=True)
    text=' '.join(seg.text.strip() for seg in segments)
    open(OUT/'transcript.txt','w',encoding='utf-8').write(text)
    print(text)
except Exception as e:
    print('Whisper unavailable:', e)

print('=== DONE ===')
