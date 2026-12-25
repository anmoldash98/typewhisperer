"""Calculate case- and punctuation-insensitive scores from the benchmark JSONL files."""
import json,re,statistics,sys
from pathlib import Path

def words(s):
    return re.findall(r"[a-z0-9]+",s.lower().replace("’","").replace("'",""))

def distance(a,b):
    row=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        nxt=[i]
        for j,y in enumerate(b,1):
            nxt.append(min(nxt[-1]+1,row[j]+1,row[j-1]+(x!=y)))
        row=nxt
    return row[-1]

def contrasts(s):
    return [w for w in words(s) if w in {"auth","off"}]

def scores(rows):
    auth=[r for r in rows if r["kind"]=="auth"]
    off=[r for r in rows if r["kind"]=="off"]
    mixed=[r for r in rows if r["kind"]=="mixed"]
    errors=sum(distance(words(r["ref"]),words(r["hyp"])) for r in rows)
    count=sum(len(words(r["ref"])) for r in rows)
    times=sorted(r["elapsed"] for r in rows)
    return dict(n=len(rows),auth=sum(contrasts(r['hyp'])==['auth'] for r in auth),
        off=sum(contrasts(r['hyp'])==['off'] for r in off),
        false_auth=sum("auth" in words(r['hyp']) for r in off),
        mixed=sum(contrasts(r["ref"])==contrasts(r["hyp"]) for r in mixed),
        unrelated=sum("auth" in words(r['hyp']) for r in rows if r['kind']=='other'),
        errors=errors,words=count,wer=round(100*errors/count,2),
        median_ms=round(statistics.median(times)*1000),
        p95_ms=round(times[int(.95*len(times))]*1000),total_s=round(sum(times),2),
        rtf=round(sum(times)/sum(r['seconds'] for r in rows),3),max_C=max(r['temp'] for r in rows))

if __name__=="__main__":
    for name in sys.argv[1:]:
        rows=[json.loads(line) for line in Path(name).read_text().splitlines()]
        if rows: print(name,scores(rows))
