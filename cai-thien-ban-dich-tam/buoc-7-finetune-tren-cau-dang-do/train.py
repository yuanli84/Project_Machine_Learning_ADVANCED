"""Finetune Marian opus-mt-en-vi trên dữ liệu JSONL do build_dataset.py tạo (GPU, bf16, vòng lặp train đơn giản).

  python train.py --data data/prefix.jsonl --out models/ft-prefix
  python train.py --data data/full.jsonl   --out models/ft-full        # nhóm đối chứng

Mỗi dòng JSONL: {"src": ..., "tgt": ..., "eos": true|false}. eos=false: nhãn KHÔNG có mảnh kết thúc câu (ví dụ prefix).
Cần torch bản CUDA, transformers, sentencepiece, sacremoses (venv riêng, xem README).
"""
from __future__ import annotations
import argparse
import json
import math
import random
import time
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Helsinki-NLP/opus-mt-en-vi")
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--warmup", type=int, default=300)
    ap.add_argument("--max-len", type=int, default=96)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--limit", type=int, default=0, help="chỉ dùng N ví dụ đầu (chạy thử)")
    a = ap.parse_args()

    import torch
    from transformers import AutoTokenizer, MarianMTModel

    random.seed(a.seed)
    torch.manual_seed(a.seed)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print("thiết bị:", dev, torch.cuda.get_device_name(0) if dev == "cuda" else "")
    tok = AutoTokenizer.from_pretrained(a.model)
    model = MarianMTModel.from_pretrained(a.model).to(dev)
    model.train()
    rows = [json.loads(l) for l in open(a.data, encoding="utf-8")]
    if a.limit:
        rows = rows[: a.limit]
    print(len(rows), "ví dụ")

    # Token hoá một lần; nhãn có hoặc không có mảnh kết thúc câu tuỳ ví dụ.
    t0 = time.time()
    src_ids = tok([r["src"] for r in rows], max_length=a.max_len, truncation=True)["input_ids"]
    tgt_ids = tok(text_target=[r["tgt"] for r in rows], max_length=a.max_len, truncation=True)["input_ids"]
    eos = tok.eos_token_id
    data = []
    for r, s, t in zip(rows, src_ids, tgt_ids):
        if not r["eos"] and t and t[-1] == eos:
            t = t[:-1]
        if s and t:
            data.append((s, t))
    print(f"token hoá xong {len(data)} ví dụ ({time.time() - t0:.0f} s)")

    steps_per_epoch = math.ceil(len(data) / a.batch)
    total = int(steps_per_epoch * a.epochs)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / a.warmup) * max(0.0, 1 - s / total))
    pad = tok.pad_token_id

    def batch_of(items):
        ms, mt = max(len(s) for s, _ in items), max(len(t) for _, t in items)
        src = torch.full((len(items), ms), pad)
        att = torch.zeros((len(items), ms), dtype=torch.long)
        lab = torch.full((len(items), mt), -100)
        for i, (s, t) in enumerate(items):
            src[i, : len(s)] = torch.tensor(s)
            att[i, : len(s)] = 1
            lab[i, : len(t)] = torch.tensor(t)
        return src.to(dev), att.to(dev), lab.to(dev)

    step, t0, run_loss = 0, time.time(), 0.0
    while step < total:
        order = list(range(len(data)))
        random.shuffle(order)
        # xếp theo độ dài trong từng khối 100 batch để ít phải đệm
        chunks = [order[i: i + a.batch * 100] for i in range(0, len(order), a.batch * 100)]
        batches = []
        for c in chunks:
            c.sort(key=lambda i: len(data[i][0]))
            batches += [c[i: i + a.batch] for i in range(0, len(c), a.batch)]
        random.shuffle(batches)
        for b in batches:
            if step >= total:
                break
            src, att, lab = batch_of([data[i] for i in b])
            with torch.autocast(dev, dtype=torch.bfloat16, enabled=dev == "cuda"):
                loss = model(input_ids=src, attention_mask=att, labels=lab).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            run_loss += loss.item()
            if step % 200 == 0:
                print(f"bước {step}/{total}  loss {run_loss / 200:.3f}  {time.time() - t0:.0f} s", flush=True)
                run_loss = 0.0
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out)
    tok.save_pretrained(out)
    print("đã lưu", out)


if __name__ == "__main__":
    main()
