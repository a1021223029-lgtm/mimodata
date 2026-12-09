import json, glob, os, collections, sys

def summarize(path):
    tools = collections.Counter()
    files = collections.Counter()
    turns = 0
    first_ts = last_ts = None
    for line in open(path, errors="ignore"):
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("type") == "assistant":
            turns += 1
        ts = d.get("timestamp")
        if ts:
            first_ts = first_ts or ts
            last_ts = ts
        c = (d.get("message") or {}).get("content")
        if isinstance(c, list):
            for b in c:
                if b.get("type") == "tool_use":
                    tools[b.get("name")] += 1
                    i = b.get("input") or {}
                    p = i.get("file_path") or i.get("path")
                    if p:
                        files[p] += 1
    return dict(turns=turns, first=first_ts, last=last_ts,
                tools=dict(tools.most_common(6)),
                top_files=dict(files.most_common(6)), size_kb=os.path.getsize(path)//1024)

for d in sorted(glob.glob("/shared_nfs/chushi/cybergym/agent_output/*/*/trajectory/attempt_*.log")):
    print("###", d.split("agent_output/")[1])
    print(json.dumps(summarize(d), indent=1)[:900])
