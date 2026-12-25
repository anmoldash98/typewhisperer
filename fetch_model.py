"""Download the pinned Parakeet export and verify each file before use."""
import hashlib
import json
from pathlib import Path
import subprocess

repo = "csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
revision = "ed5d745623472f97cfc2e6c2916ee248798fc5a8"
dest = Path(__file__).resolve().parent / "models" / "parakeet"
dest.mkdir(parents=True, exist_ok=True)
curl = ["curl", "--retry", "3", "-fsSL"]
url = f"https://huggingface.co/api/models/{repo}/revision/{revision}?blobs=true"
files = {f["rfilename"]: f for f in json.loads(subprocess.check_output(curl + [url]))["siblings"]}

def verified(path, info):
    if not path.exists() or path.stat().st_size != info["size"]:
        return False
    if "lfs" in info:
        digest = hashlib.sha256()
        expected = info["lfs"]["sha256"]
    else:
        digest = hashlib.sha1(f"blob {info['size']}\0".encode())
        expected = info["blobId"]
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1048576), b""):
            digest.update(block)
    return digest.hexdigest() == expected

for name in ("tokens.txt", "test_wavs/en.wav", "decoder.int8.onnx", "joiner.int8.onnx", "encoder.int8.onnx"):
    target = dest / Path(name).name
    if not verified(target, files[name]):
        tmp = target.with_suffix(".part")
        subprocess.run(curl + [f"https://huggingface.co/{repo}/resolve/{revision}/{name}", "-o", str(tmp)], check=True)
        if not verified(tmp, files[name]):
            raise ValueError(f"Checksum mismatch for {name}")
        tmp.replace(target)
    print("Verified", name, flush=True)
