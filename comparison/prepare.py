import duckdb,io,numpy as np,soundfile as sf,json
from pathlib import Path
clips=[]
for ident,audio,text in duckdb.sql("select id,audio.bytes,text from read_parquet('clean.parquet') order by id").fetchall():
    a,sr=sf.read(io.BytesIO(audio),dtype='float32')
    assert sr==16000
    if 3<=len(a)/sr<=10:
        clips.append((ident,a,text))
print(len(clips),len({x[0].split('-')[0] for x in clips}))
refs={}
for j,i in enumerate(np.linspace(0,len(clips)-1,10,dtype=int)):
    ident,a,text=clips[i]
    name=f'clip{j:02}'
    np.save(name,a)
    refs[name]=[ident,text]
    print(ident,len(a)/16000,text[:35])
# Repeat an actual 10-second input shape for the latency gate.
a=np.load('clip04.npy')
np.save('ten',np.pad(a,(0,160000-len(a))))
Path('refs.json').write_text(json.dumps(refs))
