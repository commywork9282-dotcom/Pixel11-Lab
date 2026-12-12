#!/usr/bin/env python3
"""qmp.py shot FILE | tap X Y | hmp CMD"""
import socket,json,sys,time
s=socket.socket(socket.AF_UNIX); s.connect('/tmp/claude-1000/s/425897342529/scratchpad/work/qmp.sock'); s.settimeout(60); f=s.makefile('rw'); f.readline()
def q(c,**a):
    f.write(json.dumps({"execute":c,"arguments":a})+"\n"); f.flush()
    while True:
        r=json.loads(f.readline())
        if 'event' not in r: return r
q('qmp_capabilities')
a=sys.argv[1:]
if a[0]=='shot':
    r=q('screendump',filename=a[1]); print(r)
elif a[0]=='hmp': print(q('human-monitor-command',**{'command-line':' '.join(a[1:])}).get('return'))
elif a[0]=='quit': print(q('quit'))
