"""Make a fixed set of synthetic English contrast cases locally on macOS."""
import json
from pathlib import Path
import subprocess
import sys
import wave

cases = {
    "auth": [
        "Check the auth token.",
        "We need to update the auth middleware.",
        "The auth service is down.",
        "Can you fix the auth flow?",
        "I think the issue is with auth.",
        "Let's talk about auth tomorrow.",
    ],
    "off": [
        "Turn off the lights.",
        "Take tomorrow off.",
        "Please switch off the microphone.",
        "Can you turn off the server?",
        "The token expired after I logged off.",
        "Let's turn off the login screen.",
    ],
    "mixed": [
        "Turn off the auth service.",
        "Check the auth token before you log off.",
    ],
    "other": [
        "Open the office door.",
        "The author wrote about authentication.",
    ]
}
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
rows = []
for voice in ["Samantha", "Daniel", "Karen", "Rishi"]:
    for kind, lines in cases.items():
        for index, sentence in enumerate(lines):
            name = f"{voice}-{kind}-{index}"
            tmp = out / (name+".aiff")
            wav = out / (name+".wav")
            subprocess.run(["say","-v",voice,"-r","175","-o",str(tmp),sentence],check=True)
            subprocess.run(["afconvert","-f","WAVE","-d","LEI16@16000",str(tmp),str(wav)],check=True)
            with wave.open(str(wav),"rb") as f:
                assert f.getnchannels()==1 and f.getframerate()==16000 and f.getnframes()>4000
                rows.append(dict(id=name,voice=voice,kind=kind,ref=sentence,seconds=f.getnframes()/16000))
            tmp.unlink()
    print(voice,len(rows),flush=True)
(out/"manifest.json").write_text(json.dumps(rows,indent=2))
print(sum(r['seconds'] for r in rows))
