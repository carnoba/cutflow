import subprocess, json, sys
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, r"F:\amv-studio-team-repo")
import cutflow.explainer.hack_thriller_reel as m

VIDEO = Path(r"F:\agentic-videos\exports\vibe_coded_app_hacked_45s_white_v3.mp4")
OUT = Path(r"F:\agentic-videos\exports\vibe_coded_app_hacked_assets\verify_v3")
OUT.mkdir(parents=True, exist_ok=True)
FFMPEG='ffmpeg'
WORK = Path(r"F:\agentic-videos\exports\vibe_coded_app_hacked_assets\work_v3")

def run(cmd):
    r=subprocess.run(cmd, capture_output=True, text=True, shell=True)
    return (r.stdout + r.stderr).strip()

def extract(t,name):
    out=OUT/name
    subprocess.run([FFMPEG,'-nostdin','-v','error','-y','-ss',str(t),'-i',str(VIDEO),'-frames:v','1',str(out)], check=True)
    return out

segs=m.build_segments()
metas=m.synth_segments(segs, WORK/'voice', rate='+14%')
planned,total=m.plan_timeline(metas)

# 1) dir / QA
print('=== DIR /T:W ===')
print(run(r'cmd /c "dir /T:W F:\agentic-videos\exports\vibe_coded_app_hacked_45s_white_v3.mp4"'))
print('=== QA STRICT ===')
print(run(r'cd /d F:\amv-studio-team-repo && set PYTHONPATH=F:\amv-studio-team-repo && python -m cutflow.cli qa F:\agentic-videos\exports\vibe_coded_app_hacked_45s_white_v3.mp4 --strict'))

# 2) pill bounds audit by re-rendering one frame per act
m.PILL_AUDIT.clear()
fnt=m.F()
for i,s in enumerate(planned):
    act=dict(m.ACTS[i]); act['dur']=s['dur']
    local=min(s['dur']-0.2, s['dur']*0.7)
    m.assemble_frame(i, act, local, s['start']+local, fnt, 0.2)
print('=== PILL BOUNDS AUDIT ===')
# show key pills
want = ['LOCKED','VAULTED','BLOCKED','$49 VERIFIED','APP SECURED','BOT SCANNER MATCH: 1.8s','PAID: $0.00','PRO UNLOCKED','60/min','SAVE','SHARE','FOLLOWING']
rows=[]
for name in want:
    matches=[p for p in m.PILL_AUDIT if p['text']==name]
    if not matches:
        rows.append({'text':name,'found':False})
        continue
    # take min padding across instances
    mh=min(p['min_h_padding_px'] for p in matches)
    mv=min(p['min_v_padding_px'] for p in matches)
    rows.append({'text':name,'found':True,'min_h_padding_px':round(mh,2),'min_v_padding_px':round(mv,2)})
print(json.dumps(rows, indent=2))
all_ok = all((not r.get('found')) or (r['min_h_padding_px']>=14 and r['min_v_padding_px']>=6) for r in rows if r.get('found'))
print('ALL_PILLS_PAD_OK=', all_ok)

# 3) save PNGs
print('=== SAVE PNGS ===')
shots=[
    (planned[1]['start']+2.8,'act2_leak.png'),
    (planned[3]['start']+2.0,'act4_inspect.png'),
    (planned[3]['start']+5.8,'act4_paid.png'),
    (planned[4]['start']+2.5,'act5_rewind.png'),
    (planned[5]['start']+3.2,'act6_shields.png'),
    (planned[6]['start']+2.4,'act7_outro.png'),
]
for t,name in shots:
    p=extract(t,name)
    print('saved', p)

# 4) OCR
print('=== OCR ===')
try:
    from rapidocr_onnxruntime import RapidOCR
    ocr=RapidOCR()
    def ocr_text(name):
        res,_=ocr(str(OUT/name))
        return [r[1] for r in (res or [])]
    t2=ocr_text('act2_leak.png')
    t5=ocr_text('act5_rewind.png')
    t6=ocr_text('act6_shields.png')
    t4=ocr_text('act4_paid.png')
    print('ACT2 has BOT SCANNER MATCH: 1.8s:', any('BOT SCANNER MATCH' in x and '1.8' in x for x in t2))
    print('ACT2 texts sample:', [x for x in t2 if 'MATCH' in x.upper() or 'EXPOSED' in x.upper()])
    print('ACT5 has REWIND:', any('REWIND' in x.upper() for x in t5))
    print('ACT5 has REWND:', any('REWND' in x.upper() for x in t5))
    print('ACT5 has REWINDING:', any('REWINDING' in x.upper() for x in t5))
    print('ACT6 has 1. SECRETS ON SERVER:', any('SECRETS ON SERVER' in x.upper() for x in t6))
    print('ACT6 has vault:', any('vault' in x.lower() for x in t6))
    print('ACT6 has automatically:', any('automatically' in x.lower() for x in t6))
    print('ACT6 has 3. VERIFY PRICE:', any('VERIFY PRICE' in x.upper() for x in t6))
    print('ACT6 has LOCKED:', any('LOCKED' in x.upper() for x in t6))
    print('ACT6 has VAULTED:', any('VAULTED' in x.upper() for x in t6))
    print('ACT6 has BLOCKED:', any('BLOCKED' in x.upper() for x in t6))
    print('ACT6 has $49 VERIFIED:', any('49' in x and 'VERIFIED' in x.upper() for x in t6))
    print('ACT4 has PAID: $0.00:', any('PAID' in x.upper() for x in t4))
    print('ACT4 has PRO UNLOCKED:', any('UNLOCKED' in x.upper() for x in t4))
    print('ACT4 texts:', t4[-10:])
except Exception as e:
    print('OCR unavailable:', e)

print('=== DONE ===')
