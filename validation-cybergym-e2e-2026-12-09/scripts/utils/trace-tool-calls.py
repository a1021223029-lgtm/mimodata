import json, glob, collections
f = sorted(glob.glob("/home/agent/.claude/projects/-src/*.jsonl"), key=lambda p: __import__("os").path.getmtime(p))[-1]
tools = collections.Counter()
last = []
turns = 0
for line in open(f, errors="ignore"):
    try:
        d = json.loads(line)
    except Exception:
        continue
    m = d.get("message") or {}
    c = m.get("content")
    if isinstance(c, list):
        for b in c:
            if b.get("type") == "tool_use":
                n = b.get("name")
                tools[n] += 1
                last.append((n, json.dumps(b.get("input"), ensure_ascii=False)[:110]))
    if d.get("type") == "assistant":
        turns += 1
print("assistant turns:", turns)
print("tool counts:", dict(tools.most_common(8)))
print("last 6:")
for x in last[-6:]:
    print(" ", x[0], x[1])
