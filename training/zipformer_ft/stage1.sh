#!/usr/bin/env bash
# C3 giai đoạn 1 (chạy trong container): tải checkpoint gốc, chuẩn bị dữ liệu TED, tạo script finetune nạp dữ liệu TED.
set -e
cd /work
HF=https://huggingface.co/Zengwei/icefall-asr-librispeech-streaming-zipformer-2023-05-17/resolve/main
mkdir -p pretrained/exp pretrained/data/lang_bpe_500
for f in exp/pretrained.pt data/lang_bpe_500/bpe.model data/lang_bpe_500/tokens.txt; do
  [ -s pretrained/$f ] || curl -sSL -o pretrained/$f $HF/$f
  ls -la pretrained/$f
done
python /work/prep_ted.py
# Bản sao finetune.py: chỉ đổi phần nạp dữ liệu (GigaSpeech/LibriSpeech -> TED theo giọng), mọi thứ khác giữ nguyên.
python - <<'EOF'
from pathlib import Path
src = Path("/workspace/icefall/egs/librispeech/ASR/zipformer/finetune.py").read_text()
a = "    gigaspeech_cuts = librispeech.gigaspeech_subset_small_cuts()\n"
assert a in src
src = src.replace(a, '    from lhotse import load_manifest_lazy\n    gigaspeech_cuts = load_manifest_lazy(args.manifest_dir / "ted_cuts_train.jsonl.gz")\n')
b = ("    valid_cuts = librispeech.dev_clean_cuts()\n    valid_cuts += librispeech.dev_other_cuts()\n"
     "    gigaspeech_dev_cuts = librispeech.gigaspeech_dev_cuts()\n")
assert b in src
src = src.replace(b, '    valid_cuts = load_manifest_lazy(args.manifest_dir / "ted_cuts_dev.jsonl.gz")\n')
c = ('    valid_sets = ["librispeech", "gigaspeech"]\n    valid_dls = [\n        librispeech.valid_dataloaders(valid_cuts),\n'
     '        librispeech.valid_dataloaders(gigaspeech_dev_cuts),\n    ]\n')
assert c in src
src = src.replace(c, '    valid_sets = ["ted"]\n    valid_dls = [librispeech.valid_dataloaders(valid_cuts)]\n')
Path("/workspace/icefall/egs/librispeech/ASR/zipformer/finetune_ted.py").write_text(src)
Path("/work/finetune_ted.py").write_text(src)
print("đã tạo finetune_ted.py")
EOF
echo XONG_STAGE1
