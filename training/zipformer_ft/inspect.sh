#!/usr/bin/env bash
cd /workspace/icefall/egs/librispeech/ASR
echo "== finetune.sh"; cat finetune.sh | grep -vE '^\s*#|^\s*$' | head -60
cd zipformer
echo "== tham số finetune"; grep -nE '"--(do-finetune|init-modules|finetune-ckpt|use-mux|base-lr|num-epochs|max-duration|causal|chunk-size|left-context-frames|use-fp16|bpe-model|exp-dir|lr-epochs|lr-batches|enable-spec-aug|enable-musan|manifest-dir|on-the-fly-feats|num-workers)"' finetune.py asr_datamodule.py train.py | head -40
echo "== đoạn nạp dữ liệu"; sed -n 1285,1370p finetune.py
