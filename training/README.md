# "Hey Aegis" modelini o'rgatish

`src/aegis/models/hey_aegis.onnx` shu skriptlar bilan o'rgatilgan. Uni qayta o'rgatish yoki boshqa uyg'otish
iborasi uchun model qilish uchun (Linux, Python 3.11, ~3 GB bo'sh joy, GPU shart emas):

```bash
uv venv --python 3.11 venv
VIRTUAL_ENV=$PWD/venv uv pip install torch --index-url https://download.pytorch.org/whl/cpu
VIRTUAL_ENV=$PWD/venv uv pip install piper-tts soxr onnxruntime numpy onnx soundfile
```

Ma'lumotlar (`data/` ga):

- Piper ovozi: [en_US-libritts_r-medium](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/libritts_r/medium)
  (`.onnx` va `.onnx.json`), 904 xil ovoz.
- openWakeWord'ning tayyor belgilari ([davidscripka/openwakeword_features](https://huggingface.co/datasets/davidscripka/openwakeword_features)):
  `validation_set_features.npy` (tekshirish uchun) va ACAV100M faylidan bo'laklar (salbiy misollar).

Uch qadam:

```bash
venv/bin/python generate.py --voice data/en_US-libritts_r-medium.onnx --out data/tts
venv/bin/python features.py --tts data/tts --models ../src/aegis/models --negatives <ibora yo'q audio papkalar> --out data/features.npz
venv/bin/python train.py --features data/features.npz --acav 'data/acav_*.bin' --val data/validation_set_features.npy --out ../src/aegis/models/hey_aegis.onnx
```

1. `generate.py` — Piper bilan "Hey Aegis"ni har xil talaffuzda ("Eyjis", "Iijis", "Ejis") va unga o'xshash, lekin
   boshqa iboralarni ("hey age", "hey Aziz", yolg'iz "Aegis", ...) aytadi. Iboralar fayl boshida.
2. `features.py` — ularni shovqin, xona aks-sadosi va fon tovushlari bilan aralashtirib, Aegis ishlatadigan
   16×96 belgilarga aylantiradi. `--negatives` ga ibora aytilmagan har qanday audio (suhbat, musiqa) bering.
3. `train.py` — kichik tasniflagichni o'rgatadi, soatiga nechta xato uyg'onishini o'lchaydi va ONNX qilib saqlaydi.

Boshqa ibora uchun `generate.py` dagi `NAMES`, `HEYS` va salbiy ro'yxatlarni o'zgartiring, modelni
`AEGIS_WAKE_MODEL=/yo'l/model.onnx` bilan ulang.
