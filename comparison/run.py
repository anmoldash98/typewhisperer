import ctypes as c, resource,sys,time,json,re
from pathlib import Path
import numpy as np

def load(name):
    if name=='turbo':
        lib=c.CDLL('./turbo.so')
        lib.load_model.argtypes=[c.c_char_p]
        lib.load_model.restype=c.c_void_p
        lib.recognize.argtypes=[c.c_void_p,c.c_void_p,c.c_int]
        lib.recognize.restype=c.c_char_p
        ctx=lib.load_model(b'../models/turbo-q5.bin')
        if not ctx: raise RuntimeError('load failed')
        return lambda a:lib.recognize(ctx,a.ctypes.data,len(a)).decode()
    import sherpa_onnx
    root=Path('../models')/name
    rec=sherpa_onnx.OfflineRecognizer.from_transducer(
        **{k:str(root/(k+'.int8.onnx')) for k in ('encoder','decoder','joiner')},
        tokens=str(root/'tokens.txt'),model_type='nemo_transducer',num_threads=4,decoding_method='greedy_search')
    def decode(a):
        stream=rec.create_stream()
        stream.accept_waveform(16000,a)
        rec.decode_stream(stream)
        return stream.result.text
    return decode

def words(s):
    return re.findall('[a-z0-9]+',s.lower().replace("'","").replace("’",""))

def errors(x,y):
    d=list(range(len(y)+1))
    for i,a in enumerate(x):
        row=[i+1]
        for j,b in enumerate(y):
            row.append(min(row[-1]+1,d[j+1]+1,d[j]+(a!=b)))
        d=row
    return d[-1]

def run(model,entries):
    begin=time.monotonic()
    decode=load(model)
    print('load',model,round(time.monotonic()-begin,3),flush=True)
    for label,a,ref in entries:
        a=a-a.mean()
        a=np.ascontiguousarray(a*min(100,.8/max(.00001,np.max(np.abs(a)))),dtype=np.float32)
        t=time.monotonic()
        result=decode(a)
        sec=time.monotonic()-t
        print(label,round(len(a)/16000,3),round(sec,3),len(words(ref)),errors(words(ref),words(result)),round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024),int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000,flush=True)

if __name__=='__main__':
    refs=json.loads(Path('refs.json').read_text())
    run(sys.argv[1],[('warmup',np.load('ten.npy'),refs['clip04'][1])]+[(k,np.load(k+'.npy'),v[1]) for k,v in refs.items()]+[('ten',np.load('ten.npy'),refs['clip04'][1])])
