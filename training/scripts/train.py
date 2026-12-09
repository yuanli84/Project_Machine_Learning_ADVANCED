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
    ap.add_argument("--no-dev-eval", action="store_true",
                    help="không chấm dev trong lúc train, giữ checkpoint cuối (NLLB: số chấm trong Trainer sai, xem báo cáo 2.3)")
    ap.add_argument("--eval-batch", type=int, default=64, help="batch khi chấm dev (NLLB: 8, vì logits 256k từ chiếm nhiều VRAM)")
    ap.add_argument("--dev", nargs="+", default=["iwslt_dev", "phomt_dev_1500"])
    ap.add_argument("--dev-context", action="store_true", help="dev dạng 'câu trước ||| câu hiện tại' (E7)")
    ap.add_argument("--dev-noisy", action="store_true", help="thêm dev nhiễu kiểu ASR (E6)")
    ap.add_argument("--optim", default="adamw_torch", help="adafactor: tiết kiệm bộ nhớ (cần cho NLLB 600M trên GPU 8 GB)")
    ap.add_argument("--grad-ckpt", action="store_true", help="gradient checkpointing: đổi thời gian lấy bộ nhớ")
    ap.add_argument("--freeze-emb", action="store_true",
                    help="đóng băng embedding dùng chung (NLLB: 256k từ × 1024 ≈ 262M tham số) để vừa GPU 8 GB và nhanh hơn")
    ap.add_argument("--src-prefix", default="", help='thêm vào đầu câu nguồn khi train và chấm dev, vd. ">>vie<<" (E7)')
    a = ap.parse_args()

    from transformers import (MarianMTModel, MarianTokenizer, DataCollatorForSeq2Seq, Seq2SeqTrainer,
                              Seq2SeqTrainingArguments, set_seed)
    from datasets import Dataset
    from evaluate import with_context, noisy

    set_seed(SEED)
    out = RUNS / a.id
    out.mkdir(parents=True, exist_ok=True)
    is_nllb = "nllb" in str(a.init).lower() or (Path(a.init) / "sentencepiece.bpe.model").exists()
    if is_nllb:
        from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
        tok = AutoTokenizer.from_pretrained(a.init, src_lang="eng_Latn", tgt_lang="vie_Latn")
        model = AutoModelForSeq2SeqLM.from_pretrained(a.init)
        model.generation_config.forced_bos_token_id = tok.convert_tokens_to_ids("vie_Latn")
    else:
        tok = MarianTokenizer.from_pretrained(a.init)
        model = MarianMTModel.from_pretrained(a.init)
    if a.grad_ckpt:
        model.config.use_cache = False
    if a.freeze_emb:
        model.get_input_embeddings().weight.requires_grad_(False)     # lm_head dùng chung trọng số nên cũng đứng yên
        n_train = sum(p.numel() for p in model.parameters() if p.requires_grad)
        print(f"[{a.id}] đóng băng embedding; còn train {n_train / 1e6:.0f}M tham số", flush=True)

    en, vi = [], []
    for spec in a.data:
        e, v = load_dir(spec)
        en += e; vi += v
    print(f"[{a.id}] train: {len(en):,} cặp từ {a.data}", flush=True)

    def encode(batch):
        src = [a.src_prefix + " " + t for t in batch["en"]] if a.src_prefix else batch["en"]
        x = tok(src, max_length=MAX_LEN, truncation=True)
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
        per_device_train_batch_size=a.batch, gradient_accumulation_steps=a.accum, per_device_eval_batch_size=a.eval_batch,
        bf16=True, group_by_length=True, dataloader_num_workers=0,
        eval_strategy="no" if a.no_dev_eval else "steps", eval_steps=a.eval_every,
        save_strategy="no" if a.no_dev_eval else "steps", save_steps=a.eval_every,
        save_total_limit=1, load_best_model_at_end=not a.no_dev_eval, metric_for_best_model="eval_iwslt_chrf",
        greater_is_better=True, predict_with_generate=True, generation_num_beams=4, generation_max_length=256,
        logging_steps=200, report_to=[], disable_tqdm=True,
        optim=a.optim, gradient_checkpointing=a.grad_ckpt,
    )

    class MultiMetricTrainer(Seq2SeqTrainer):
        """Mỗi tập dev có hàm chấm riêng (tham chiếu khác nhau)."""
        def _get_eval_sampler(self, eval_dataset):
            # LỖI ĐÃ GẶP (2026-12-09): với group_by_length=True, transformers 4.57 cũng xáo thứ tự tập dev khi chấm
            # (LengthGroupedSampler), nên câu dịch bị so với câu mẫu của câu khác: điểm dev trong lúc train ra ~0,5 BLEU /
            # ~9,7 chrF++ và checkpoint "tốt nhất" bị chọn gần như ngẫu nhiên ở mọi lần train E1–E7. Chấm theo đúng thứ tự gốc.
            from torch.utils.data import SequentialSampler
            return SequentialSampler(eval_dataset)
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

    collator = DataCollatorForSeq2Seq(tok, model=model)
    if is_nllb:
        # Marian tự tạo decoder_input_ids từ labels trong collator; M2M100/NLLB thì không. Khi bật label smoothing, Trainer tách
        # labels ra trước khi gọi model, nên NLLB nhận batch thiếu đầu vào decoder và báo lỗi. Tự dịch labels sang phải ở đây.
        from transformers.models.m2m_100.modeling_m2m_100 import shift_tokens_right
        base_collator = collator

        def collator(features):
            b = base_collator(features)
            if "decoder_input_ids" not in b:
                b["decoder_input_ids"] = shift_tokens_right(b["labels"], tok.pad_token_id, model.config.decoder_start_token_id)
            return b
    trainer = MultiMetricTrainer(model=model, args=args, train_dataset=train, eval_dataset=devs,
                                 data_collator=collator, processing_class=tok)
    t0 = time.time()
    trainer.train()
    minutes = (time.time() - t0) / 60
    trainer.save_model(str(out / "best"))
    tok.save_pretrained(str(out / "best"))
    hist = trainer.state.log_history
    (out / "log_history.json").write_text(json.dumps(hist, indent=1), encoding="utf-8")
    meta = {"id": a.id, "data": a.data, "src_prefix": a.src_prefix, "pairs": len(en), "init": a.init, "lr": a.lr, "steps": a.steps,
            "batch": a.batch * a.accum, "minutes": round(minutes, 1), "best_checkpoint": trainer.state.best_model_checkpoint,
            "best_metric": trainer.state.best_metric, "epochs": round(a.steps * a.batch * a.accum / len(en), 2)}
    (out / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4))
    for name in devs:
        pts = [(h["step"], h[f"eval_{name}_chrf"]) for h in hist if f"eval_{name}_chrf" in h]
        if pts:
            ax.plot(*zip(*pts), marker="o", label=f"{name} chrF++")
    ax.set_xlabel("bước"); ax.set_title(f"{a.id}: điểm dev theo số bước"); ax.legend(); fig.tight_layout()
    fig.savefig(out / "dev_curve.png", dpi=110)
    print(f"[{a.id}] xong sau {minutes:.0f} phút; tốt nhất {trainer.state.best_metric} tại {trainer.state.best_model_checkpoint}", flush=True)
    import shutil
    shutil.rmtree(out / "ckpt", ignore_errors=True)   # đã lưu best; bỏ checkpoint trung gian cho đỡ tốn ổ đĩa


if __name__ == "__main__":
    main()
