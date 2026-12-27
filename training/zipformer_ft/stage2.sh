#!/usr/bin/env bash
# C3 giai đoạn 2 (trong container): finetune Zipformer streaming từ checkpoint gốc trên bộ TED theo giọng.
set -e
cd /workspace/icefall/egs/librispeech/ASR
cp /work/finetune_ted.py zipformer/finetune_ted.py
ARCH="--num-encoder-layers 2,2,3,4,3,2 --downsampling-factor 1,2,4,8,4,2 --feedforward-dim 512,768,1024,1536,1024,768
 --num-heads 4,4,4,8,4,4 --encoder-dim 192,256,384,512,384,256 --query-head-dim 32 --value-head-dim 12 --pos-head-dim 4
 --pos-dim 48 --encoder-unmasked-dim 192,192,256,256,256,192 --cnn-module-kernel 31,31,15,15,15,31 --decoder-dim 512 --joiner-dim 512"
python zipformer/finetune_ted.py \
  --world-size 1 --num-epochs ${EPOCHS:-15} --start-epoch 1 \
  --exp-dir /work/exp_${ID:-c3} \
  --do-finetune 1 --finetune-ckpt /work/pretrained/exp/pretrained.pt \
  --bpe-model /work/pretrained/data/lang_bpe_500/bpe.model \
  --manifest-dir ${MANIFEST:-/work/data} \
  --base-lr ${LR:-0.002} --lr-epochs 100 --lr-batches 100000 \
  --use-fp16 1 --max-duration 300 --enable-musan 0 --num-workers 2 \
  --causal 1 --chunk-size 16,32,64,-1 --left-context-frames 64,128,256,-1 \
  $ARCH
echo XONG_STAGE2
