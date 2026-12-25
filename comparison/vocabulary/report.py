"""Build matched clip results for manual review. Run in the output directory."""
import csv,json,sys
from pathlib import Path
from score import scores,contrasts,words

modes=sys.argv[1:]
results={}
for mode in modes:
    rows=[json.loads(line) for line in Path(mode+".jsonl").read_text().splitlines()]
    assert len(rows)==64 and len({r["id"] for r in rows})==64
    results[mode]={r["id"]:r for r in rows}
baseline=results["greedy"]
def score(row):
    return contrasts(row['ref'])==contrasts(row['hyp'])
with open("clips.csv","w",newline="") as f:
    writer=csv.writer(f)
    writer.writerow(["clip","voice","category","reference","audio seconds"]+[col for mode in modes for col in (mode+" output",mode+" ms")])
    for key in sorted(baseline):
        b=baseline[key]
        row=[key,b['voice'],b['kind'],b['ref'],round(b['seconds'],3)]
        for mode in modes:
            r=results[mode][key]
            assert (r['ref'],r['seconds'])==(b['ref'],b['seconds'])
            row.extend([r['hyp'],round(1000*r['elapsed'],1)])
        writer.writerow(row)
summaries=[]
for mode in modes:
    table=results[mode]
    rows=list(table.values())
    s=scores(rows)
    s['fixed']=sum(not score(baseline[k]) and score(table[k]) for k in table)
    s['regressed']=sum(score(baseline[k]) and not score(table[k]) for k in table)
    s['any_auth']=sum('auth' in words(r['hyp']) for r in rows if 'auth' in words(r['ref']))
    s['auth_as_off']=sum('off' in words(r['hyp']) for r in rows if r['kind']=='auth')
    print(mode,s)
    summaries.append(dict(mode=mode,**s))
with open('summary.csv','w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=summaries[0].keys())
    w.writeheader()
    w.writerows(summaries)
