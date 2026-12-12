"""Start every launcher app, time it, keep a picture of the screen, note crashes and ANRs."""
import subprocess,sys,time,re,json
from PIL import Image
S='/tmp/claude-1000/s/425897342529/scratchpad'
def sh(c,t=60):
    try: return subprocess.run(['adb','-s','127.0.0.1:5555','shell',c],capture_output=True,text=True,timeout=t).stdout.replace('\r','')
    except subprocess.TimeoutExpired: return 'TIMEOUT'
def shot(p):
    f=open('/dev/shm/cubs/screen','rb'); f.seek(4096)
    Image.frombytes('RGB',(1080,2424),f.read(1080*2424*4),'raw','RGBX',4320,1).resize((270,606)).save(p)
out=[]
apps=[l.strip() for l in open(sys.argv[1]) if '/' in l]
for a in apps:
    p=a.split('/')[0]
    sh('am force-stop '+p); sh('logcat -b events -c; logcat -b crash -c')
    r=sh('am start -W -n '+a,60); m=re.search(r'TotalTime: (\d+)',r)
    time.sleep(6)
    f=sh("dumpsys window | grep -E 'mCurrentFocus'",30); f=re.search(r'u0 (.+?)\}',f)
    ev=sh("logcat -d -b events | grep -E 'am_crash|am_anr|am_native_crash'",30).strip()
    try: shot(f'{S}/ph/app-{p}.png')
    except Exception as e: print(e)
    row=dict(app=p,ms=int(m.group(1)) if m else None,focus=f.group(1) if f else None,events=[x[:230] for x in ev.splitlines() if 'am_' in x][:4])
    out.append(row); print(json.dumps(row),flush=True)
    sh('input keyevent 3'); time.sleep(2)
json.dump(out,open(sys.argv[2],'w'),indent=1)
