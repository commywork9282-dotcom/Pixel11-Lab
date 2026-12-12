#!/usr/bin/env python3
"""tap.py X Y | tap.py X1 Y1 X2 Y2 [MS]: touch the guest screen (pixels of 1080x2424)"""
import socket,json,sys,time
s=socket.socket(socket.AF_UNIX); s.connect('/tmp/claude-1000/s/425897342529/scratchpad/work/qmp.sock'); s.settimeout(30); f=s.makefile('rw'); f.readline()
def q(c,**a):
    f.write(json.dumps({"execute":c,"arguments":a})+"\n"); f.flush()
    while True:
        r=json.loads(f.readline())
        if 'event' not in r:
            if 'error' in r: print(r)
            return r
q('qmp_capabilities')
W,H=1080,2424
def ax(x,y): return [{"type":"mtt","data":{"type":"data","slot":0,"tracking-id":1,"axis":a,"value":int(v*32767/m)}} for a,v,m in (("x",x,W-1),("y",y,H-1))]
def ev(*e): q('input-send-event',events=list(e))
a=[float(v) for v in sys.argv[1:]]
x,y=a[:2]
def mt(k): return {"type":"mtt","data":{"type":k,"slot":0,"tracking-id":-1 if k=="end" else 1,"axis":"x","value":0}}
def btn(d): return {"type":"btn","data":{"button":"touch","down":d}}
ev(btn(True),mt("begin"),*ax(x,y))
if len(a)>=4:
    ms=a[4] if len(a)>4 else 400; n=max(4,int(ms/25))
    for i in range(1,n+1):
        ev(mt("update"),*ax(x+(a[2]-x)*i/n,y+(a[3]-y)*i/n)); time.sleep(ms/1000/n)
else: time.sleep(0.15)
ev(btn(False),mt("end"))
