# Typewhisperer model comparison · 13 December 2026

Keep Parakeet v3 INT8 as the default. These are single-session observations on the Pi 5 (8 GB), with the live services running idle. No personal audio was used. No production settings changed.

## Matched latency check

One public 7.52-second clip (1272-135031-0023) with silence appended to reach 10 seconds. Times exclude loading. Both Parakeet models ran this input at the start and end. Whisper ran only once after cooling. All three made 2 normalized word errors against 22 reference words.

| Engine | First decode | Repeat | Peak process RSS across run |
|---|---:|---:|---:|
| Parakeet v3 INT8 | 1.140 s | 1.211 s | 1047 MiB |
| Parakeet Ultra INT8 | 1.138 s | 1.243 s | 1026 MiB |
| Whisper Large v3 Turbo Q5_0 | 51.499 s | untested | 756 MiB |

## Short English clips

Ten distinct clips totaling 59.005 seconds and 148 reference words, from one LibriSpeech reader. V3 took 7.018 s in total, with 7 word errors (4.73%). Ultra took 7.469 s, with 11 errors (7.43%). Small sample, sensitive to proper nouns. No score for Whisper on this set. The padded input was excluded from both totals.

- Public dataset [LibriSpeech sample](https://huggingface.co/datasets/hf-internal-testing/librispeech_asr_dummy), clean validation parquet SHA-256 4e69a06fa5edc90921e5e7e39a7084881f8b3ed9c805c574f4f39c6fde27c603. See prepare.py for selection.
- Four CPU threads. Same 16 kHz mono input, DC removal, bounded peak normalization. Greedy decoding without dictionary. Lowercase ASCII word edit distance, apostrophes removed, punctuation ignored.
- sherpa-onnx transducers with the deployed v3 and [Ultra](https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-ultra-int8) revision 402e1190ce85b9793118ee223db21fb0d12f52db. [whisper.cpp](https://github.com/ggml-org/whisper.cpp/releases/tag/v1.9.6) v1.9.6 native CPU build, default audio context, [Turbo Q5_0](https://huggingface.co/ggerganov/whisper.cpp) SHA-256 394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2. Only the ten-second input was passed to run() for Turbo.
- The Pi logged undervoltage near the end of Ultra. Whisper started around 60°C, reached 84.5°C and hit thermal limits. Timings may be affected. No optimized-window rerun or additional stress test. Check power delivery and cooling before sustained testing.
