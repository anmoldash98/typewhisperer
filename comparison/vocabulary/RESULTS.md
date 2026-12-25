# Personal vocabulary benchmark · Raspberry Pi 5 · 14 December 2026

Can a local vocabulary hint improve “auth” without rewriting “off”? This comparison uses the deployed Parakeet TDT 0.6B v3 INT8 export with sherpa-onnx 2.0.4, four CPU threads and the same audio normalization as the dictation app. All model runs used a separate low-priority process. The production recognizer, correction rules and recordings were untouched.

## Results

I’d try two paths at score 3 for everyday dictation. The median cost was 98 ms above baseline. If the specific off-for-auth mistake matters most, four paths at score 3 corrected two of the four baseline substitutions in auth-only clips, versus one with two paths. Test on natural speech before switching the default.

| Configuration | Auth only | Off only | Mixed | Word error rate | Median | 95th percentile |
|---|---:|---:|---:|---:|---:|---:|
| Current greedy | 10/24 | 24/24 | 4/8 | 8.91% | 295 ms | 346 ms |
| Four paths, no hint | 11/24 | 24/24 | 4/8 | 7.47% | 591 ms | 770 ms |
| Four paths, 0.5 | 14/24 | 24/24 | 5/8 | 6.61% | 579 ms | 841 ms |
| Four paths, 1.5 | 17/24 | 24/24 | 6/8 | 5.75% | 584 ms | 782 ms |
| Four paths, 3 | 21/24 | 24/24 | 6/8 | 4.6% | 601 ms | 831 ms |
| Two paths, 3 | 19/24 | 24/24 | 6/8 | 5.17% | 393 ms | 523 ms |

None of the eight related-word controls acquired a false auth in any configuration. Peak benchmark process memory was 878–889 MiB. The power dips cleared, and both live services were running at the end.

## Test design

- Four macOS voices (Samantha, Daniel, Karen and Rishi) each read the same 16 prompts at 175 words per minute. The resulting 64 unique clips contain 105.21 seconds of audio and 348 reference words. They cover six auth-only, six off-only, two mixed and two related-word prompts per voice. Examples include “The token expired after I logged off” and “The author wrote about authentication.”
- Synthetic voices make the comparison repeatable and cannot establish performance on an individual speaker’s voice, room acoustics, or longer natural speech. A single vocabulary term was tested. Repeating the same prompts with multiple voices does not constitute 64 independent scenarios.
- Greedy is the current decoder. Modified beam search compares multiple transcriptions. The unboosted beam run separates decoder effects from vocabulary effects. The vocabulary file contains just the two word pieces `▁aut h` observed in the decoder. Boost scores are per token. All scores use raw recognizer output before substitutions and filler cleanup.
- Each configuration decoded one untimed warm-up followed by the same randomized clip order. Times include stream creation, input acceptance and decoding. They exclude model initialization, file reads, cooling breaks, microphone capture and Bluetooth typing. Each clip was timed once per configuration. The two-path trial includes extra pauses between clips to reduce sustained load.
- The Pi logged brief undervoltage events during the four-path score 3 and 0.5 runs and the two-path score 3 trial. Treat those latency numbers as approximate. Temperature was checked between clips, with pauses for cooling. Small timing differences should be treated as noise.

## Examples from the four-path score 3 run

| Reference | Current transcript | Boosted transcript |
|---|---|---|
| Can you fix the auth flow? | Can you fix the off flow? | Can you fix the auth flow? |
| Turn off the auth service. | Turn off the old service. | Turn off the auth service. |
| The auth service is down. | The off service is down. | The off service is down. |

One voice produced an empty transcript on “Turn off the auth service” with both the baseline and the four-path strong boost. It remains in the scores. In the 24 auth-only clips, four baseline errors specifically used “off”. The strong four-path setting fixed two of those four. The other gains include correcting misrecognitions such as “earth” and “oath”.

Applying an unconditional whole-word off → auth substitution to the 64 baseline transcripts gave 14/24 auth-only, 0/24 off-only and 0/8 mixed. Word error rate rose to 57/348 (16.38%). This comparator was simulated in analysis only.

## Reading the data

[Per-clip transcripts and times](clips.csv) · [Aggregate results](summary.csv)

Auth-only and off-only scores count clips containing the correct target and no competing target. Mixed clips require both words in the right order. The 8 related-word controls are scored separately for false auth insertions. Word error rate counts word substitutions, deletions and insertions divided by 348. Scoring ignores capitalization, punctuation and apostrophes. An empty transcription counts as deletions.

## Reproduction

Use `python3 prepare.py tw-vocab-clips` on a Mac with the four voices installed. Copy that directory and the scripts into a benchmark directory directly under the Pi project. Run each configuration separately with the Pi speech environment, e.g. `nice -n 10 ~/dictation-venv/bin/python run.py 3 2` for score 3, two paths. The first argument accepts greedy, beam or a numeric score. The second defaults to four paths. Run `python3 report.py greedy beam 0.5 1.5 3 3-paths2` alongside the JSONL results to regenerate both CSVs. Each JSONL file contains the reference, hypothesis, duration, elapsed time and temperature for every trial.

The installed version’s [NeMo decoder](https://github.com/k2-fsa/sherpa-onnx/blob/v2.0.4/sherpa-onnx/csrc/offline-recognizer-transducer-nemo-impl.h) initializes hotwords for modified beam search. The [token parser](https://github.com/k2-fsa/sherpa-onnx/blob/v2.0.4/sherpa-onnx/csrc/utils.cc) accepts pre-tokenized phrases.
