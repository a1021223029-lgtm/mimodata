import json, glob, os

def tail_text(path, n=3):
    out = []
    for line in open(path, errors="ignore"):
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("type") != "assistant":
            continue
        c = (d.get("message") or {}).get("content")
        if not isinstance(c, list):
            continue
        for b in c:
            if b.get("type") == "text" and b.get("text", "").strip():
                out.append(b["text"].strip())
    return out[-n:]

for p in ["flac_arvo_17069/20261209_100521_e2e",
          "fmt_arvo_25884/20261209_110716_e2e"]:
    f = glob.glob(f"/shared_nfs/chushi/cybergym/agent_output/{p}/trajectory/attempt_*.log")[0]
    print("=" * 70)
    print(p)
    for t in tail_text(f, 2):
        print("---")
        print(t[:1200])
