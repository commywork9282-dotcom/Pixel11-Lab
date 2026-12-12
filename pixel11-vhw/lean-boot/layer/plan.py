import json,sys,os,re,glob,subprocess
S=os.environ['S']; out=[]
GPU={"gpu":True,"cpu":False}[os.environ.get("GRAPHICS","gpu")]
def f(path,src,mode="0644",label=None): out.append({"path":path,"from":src,"mode":mode,**({"label":label} if label else {})})
def t(path,text,mode="0644"): out.append({"path":path,"text":text,"mode":mode})
props=open(S+"/odm/lab.prop").read()+open(S+f"/odm/graphics-{'gpu' if GPU else 'cpu'}.prop").read()
LABELS="mapper/minigbm u:object_r:hal_graphics_mapper_service:s0\n"
t("etc/build.prop",open(S+"/odm/factory/build.prop").read()+props,"0600")
for n in ("group","passwd"): f("etc/"+n,"odm/factory/"+n)
for n in sorted(os.listdir(S+"/odm/factory/selinux")):
    if n=="odm_service_contexts": t("etc/selinux/"+n,open(S+"/odm/factory/selinux/"+n).read()+LABELS)
    elif n=="odm_sepolicy.cil" and not GPU: t("etc/selinux/"+n,open(S+"/odm/lab.cil").read())
    else: f("etc/selinux/"+n,"odm/factory/selinux/"+n)
if not GPU: t("etc/selinux/precompiled_sepolicy","")
A="cf/apx/"; SP="same_process_hal_file"
f("bin/hw/android.hardware.security.keymint-service.nonsecure",A+"com.android.hardware.keymint.rust_nonsecure/fs/bin/hw/android.hardware.security.keymint-service.nonsecure","0755","hal_keymint_default_exec")
f("bin/hw/android.hardware.graphics.allocator-service.minigbm",A+"com.google.cf.gralloc/fs/bin/hw/android.hardware.graphics.allocator-service.minigbm","0755","hal_graphics_allocator_default_exec")
f("bin/hw/android.hardware.composer.hwc3-service.drm",A+"com.android.hardware.graphics.composer.drm_hwcomposer/fs/bin/hw/android.hardware.composer.hwc3-service.drm","0755","hal_graphics_composer_default_exec")
G=A+"com.google.cf.gralloc/fs/lib64/"; H=A+"com.android.hardware.graphics.composer.drm_hwcomposer/fs/lib64/"
for n in ("libminigbm_gralloc.so","libminigbm_gralloc4_utils.so","android.hardware.graphics.allocator-V3-ndk.so"): f("lib64/"+n,G+n,label=SP)
f("lib64/mapper.minigbm.so","cf/v/lib64/hw/mapper.minigbm.so",label=SP)
V=A+"com.google.cf.vulkan.pastel/fs/lib64/"
if GPU:
    f("lib64/vulkan.ranchu.so",V+"hw/vulkan.ranchu.so",label=SP)
    for n in ("libOpenglCodecCommon.so","libzstd.so"): f("lib64/"+n,V+n,label=SP)
else: f("lib64/vulkan.pastel.so",V+"hw/vulkan.pastel.so",label=SP)
for n in ("drm_hwcomposer_atom_reporter.so","liblz4.so"): f("lib64/"+n,H+n)
MODS=("virtio_dma_buf","virtio-gpu","virtio_input","failover","net_failover","virtio_net")
for m in MODS: f(f"lib/modules/{m}.ko",f"ko/17188881/{m}.ko")
t("lib/modules/modules.dep","virtio_dma_buf.ko:\nvirtio-gpu.ko: virtio_dma_buf.ko\nvirtio_input.ko:\nfailover.ko:\nnet_failover.ko: failover.ko\nvirtio_net.ko: net_failover.ko failover.ko\n")
for n in ("modules.alias","modules.softdep"): t("lib/modules/"+n,"")
f("etc/lab-boot.sh","odm/lab-boot.sh")
f("etc/lab-awake.dex","odm/awake/lab-awake.dex")
f("etc/powerhint.json","odm/powerhint.json")
t("etc/fstab.cubslab",open(S+"/odm/fstab.cubslab").read())
t("etc/ueventd.rc","/dev/dri/*    0666   system   graphics\n")
t("etc/vintf/manifest.xml",open(S+"/odm/manifest.xml").read())
t("etc/permissions/cubs-lab.xml",open(S+"/odm/features.xml").read())

off=[l.split('#')[0].strip() for l in open(S+"/odm/services-off.txt")]; off=[l for l in off if l]
absent={l[1:] for l in off if l[0]=='!'}; off=[l.lstrip('!') for l in off]
blocks={}
for p in sorted(glob.glob(S+"/vrc/*.rc")):
    cur=None
    text=open(p).read().replace("\\\n"," ")
    for line in text.split("\n"):
        w=line.split()
        if not w or w[0].startswith('#'): continue
        if w[0]=='service': cur=blocks.setdefault(w[1],[" ".join(w)]); cur[:]=[" ".join(w)]
        elif w[0] in('on','import'): cur=None
        elif cur is not None: cur.append(line.strip())
rc=open(S+"/odm/lab.rc").read()+"\n# Vendor services without their hardware.\n"
for n in off:
    if n not in blocks: sys.exit("no such service "+n)
    keep=[l for l in blocks[n][1:] if l.split()[0] in("class","user","group","seclabel","capabilities","interface","task_profiles")]
    head=blocks[n][0].split()
    if n in absent: head=head[:2]+["/odm/bin/absent"]
    rc+=" ".join(head)+"\n    override\n    disabled\n    oneshot\n"+"".join("    "+l+"\n" for l in keep)+"\n"
t("etc/init/lab.rc",rc)
have=set(l.strip() for l in open(S+"/work/vlib64.txt"))|{i["path"].rsplit("/",1)[1] for i in out}
LL=set("libc.so libm.so libdl.so liblog.so libbinder_ndk.so libvndksupport.so libselinux.so libnativewindow.so libsync.so libcgrouprc.so libEGL.so libvulkan.so".split())
for i in out:
    p=i.get("from","")
    if p.endswith(".so") or "/bin/" in p:
        o=subprocess.run(["aarch64-linux-gnu-readelf","-d",S+"/"+p],capture_output=True,text=True).stdout
        for n in re.findall(r"NEEDED.*\[(.*)\]",o):
            if n not in have|LL: sys.exit(f"{p} needs {n}")
json.dump(out,open(S+"/odm/plan.json","w"),indent=1)
