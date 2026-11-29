#!/usr/bin/env python3
"""V4 deterministic coordination. Never creates screening decisions.
Run at repository root on a clean, disposable Git checkout.
Only derived index/queues/master/progress are written. Historical JSON and claims are read-only.
"""
import csv, hashlib, io, json, subprocess, sys
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict, Counter

MASTER=Path("coordination/master_manifest.json")
INDEX=Path("coordination/result_index.json")
PROGRESS=Path("results/progress_711.csv")
BINARY=Path("results/binary_decisions_original_103_20261129.json")
CLAIMS=Path("coordination/claims.json")
OUT=Path("coordination/queues")
PROVENANCE=["reviewer_provider","reviewer_platform","reviewer_model","reviewer_model_version","reviewer_at_utc","reviewer_worker","reviewer_run_token"]
HEAD=["原始序号","数据库","ID","标题","审核状态","决定","主排除代码","待核查代码"]
DEC={"INCLUDE","EXCLUDE","UNCERTAIN"}
PAIRS={"AF":("A","F"),"BG":("B","G"),"CH":("C","H"),"DI":("D","I"),"EJ":("E","J")}
RULES=["screening_rules.txt","review_instructions.txt","results/abstract_fallback_policy.md","coordination/README.md"]

def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()
def sha(p):
    b=Path(p).read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def dump(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    s=json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n"
    if not p.exists() or p.read_text(encoding="utf-8")!=s:
        p.write_text(s,encoding="utf-8")
def table(p):
    with Path(p).open(encoding="utf-8-sig",newline="") as f:
        r=csv.DictReader(f);h=r.fieldnames or [];rows=list(r)
    if not h or any(None in x or any(v is None for v in x.values()) for x in rows):
        raise ValueError("malformed CSV "+str(p))
    return h,rows
def write_table(p,h,rows):
    s=io.StringIO(newline="");w=csv.DictWriter(s,fieldnames=h,lineterminator="\n")
    w.writeheader();w.writerows(rows)
    if Path(p).read_text(encoding="utf-8-sig")!=s.getvalue():
        Path(p).write_text(s.getvalue(),encoding="utf-8")
def utc():
    return datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
def parse_time(s):
    return datetime.fromisoformat(s.replace("Z","+00:00"))
def get_records(obj):
    if isinstance(obj,list): return obj
    if not isinstance(obj,dict): raise ValueError("unknown result shape")
    if isinstance(obj.get("records"),list): return obj["records"]
    a=[v for v in obj.values() if isinstance(v,list) and v and all(isinstance(z,dict) and (z.get("id") or z.get("ID")) for z in v)]
    if len(a)!=1: raise ValueError("ambiguous record array")
    return a[0]
def extract(obj):
    out=[]
    for raw in get_records(obj):
        if not isinstance(raw,dict): raise ValueError("record not object")
        r=raw.get("after",raw)
        if not isinstance(r,dict): raise ValueError("invalid revision")
        id=r.get("id") or r.get("ID") or raw.get("id")
        if not isinstance(id,str) or not id or r.get("decision") not in DEC: raise ValueError("invalid record")
        if raw.get("id") and raw["id"]!=id: raise ValueError("revision ID mismatch")
        out.append((id,r,raw.get("before")))
    if not out: raise ValueError("empty record array")
    return out
def projection(r):
    return {"决定":r["decision"],"主排除代码":r.get("primary_E") or "",
            "待核查代码":",".join(r.get("U_codes") or []) if isinstance(r.get("U_codes"),list) else (r.get("U_codes") or ""),
            **{k:str(r.get(k) or "UNKNOWN") for k in PROVENANCE}}
def apply(row,r):
    row.update(projection(r));row["审核状态"]="已审核"
def matches(row,r):
    p=projection(r)
    return all((row.get(k) or ("UNKNOWN" if k in PROVENANCE else ""))==v for k,v in p.items())
def valid_v4(r):
    if not all(isinstance(r.get(k),str) and r[k] for k in PROVENANCE): return False
    if not r.get("reason") or not r.get("evidence") or not r.get("review_status"): return False
    checks=[r.get(k) for k in ("I1","I2","I3","I4")]
    if any(x not in {"是","否","不明"} for x in checks): return False
    u=r.get("U_codes");d=r.get("D_codes");e=r.get("primary_E");level=r.get("L_level")
    if not isinstance(u,list) or not isinstance(d,list): return False
    if any(x not in {"D%02d"%i for i in range(1,13)} for x in d): return False
    if any(x not in {"U%02d"%i for i in range(1,11)} for x in u): return False
    if r["decision"]=="INCLUDE" and (checks!=["是"]*4 or not d or type(level)!=int or level<3 or level>5 or e or u): return False
    if r["decision"]=="EXCLUDE" and ("否" not in checks or e not in {"E%02d"%i for i in range(1,17)} or u): return False
    if r["decision"]=="UNCERTAIN" and (e or not u): return False
    if r.get("decision_stage") not in {"FULL_TEXT_SCREENING","ABSTRACT_SCREENING"}: return False
    if r["decision_stage"]=="FULL_TEXT_SCREENING" and r.get("evidence_basis") not in {"PDF_TEXT","PDF_VISUAL","PDF_MIXED"}: return False
    if r["decision_stage"]=="ABSTRACT_SCREENING" and (not str(r.get("evidence_basis","")).startswith("ABSTRACT") or r.get("fulltext_decision")!="UNCERTAIN"): return False
    try: parse_time(r["reviewer_at_utc"])
    except Exception: return False
    return True

def binary_records(obj):
    if not isinstance(obj,list) or len(obj)!=103:
        raise ValueError("expected 103 user-confirmed binary decisions")
    decisions={"纳入":"INCLUDE","排除":"EXCLUDE"}
    records=[]
    for row in obj:
        if row.get("decision") not in decisions or not row.get("reason") or not row.get("title"):
            raise ValueError("invalid binary decision")
        records.append({**row,"decision":decisions[row["decision"]]})
    if len({row["id"] for row in records})!=len(records):
        raise ValueError("duplicate binary decision ID")
    return extract(records)

def sync_binary(rowmap, records):
    for id,result,_ in records:
        if id not in rowmap or rowmap[id]["标题"]!=result["title"]:
            raise ValueError("binary decision identity mismatch: "+id)
    changed=[]
    for id,result,_ in records:
        row=rowmap[id]
        if row["决定"]!=result["decision"]:
            apply(row,{**result,"reviewer_worker":"MANUAL","reviewer_run_token":"USER_BINARY_20261129"})
            changed.append(id)
        elif row["审核状态"]!="已审核" or row["待核查代码"]:
            row["审核状态"]="已审核"
            row["待核查代码"]=""
            changed.append(id)
    return changed

def sources(master):
    paths=[Path("manifest.json"),*sorted(Path("supplements").glob("*/manifest.csv"))]
    prior={x["path"]:x["sha"] for x in master.get("source_snapshots",[])}
    records=master["records"]; by={x["id"]:x for x in records}
    if len(by)!=len(records) or len({x["sequence"] for x in records})!=len(records): raise ValueError("duplicate master IDs/sequences")
    snapshots=[]; missing=sorted(set(prior)-{str(p) for p in paths})
    if missing: raise ValueError("missing previously indexed source: "+str(missing))
    for p in paths:
        h=sha(p);snapshots.append({"path":str(p),"sha":h})
        if prior.get(str(p))==h: continue
        if p.suffix==".json": items=load(p)
        else: _,items=table(p)
        seen=set()
        for x in items:
            id=x.get("ID")
            if not id or id in seen: raise ValueError("invalid/duplicate source ID "+str(p))
            seen.add(id)
            fields={"db":x.get("数据库",""),"title":x.get("标题",""),"author":x.get("作者",""),"year":x.get("年份",""),"doi":x.get("DOI",""),"pdf_url":x.get("pdf_url") or ""}
            supp={"metadata_url":x.get("metadata_url",""),"pdf_url":fields["pdf_url"],"prior_status":x.get("当前状态",""),"prior_source":x.get("判定来源",""),"prior_reason":x.get("待核查原因",""),"prior_U":x.get("待核查代码",""),"pdf_sha256":x.get("pdf_sha256","")}
            if id not in by:
                r={"sequence":max((z["sequence"] for z in records),default=0)+1,"id":id,**fields,"source":str(p)}
                records.append(r);by[id]=r
            else:
                r=by[id]
                for k,v in fields.items():
                    if not r.get(k) and v:r[k]=v
            if p.suffix==".csv":
                if not r.get("supplement"):r["supplement"]=supp
                elif r["supplement"]!=supp:
                    alt=r.setdefault("additional_material_sources",[])
                    if supp not in alt:alt.append(supp)
    master["source_snapshots"]=snapshots
    return master

def reconcile():
    now=utc(); master=sources(load(MASTER))
    by={x["id"]:x for x in master["records"]}
    head,rows=table(PROGRESS)
    if head[:8]!=HEAD or len({r["ID"] for r in rows})!=len(rows):raise ValueError("progress header or duplicate ID")
    if any(r["ID"] not in by or int(r["原始序号"])!=by[r["ID"]]["sequence"] for r in rows):raise ValueError("progress/master identity mismatch")
    for k in PROVENANCE:
        if k not in head:
            head.append(k)
            for r in rows:r[k]=""
    rowmap={r["ID"]:r for r in rows}
    for id,r in by.items():
        if id not in rowmap:
            row=dict.fromkeys(head,"");row.update(dict(zip(HEAD,[str(r["sequence"]),r["db"],id,r["title"],"未审核","","",""])))
            rows.append(row);rowmap[id]=row
    old=load(INDEX);entries={}; changed=[]; errors={}; cache={}
    paths=sorted(Path("results").glob("*.json"))
    for p in paths:
        name=str(p);h=sha(p);v=old.get("files",{}).get(name,{})
        if v.get("sha")==h and v.get("coverage_complete") is True and isinstance(v.get("records"),list):
            entries[name]=v;continue
        changed.append(name)
        try:
            rec=(binary_records if p==BINARY else extract)(load(p));cache[name]=rec
            entries[name]={"sha":h,"coverage_complete":True,"unparsed":0,"records":[[id,r["decision"],r.get("fulltext_decision"),r.get("decision_stage")] for id,r,_ in rec]}
        except Exception as e:
            errors[name]=str(e);entries[name]={"sha":h,"coverage_complete":False,"unparsed":1,"records":[]}
    removed=sorted(set(old.get("files",{}))-set(entries))
    # A disappearing result may conceal a previous decision: fail closed until audited.
    if removed:
        errors["removed_result_files"]=removed
        # Retain tombstone SHAs until a human restores or explicitly resolves removed evidence.
        for name in removed:
            entries[name]={**old["files"][name],"coverage_complete":False,"missing":True}
    for name,v in entries.items():
        if not v.get("coverage_complete"):errors.setdefault(name,"incomplete coverage")
    coverage=defaultdict(list)
    for name,v in entries.items():
        for rec in v["records"]:
            if len(rec)!=4 or rec[1] not in DEC:raise ValueError("invalid cached coverage "+name)
            coverage[rec[0]].append((name,*rec[1:]))
    def actual(name):
        if name not in cache:cache[name]=extract(load(name))
        return cache[name]
    sync=[]; conflicts={}; invalid_v4=[]
    # Never overwrite an existing decision based on timestamp or filename.
    # A new first decision requires agreement of all historical records and unique provenance.
    if not errors:
        for id,row in rowmap.items():
            if row["决定"] or not coverage[id]:continue
            found=[(name,r) for name in sorted({x[0] for x in coverage[id]}) for rid,r,_ in actual(name) if rid==id]
            projections={json.dumps(projection(r),ensure_ascii=False,sort_keys=True) for _,r in found}
            if len(projections)!=1:
                conflicts[id]="unsynced historical records disagree";continue
            if any(name.startswith("results/v4_") and not valid_v4(r) for name,r in found):
                conflicts[id]="invalid v4 result";continue
            apply(row,found[0][1]);sync.append(id)
        # V4 revisions must carry before and after, and match exact current CSV decision/codes/source.
        revisions=defaultdict(list)
        for name in entries:
            if not name.startswith("results/v4_"):continue
            for id,r,before in actual(name):
                if id not in rowmap or not valid_v4(r):
                    invalid_v4.append({"path":name,"id":id});conflicts[id]="invalid v4 record";continue
                row=rowmap[id]
                if matches(row,r):continue
                if before is not None and isinstance(before,dict) and before.get("decision") in DEC and matches(row,before):
                    revisions[id].append((name,r))
                elif before is None and row["决定"] and row["决定"]!=r["decision"]:
                    conflicts[id]="first-review result conflicts with existing CSV"
        for id,rs in revisions.items():
            if id in conflicts:continue
            if len({json.dumps(projection(r),ensure_ascii=False,sort_keys=True) for _,r in rs})!=1:
                conflicts[id]="competing explicit revisions";continue
            apply(rowmap[id],rs[0][1]);sync.append(id)
    if BINARY.exists():
        authorized = binary_records(load(BINARY))
        sync.extend(sync_binary(rowmap,authorized))
        for id,_,_ in authorized:
            conflicts.pop(id,None)
    # Preserve legacy current decisions and provenance. Flag unmatched CSV, not all historical variations.
    for id,row in rowmap.items():
        d=row["决定"]
        if d and (d not in DEC or not any(x[1]==d for x in coverage[id])):
            conflicts.setdefault(id,"current CSV decision not matched by indexed evidence")
    dump(MASTER,master)
    write_table(PROGRESS,head,rows)
    dump(INDEX,{"schema_version":1,"purpose":"SHA-keyed derived coverage; not authoritative decisions","files":entries})
    # Compute final results tree from staged progress, then publish snapshot-bound queues.
    git("add",str(MASTER),str(PROGRESS),str(INDEX))
    tree=git("write-tree");results_tree=git("rev-parse",tree+":results")
    leases=load(CLAIMS)["claims"];active={}
    for id,v in leases.items():
        try:
            if parse_time(v["expires_at"])>parse_time(now):active[id]=v
        except Exception:active[id]=v  # unknown lease is not safe to take
    groups=master["groups"]
    def group(r):
        return next((g["worker"] for g in groups if g["start"]<=r["sequence"]<=g["end"]),"NEW")
    counts=Counter(r["决定"] or "UNREVIEWED" for r in rows)
    # Fulltext pending is conservatively reported where current decision has an abstract record
    # and no same-decision fulltext record. Historical variations are not resolved by this heuristic.
    pending={id for id,row in rowmap.items() if row["决定"] in {"INCLUDE","EXCLUDE"} and any(x[1]==row["决定"] and x[2]=="UNCERTAIN" and x[3]=="ABSTRACT_SCREENING" for x in coverage[id]) and not any(x[1]==row["决定"] and x[3]=="FULL_TEXT_SCREENING" for x in coverage[id])}
    basis={"master_sha":sha(MASTER),"progress_sha":sha(PROGRESS),"root_manifest_sha":sha("manifest.json"),"supplements_tree_sha":git("rev-parse","HEAD:supplements"),"results_tree_sha":results_tree,"result_files":{k:v["sha"] for k,v in entries.items()},"rule_shas":{p:sha(p) for p in RULES}}
    def item(r,mode):
        id=r["id"];return {**r,"assignment_group":group(r),"mode":mode,"current_decision":rowmap[id]["决定"] or None,"history_paths":sorted({x[0] for x in coverage[id]})}
    eligible=[];recheck=[]
    if not errors:
        for r in master["records"]:
            id=r["id"];row=rowmap[id]
            if id in active or id in conflicts:continue
            if not row["决定"] and not coverage[id]:eligible.append(item(r,"FIRST_REVIEW"))
            elif row["决定"]=="UNCERTAIN" or id in pending:
                if r.get("pdf_url") or r.get("supplement") or r.get("additional_material_sources"):
                    recheck.append(item(r,"RECHECK_REQUIRES_NEW_EVIDENCE"))
    def select(arr,g):
        return sorted((r for r in arr if r["assignment_group"]==g),key=lambda r:r["sequence"],reverse=g in {"D","E"})
    for pair,(a,b) in PAIRS.items():
        x,y=select(eligible,b),select(eligible,a)
        own=[]
        for n in range(0,max(len(x),len(y)),5):
            own.extend(x[n:n+5]);own.extend(y[n:n+5])
        other=[r for r in eligible if r["assignment_group"] not in (a,b)]
        # Keep the dispatch payload compact; fallback and recheck only when needed.
        dump(OUT/(pair+".json"),{"schema_version":4,"generated_at_utc":now,"worker":a,"groups":[a,b],"basis":basis,"coverage_complete":not errors,"blockers":errors,"candidates":own[:20],"fallback_candidates":other[:5] if not own else [],"recheck_candidates":(select(recheck,b)+select(recheck,a))[:5] if not own else [],"note":"Queue is not a claim. Verify basis against current main; CAS claim and recheck before writing. Rechecks require actual new evidence."})
    summary={"schema_version":4,"generated_at_utc":now,"source_commit":git("rev-parse","HEAD"),"total":len(by),"csv_counts":dict(counts),"active_claims":len(active),"abstract_fulltext_pending_lower_bound":len(pending),"unsynced_or_conflicting":conflicts,"coverage_errors":errors,"changed_result_files":changed,"synced_ids":sorted(set(sync)),"invalid_v4_records":invalid_v4,"queues":{pair:sum(r["assignment_group"] in pair for r in eligible) for pair in PAIRS},"scope":"CSV plus verified index; historical variation not automatically adjudicated. Pending abstract count is conservative, not exact."}
    dump("coordination/v4_status.json",summary);print(json.dumps(summary,ensure_ascii=False))
    return summary

def self_test():
    p={k:"UNKNOWN" for k in PROVENANCE};r={"id":"X","decision":"INCLUDE","I1":"是","I2":"是","I3":"是","I4":"是","D_codes":["D01"],"L_level":3,"primary_E":None,"U_codes":[],"reason":"evidence","evidence":[{"source_id":"P1"}],"review_status":"independent review pending","decision_stage":"FULL_TEXT_SCREENING","evidence_basis":"PDF_VISUAL",**p,"reviewer_at_utc":"2026-11-29T00:00:00Z"}
    assert extract({"records":[r]})[0][0]=="X"
    assert extract({"records":[{"id":"X","before":dict(r,decision="UNCERTAIN"),"after":r}]})[0][1]==r
    assert valid_v4(r) and not valid_v4(dict(r,evidence=[]))
    row=dict.fromkeys(HEAD+PROVENANCE,"");apply(row,r);assert matches(row,r)
    assert not matches(row,dict(r,decision="EXCLUDE"))
    for bad in ({}, {"records":[{"id":"X","decision":"FAKE"}]}, {"records":[{"id":"Y","after":r}]}):
        try:extract(bad)
        except ValueError:pass
        else:raise AssertionError("unsafe result accepted")
    print("V4 unit self-test passed")
if __name__=="__main__":
    if "--self-test" in sys.argv:self_test()
    else:reconcile()
