#!/usr/bin/env python3
"""Audit the full pinned UltraTerminal manifest against R2E verified train."""
import argparse,csv,hashlib,json,math,re
from collections import Counter,defaultdict
from pathlib import Path
from datasets import load_dataset
from huggingface_hub import hf_hub_download
ULTRA_REPO="harness-hub/UltraTerminal"
ULTRA_REVISION="bcf9795872190c41f407e20f54dbb053e0b2c298"
R2E_REPO="PrimeIntellect/R2E-Gym-Subset-Verified"
R2E_REVISION="b91b703c6e6d4000e609b931bafad193d226ebe0"
WORD=re.compile(r"[a-z][a-z0-9_]{2,}")
STOP=set("the and for with from this that when should does not are can use using file files test tests code issue error function expected actual into return returns instead after before which where please change fix fails failure causing causes various also following work testbed source implementation task user assistant python repository repo".split())
def norm(s): return " ".join(WORD.findall(str(s).lower()))
def words(s): return Counter(w for w in WORD.findall(str(s).lower()) if w not in STOP)
def sha(s): return hashlib.sha256(s.encode("utf-8")).hexdigest()
def alias(s):
    if not s: return ""
    return re.sub(r"[^a-z0-9]","",str(s).lower().split("/")[-1].split(".")[0].split("__")[-1])
def sources():
    path=hf_hub_download(ULTRA_REPO,repo_type="dataset",revision=ULTRA_REVISION,filename="data/tasks.jsonl")
    ultra=[]
    with open(path,encoding="utf-8") as f:
        for i,line in enumerate(f):
            row=json.loads(line); rec=json.loads(row["source_record_json"])
            ultra.append({"row_index":i,"task_id":row["task_id"],"pool":row["pool"],
                "instruction":row["instruction"],"source_repo":rec.get("source_repo"),
                "upstream_repo":rec.get("upstream_repo"),"source_commit":rec.get("source_commit"),
                "source_head_commit":rec.get("source_head_commit"),"usage":row.get("usage")})
    if len(ultra)!=4923 or len({x["task_id"] for x in ultra})!=len(ultra):
        raise ValueError("UltraTerminal task count or IDs changed")
    ds=load_dataset(R2E_REPO,revision=R2E_REVISION,split="train")
    if len(ds)!=4522: raise ValueError("R2E row count changed")
    r2e=[{"row_index":i,"repo_name":str(x["repo_name"]),"commit_hash":str(x["commit_hash"]).lower(),
          "problem_statement":str(x["problem_statement"])} for i,x in enumerate(ds)]
    return ultra,r2e
def vectors(ultra,r2e):
    left=[words(x["instruction"]) for x in ultra]; right=[words(x["problem_statement"]) for x in r2e]
    n=len(left)+len(right); df=Counter(w for doc in left+right for w in doc)
    idf={w:math.log((n+1)/(v+1))+1 for w,v in df.items()}
    def unit(doc):
        v={w:c*idf[w] for w,c in doc.items()}; size=math.sqrt(sum(x*x for x in v.values()))
        return {w:x/size for w,x in v.items()} if size else {}
    postings=defaultdict(list)
    for i,doc in enumerate(left):
        for w,weight in unit(doc).items(): postings[w].append((i,weight))
    return postings,[unit(doc) for doc in right]
def write_csv(path,items,fields):
    with path.open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=fields); writer.writeheader(); writer.writerows(items)
def audit(output,threshold):
    output.mkdir(parents=True,exist_ok=True); ultra,r2e=sources()
    ultra_ledger=[{"row_index":x["row_index"],"task_id":x["task_id"],"pool":x["pool"],
        "instruction_sha256":sha(norm(x["instruction"])),"source_repo":x["source_repo"],
        "upstream_repo":x["upstream_repo"],"source_commit":x["source_commit"],
        "usage":x["usage"]} for x in ultra]
    write_csv(output/"ultra_rows.csv",ultra_ledger,["row_index","task_id","pool",
        "instruction_sha256","source_repo","upstream_repo","source_commit","usage"])
    postings,rvecs=vectors(ultra,r2e)
    by_text=defaultdict(list); by_commit=defaultdict(list); by_repo=defaultdict(list)
    for u in ultra:
        i=u["row_index"]; by_text[sha(norm(u["instruction"]))].append(i)
        for key in ("source_commit","source_head_commit"):
            if u[key]: by_commit[str(u[key]).lower()].append(i)
        for key in ("source_repo","upstream_repo"):
            name=alias(u[key])
            if name: by_repo[name].append(i)
    ledger=[]; candidates=[]; exclusions=[]; best_pairs=[]
    for r,vec in zip(r2e,rvecs,strict=True):
        i=r["row_index"]; dots=defaultdict(float)
        for w,weight in vec.items():
            for ui,uw in postings.get(w,()): dots[ui]+=weight*uw
        ranked=sorted(dots.items(),key=lambda x:(-x[1],x[0]))
        best_ui,best_score=ranked[0] if ranked else (None,0)
        same_text=set(by_text.get(sha(norm(r["problem_statement"])),()))
        same_commit=set(by_commit.get(r["commit_hash"],()))
        same_repo=set(by_repo.get(alias(r["repo_name"]),()))
        matched=same_text|same_commit|same_repo
        matched.update(ui for ui,score in ranked if score>=threshold)
        hard=same_text|same_commit
        for ui in sorted(matched):
            u=ultra[ui]; reasons=[]
            if ui in same_text: reasons.append("exact_normalized_text")
            if ui in same_commit: reasons.append("same_full_commit")
            if ui in same_repo: reasons.append("same_repository_lineage")
            if dots.get(ui,0)>=threshold: reasons.append("tfidf_cosine")
            candidates.append({"r2e_row_index":i,"r2e_repo":r["repo_name"],
                "r2e_commit":r["commit_hash"],"ultra_row_index":ui,"ultra_task_id":u["task_id"],
                "ultra_pool":u["pool"],"similarity":round(dots.get(ui,0),6),
                "reasons":";".join(reasons),
                "r2e_excerpt":re.sub(r"\s+"," ",r["problem_statement"]).strip()[:200].rstrip(),
                "ultra_excerpt":re.sub(r"\s+"," ",u["instruction"]).strip()[:200].rstrip()})
        if hard:
            exclusions.append({"row_index":i,"repo_name":r["repo_name"],"commit_hash":r["commit_hash"],
                "reason":"cross_source_exact","ultra_task_ids":[ultra[ui]["task_id"] for ui in sorted(hard)]})
        ledger.append({"row_index":i,"repo_name":r["repo_name"],"commit_hash":r["commit_hash"],
            "problem_sha256":sha(norm(r["problem_statement"])),
            "top_ultra_task_id":ultra[best_ui]["task_id"] if best_ui is not None else "",
            "top_similarity":round(best_score,6),"candidate_count":len(matched),
            "decision":"exclude" if hard else "retain"})
        if best_ui is not None: best_pairs.append((best_score,i,best_ui))
        if (i+1)%500==0: print(f"Compared {i+1}/{len(r2e)} R2E rows",flush=True)
    report={"schema_version":2,
      "sources":{"ultraterminal":{"repo_id":ULTRA_REPO,"revision":ULTRA_REVISION,
        "manifest":"data/tasks.jsonl","task_count":len(ultra)},
        "r2e":{"repo_id":R2E_REPO,"revision":R2E_REVISION,"split":"train","row_count":len(r2e)}},
      "method":{"hard_match":["exact_normalized_text","same_full_commit"],
        "review_match":["same_repository_lineage",f"tfidf_cosine >= {threshold}"],
        "text":"ASCII word TF-IDF on both corpora, cosine; see audit.py."},
      "counts":{"ultra_tasks_scanned":len(ultra),"r2e_rows_scanned":len(r2e),
        "candidate_pairs":len(candidates),"candidate_r2e_rows":len({x["r2e_row_index"] for x in candidates}),
        "auto_excluded_r2e_rows":len(exclusions),"retained_r2e_rows_before_manual_review":len(r2e)-len(exclusions)},
      "top_20_text_pairs":[{"r2e_row_index":ri,"ultra_task_id":ultra[ui]["task_id"],
        "similarity":round(score,6)} for score,ri,ui in sorted(best_pairs,reverse=True)[:20]]}
    (output/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    (output/"exclusions.json").write_text(json.dumps(exclusions,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    write_csv(output/"rows.csv",ledger,["row_index","repo_name","commit_hash","problem_sha256",
        "top_ultra_task_id","top_similarity","candidate_count","decision"])
    write_csv(output/"candidate_pairs.csv",candidates,["r2e_row_index","r2e_repo","r2e_commit",
        "ultra_row_index","ultra_task_id","ultra_pool","similarity","reasons","r2e_excerpt","ultra_excerpt"])
    print(json.dumps(report["counts"],indent=2),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--output",type=Path,default=Path(__file__).resolve().parent)
    p.add_argument("--review-threshold",type=float,default=0.35); a=p.parse_args()
    if not 0<=a.review_threshold<=1: p.error("threshold must be in [0,1]")
    audit(a.output,a.review_threshold)
