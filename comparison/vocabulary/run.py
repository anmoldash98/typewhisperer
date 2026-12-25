"""Run in ~/typewhisperer/vocabulary-bench on the Pi with the existing speech venv."""
import json, random, subprocess, sys, time, resource
from pathlib import Path
import numpy as np
import soundfile as sf
import sherpa_onnx as so

root=Path(__file__).resolve().parent
model=root.parent/"models"/"parakeet"
clips=root/"tw-vocab-clips"
rows=json.loads((clips/"manifest.json").read_text())
random.Random(73).shuffle(rows)
mode=sys.argv[1]
paths=int(sys.argv[2]) if len(sys.argv)>2 else 4
label=mode if paths==4 else f"{mode}-paths{paths}"
beam=mode!="greedy"
score=0 if mode in ("greedy","beam") else float(mode)
kw={}
if score:
    hot=root/"auth.txt"
    hot.write_text("▁aut h\n")
    kw=dict(hotwords_file=str(hot),hotwords_score=score)
def temp():
    return int(Path("/sys/class/thermal/thermal_zone0/temp").read_text())/1000
def power():
    return subprocess.check_output(["vcgencmd","get_throttled"],text=True).strip()
def cool():
    if temp()>=75:
        while temp()>66:
            time.sleep(3)
def audio(row):
    a,sr=sf.read(clips/(row['id']+'.wav'),dtype='float32')
    assert sr==16000 and a.ndim==1
    a-=a.mean()
    a*=min(100,.8/max(.00001,np.max(np.abs(a))))
    return a
start=time.perf_counter()
rec=so.OfflineRecognizer.from_transducer(
    encoder=str(model/'encoder.int8.onnx'),decoder=str(model/'decoder.int8.onnx'),
    joiner=str(model/'joiner.int8.onnx'),tokens=str(model/'tokens.txt'),num_threads=4,
    model_type="nemo_transducer",decoding_method="modified_beam_search" if beam else "greedy_search",
    max_active_paths=paths,**kw)
print('start',mode,so.__version__,round(time.perf_counter()-start,2),power(),temp(),flush=True)
def decode(a):
    start=time.perf_counter()
    stream=rec.create_stream()
    stream.accept_waveform(16000,a)
    rec.decode_stream(stream)
    return stream.result.text.strip(),time.perf_counter()-start
decode(audio(rows[0]))
with open(root/(label+'.jsonl'),'w') as out:
    for i,r in enumerate(rows):
        if paths==2:
            time.sleep(1.2)
            flags=int(power().split("=")[1],16)
            if flags & 0xf:
                time.sleep(12)
                assert not int(power().split("=")[1],16) & 0xf
        cool()
        text,seconds=decode(audio(r))
        print(json.dumps(dict(**r,mode=label,hyp=text,elapsed=seconds,temp=temp())),file=out,flush=True)
        if i%16==15: print(mode,i+1,temp(),power(),flush=True)
print('Peak MiB',round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024),flush=True)
