#!/usr/bin/env python3
"""Type commands on the guest serial console; print what came back. con.py SECONDS CMD..."""
import socket,sys,time,threading,re
s=socket.socket(socket.AF_UNIX); s.connect('/tmp/claude-1000/s/425897342529/scratchpad/work/con.sock'); s.settimeout(30)
out=bytearray()
def rd():
    while True:
        try: d=s.recv(65536)
        except OSError: return
        if not d: return
        out.extend(d)
threading.Thread(target=rd,daemon=True).start()
for c in sys.argv[2:]:
    for i in range(0,len(c)+1,8): s.sendall((c+'\n')[i:i+8].encode()); time.sleep(0.02)
    time.sleep(0.5)
time.sleep(float(sys.argv[1]))
t=out.decode(errors='replace').replace('\r','')
print('\n'.join(l for l in t.split('\n') if not re.match(r'^\[ *\d+\.\d+\]\[',l)))
