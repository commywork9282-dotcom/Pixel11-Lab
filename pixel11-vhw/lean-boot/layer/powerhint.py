"""powerhint.py IN OUT: the phone's own power hints without the knobs of hardware that is absent here.

Left as shipped, the power service retries every missing knob without end, at the highest priority.
"""
import json, sys
j = json.load(open(sys.argv[1]))
keep = lambda n: n.get("Type", "File") != "File" or n["Path"].startswith(("/proc/vendor_sched/", "/dev/cpuset/"))
j["Nodes"] = [n for n in j["Nodes"] if keep(n)]
names = {n["Name"] for n in j["Nodes"]}
acts = [a for a in j["Actions"] if a.get("Type", "Node") != "Node" or a["Node"] in names]
while True:
    hints = {a["PowerHint"] for a in acts}
    kept = [a for a in acts if a.get("Type", "Node") == "Node" or a["Value"] in hints]
    if len(kept) == len(acts): break
    acts = kept
gone = len(j["Actions"]) - len(acts)
j["Actions"] = acts
json.dump(j, open(sys.argv[2], "w"), indent=1)
print(f"{len(j['Nodes'])} nodes, {len(acts)} actions kept, {gone} actions dropped")
