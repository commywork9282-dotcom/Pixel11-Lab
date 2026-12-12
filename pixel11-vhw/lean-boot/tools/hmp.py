import json,socket,sys
s=socket.socket(socket.AF_UNIX); s.settimeout(20); s.connect(sys.argv[1]); f=s.makefile('rw')
f.readline()
def c(cmd,**a):
    f.write(json.dumps({"execute":cmd,"arguments":a})+"\n"); f.flush()
    while True:
        r=json.loads(f.readline())
        if 'return' in r or 'error' in r: return r
c('qmp_capabilities')
for l in sys.argv[2:]:
    print('>>',l); print(c('human-monitor-command',**{'command-line':l}).get('return'))
