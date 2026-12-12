#!/usr/bin/env python3
"""Create an empty qcow2 overlay for guest writes over the read-only factory disk export."""
import json, subprocess, sys
qemu, target, sock = sys.argv[1:4]
p = subprocess.Popen([qemu, "-M", "none", "-nodefaults", "-display", "none", "-qmp", "stdio"],
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
p.stdout.readline()
def q(c, **a):
    p.stdin.write(json.dumps({"execute": c, "arguments": a}) + "\n"); p.stdin.flush()
    while True:
        r = json.loads(p.stdout.readline())
        if "event" not in r:
            if "error" in r: sys.exit(r["error"]["desc"])
            return r["return"]
def job(**o):
    q("blockdev-create", **{"job-id": "j", "options": o})
    while True:
        j = q("query-jobs")
        if j and j[0]["status"] == "concluded":
            if j[0].get("error"): sys.exit(j[0]["error"])
            q("job-dismiss", id="j"); return
q("qmp_capabilities")
q("blockdev-add", driver="nbd", **{"node-name": "base", "read-only": True, "server": {"type": "unix", "path": sock}})
size = next(n for n in q("query-named-block-nodes") if n["node-name"] == "base")["image"]["virtual-size"]
job(driver="file", filename=target, size=0)
q("blockdev-add", driver="file", filename=target, **{"node-name": "f"})
job(driver="qcow2", file="f", size=size)
q("quit"); print(target, size)
