# Models in this folder

| File | What it is | License |
|---|---|---|
| `melspectrogram.onnx` | openWakeWord's melspectrogram front end, from [openWakeWord v0.5.1](https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1) | Apache 2.0 (Copyright 2022 David Scripka) |
| `embedding_model.onnx` | Google's [speech_embedding](https://www.kaggle.com/models/google/speech-embedding) model as converted by openWakeWord, same release | Apache 2.0 |
| `silero_vad.onnx` | [Silero VAD](https://github.com/snakers4/silero-vad), same release | MIT |
| `hey_aegis.onnx` | The "Hey Aegis" classifier, trained for Aegis with `training/` | CC BY-NC-SA 4.0 |

## hey_aegis.onnx

Trained in December 2026 by the Aegis authors with the scripts in `training/`, from:

- Synthetic speech made with [Piper](https://github.com/OHF-Voice/piper1-gpl) and the
  [en_US-libritts_r-medium](https://huggingface.co/rhasspy/piper-voices) voice (trained on LibriTTS-R, CC BY 4.0).
- Negative examples from openWakeWord's precomputed
  [ACAV100M features](https://huggingface.co/datasets/davidscripka/openwakeword_features) (CC BY-NC-SA 4.0), and
  other audio that does not contain the phrase.

Because of the ACAV100M features, the model is shared under the same terms:
[Creative Commons Attribution-NonCommercial-ShareAlike 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
You may use, share and adapt it for non-commercial purposes, with attribution, under the same license. The rest of
Aegis is MIT (see `LICENSE` at the top of the repository).

Measured on openWakeWord's ~11 h false-positive validation set (conversation and music) and on held-out synthetic
voices, at Aegis' default setting (score ≥ 0.6 on 2 frames in a row):

| | |
|---|---|
| False wakes | ~0.2 per hour |
| Detected, quiet room | ~89% |
| Detected, room echo | ~55% |
| Detected, background noise | ~53% |

Real voices may score differently; `AEGIS_WAKE_THRESHOLD=0.5` makes it hear more, at more false wakes.
