"""Finetune Marian EN→VI với thiết lập cố định (training/README.md). Mỗi lần thử nghiệm chỉ đổi dữ liệu hoặc một tham số.

Dữ liệu train truyền bằng --data: mỗi mục là "<thư mục có en.txt, vi.txt>[*số lần lặp]".
Ví dụ:
  python train.py --id E1 --data ../data/e1/iwslt ../data/e1/phomt
  python train.py --id E4a --data ../data/e3/iwslt*3 ../data/e3/phomt
  python train.py --id E4c --init ../runs/E3/best --data ../data/e3/iwslt --lr 1e-5 --steps 8000
Kết quả: training/runs/<id>/best (model tốt nhất theo chrF++ trên IWSLT dev), log_history.json, dev_curve.png
"""
from __future__ import annotations
import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import sacrebleu
import torch

from common import RUNS, SEED, BASE_MODEL, read_pair, read_lines

MAX_LEN = 128


def load_dir(spec: str) -> tuple[list[str], list[str]]:
    path, _, rep = spec.partition("*")
    p = Path(path)
    en, vi = read_pair((p / "en.txt", p / "vi.txt"))
    k = int(rep or 1)
    return en * k, vi * k


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--data", nargs="+", required=True)
    ap.add_argument("--init", default=BASE_MODEL)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--steps", type=int, default=20_000)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--accum", type=int, default=1)
    ap.add_argument("--warmup", type=int, default=500)
    ap.add_argument("--eval-every", type=int, default=2_000)
    ap.add_argument("--dev", nargs="+", default=["iwslt_dev", "phomt_dev_1500"])
    ap.add_argument("--dev-context", action="store_true", help="dev dạng 'câu trước ||| câu hiện tại' (E7)")
    ap.add_argument("--dev-noisy", action="store_true", help="thêm dev nhiễu kiểu ASR (E6)")
    a = ap.parse_args()

    from transformers import (MarianMTModel, MarianTokenizer, DataCollatorForSeq2Seq, Seq2SeqTrainer,
                              Seq2SeqTrainingArguments, set_seed)
    from datasets import Dataset
    from evaluate import with_context, noisy

    set_seed(SEED)
    out = RUNS / a.id
    out.mkdir(parents=True, exist_ok=True)
    tok = MarianTokenizer.from_pretrained(a.init)
    model = MarianMTModel.from_pretrained(a.init)

    en, vi = [], []
    for spec in a.data:
        e, v = load_dir(spec)
        en += e; vi += v
    print(f"[{a.id}] train: {len(en):,} cặp từ {a.data}", flush=True)

    def encode(batch):
        x = tok(batch["en"], max_length=MAX_LEN, truncation=True)
        x["labels"] = tok(text_target=batch["vi"], max_length=MAX_LEN, truncation=True)["input_ids"]
        return x

    train = Dataset.from_dict({"en": en, "vi": vi}).map(encode, batched=True, batch_size=2000, remove_columns=["en", "vi"])
    devs, refs = {}, {}
    for name in a.dev:
        s, r = read_pair(name)
        variants = [(name, s)]
        if a.dev_noisy and name.startswith("iwslt"):
            variants.append((name + "_noisy", [noisy(x) for x in s]))
        for label, src in variants:
            if a.dev_context:
                src = with_context(src)
            short = label.replace("_dev_1500", "").replace("_dev", "")
            devs[short] = Dataset.from_dict({"en": src, "vi": r}).map(encode, batched=True, remove_columns=["en", "vi"])
            refs[short] = r

    def make_metrics(name):
        def compute(pred):
            ids = np.where(pred.predictions < 0, tok.pad_token_id, pred.predictions)
            hyp = [t.strip() for t in tok.batch_decode(ids, skip_special_tokens=True)]
            ref = refs[name]
            return {"bleu": sacrebleu.corpus_bleu(hyp, [ref]).score,
                    "chrf": sacrebleu.corpus_chrf(hyp, [ref], word_order=2).score}
        return compute

    args = Seq2SeqTrainingArguments(
        output_dir=str(out / "ckpt"), seed=SEED, max_steps=a.steps, learning_rate=a.lr,
        warmup_steps=a.warmup, lr_scheduler_type="linear", label_smoothing_factor=0.1, weight_decay=0.01,
        per_device_train_batch_size=a.batch, gradient_accumulation_steps=a.accum, per_device_eval_batch_size=64,
        bf16=True, group_by_length=True, dataloader_num_workers=0,
        eval_strategy="steps", eval_steps=a.eval_every, save_strategy="steps", save_steps=a.eval_every,
        save_total_limit=1, load_best_model_at_end=True, metric_for_best_model="eval_iwslt_chrf",
        greater_is_better=True, predict_with_generate=True, generation_num_beams=4, generation_max_length=256,
        logging_steps=200, report_to=[], disable_tqdm=True,
    )

    class MultiMetricTrainer(Seq2SeqTrainer):
        """Mỗi tập dev có hàm chấm riêng (tham chiếu khác nhau)."""
        def evaluate(self, eval_dataset=None, ignore_keys=None, metric_key_prefix="eval", **kw):
            if isinstance(eval_dataset, dict) or eval_dataset is None:
                res = {}
                for name, ds in (eval_dataset or self.eval_dataset).items():
                    self.compute_metrics = make_metrics(name)
                    res.update(super().evaluate(ds, ignore_keys, f"{metric_key_prefix}_{name}", **kw))
                print(f"[{a.id}] step {self.state.global_step}: " +
                      ", ".join(f"{k[5:]}={v:.2f}" for k, v in res.items() if k.endswith(("bleu", "chrf"))), flush=True)
                return res
            return super().evaluate(eval_dataset, ignore_keys, metric_key_prefix, **kw)

    trainer = MultiMetricTrainer(model=model, args=args, train_dataset=train, eval_dataset=devs,
                                 data_collator=DataCollatorForSeq2Seq(tok, model=model), processing_class=tok)
    t0 = time.time()
    trainer.train()
    minutes = (time.time() - t0) / 60
    trainer.save_model(str(out / "best"))
    tok.save_pretrained(str(out / "best"))
    hist = trainer.state.log_history
    (out / "log_history.json").write_text(json.dumps(hist, indent=1), encoding="utf-8")
    meta = {"id": a.id, "data": a.data, "pairs": len(en), "init": a.init, "lr": a.lr, "steps": a.steps,
            "batch": a.batch * a.accum, "minutes": round(minutes, 1), "best_checkpoint": trainer.state.best_model_checkpoint,
            "best_metric": trainer.state.best_metric, "epochs": round(a.steps * a.batch * a.accum / len(en), 2)}
    (out / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4))
    for name in devs:
        pts = [(h["step"], h[f"eval_{name}_chrf"]) for h in hist if f"eval_{name}_chrf" in h]
        ax.plot(*zip(*pts), marker="o", label=f"{name} chrF++")
    ax.set_xlabel("bước"); ax.set_title(f"{a.id}: điểm dev theo số bước"); ax.legend(); fig.tight_layout()
    fig.savefig(out / "dev_curve.png", dpi=110)
    print(f"[{a.id}] xong sau {minutes:.0f} phút; tốt nhất {trainer.state.best_metric:.2f} tại {trainer.state.best_model_checkpoint}", flush=True)
    import shutil
    shutil.rmtree(out / "ckpt", ignore_errors=True)   # đã lưu best; bỏ checkpoint trung gian cho đỡ tốn ổ đĩa


if __name__ == "__main__":
    main()
