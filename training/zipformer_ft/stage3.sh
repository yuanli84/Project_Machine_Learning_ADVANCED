#!/usr/bin/env bash
# C3 giai đoạn 3 (trong container): xuất epoch đã chọn sang ONNX streaming (chunk 16, ngữ cảnh trái 128) và INT8,
# đúng tham số script export của model gốc, để app dùng được ngay (cùng tên file, cùng cách gọi).
set -e
cd /workspace/icefall/egs/librispeech/ASR
EP=${EPOCH:?cần EPOCH}
ARCH="--num-encoder-layers 2,2,3,4,3,2 --downsampling-factor 1,2,4,8,4,2 --feedforward-dim 512,768,1024,1536,1024,768
 --num-heads 4,4,4,8,4,4 --encoder-dim 192,256,384,512,384,256 --query-head-dim 32 --value-head-dim 12 --pos-head-dim 4
 --pos-dim 48 --encoder-unmasked-dim 192,192,256,256,256,192 --cnn-module-kernel 31,31,15,15,15,31 --decoder-dim 512 --joiner-dim 512"
python zipformer/export-onnx-streaming.py \
  --tokens /work/pretrained/data/lang_bpe_500/tokens.txt \
  --use-averaged-model 0 --epoch $EP --avg 1 --exp-dir /work/exp_${ID:-c3} \
  --causal True --chunk-size 16 --left-context-frames 128 $ARCH
OUT=/work/onnx_${ID:-c3}
mkdir -p $OUT
for p in encoder decoder joiner; do
  cp /work/exp_${ID:-c3}/$p-epoch-$EP-avg-1-chunk-16-left-128.int8.onnx $OUT/$p-epoch-99-avg-1-chunk-16-left-128.int8.onnx
done
cp /work/pretrained/data/lang_bpe_500/tokens.txt /work/pretrained/data/lang_bpe_500/bpe.model $OUT/
ls -la $OUT
echo XONG_STAGE3
