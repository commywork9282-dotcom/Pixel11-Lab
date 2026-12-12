import struct,sys
from PIL import Image
d=open(sys.argv[1],'rb').read()
h=struct.unpack('>25I',d[:100]); hs=h[0]; w,hh=h[4],h[5]; bpl=h[12]; nc=h[19]
off=hs+nc*12
im=Image.frombytes('RGB',(w,hh),d[off:off+bpl*hh],'raw','BGRX',bpl,1); im.save(sys.argv[2]); print(im.size)
