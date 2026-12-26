#!/usr/bin/env bash
# Kiểm tra môi trường icefall trong container: GPU, thư viện, script finetune/export có sẵn không.
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
python - <<'EOF'
import torch, k2, lhotse
print("torch", torch.__version__, "cuda", torch.cuda.is_available(), "k2", k2.__version__, "lhotse", lhotse.__version__)
EOF
ls /workspace/icefall/egs/librispeech/ASR/zipformer | grep -E 'finetune|export-onnx-streaming|^train.py|decode.py|asr_datamodule' || true
ls /workspace/icefall/egs/librispeech/ASR/zipformer/../ | head -30
