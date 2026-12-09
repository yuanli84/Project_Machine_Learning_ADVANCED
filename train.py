"""Train (finetune) model dịch Anh → Việt dùng chung cho Pipeline A, B, C.

Cách chạy (cần GPU; dùng môi trường training/.venv có torch + CUDA):
    training\\.venv\\Scripts\\python train.py                 # Marian opus-mt-en-vi -> giống model E7 đang dùng cho A, B, C
    training\\.venv\\Scripts\\python train.py --steps 200     # chạy thử nhanh

Kết quả lưu ở training/runs/<tên>/best. Đưa vào app:
    training\\.venv\\Scripts\\python training/scripts/deploy_mt.py --model training/runs/<tên>/best --name opus-mt-en-vi-ft-ct2 --to a b c

Các siêu tham số dưới đây là cấu hình tốt nhất tìm được qua các thí nghiệm E1–E9 (xem BAO_CAO_THUC_NGHIEM.md, mục 2, 7, 8).
App chỉ dùng Marian (75 MB, nhanh trên CPU) vì là app nhỏ bật thường trực. NLLB-600M đã thử (N1, N2; mục 2.3, 8.1): hơn rất ít
mà nặng gấp 8, chậm gấp 4–8 lần nên bỏ. Code train NLLB vẫn giữ ở training/scripts/train.py để tái lập thí nghiệm đó.
Muốn thử một thay đổi thì sửa đúng một dòng trong CONFIG rồi chạy lại.
"""
import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import sacrebleu
import torch
from datasets import Dataset
from transformers import (AutoModelForSeq2SeqLM, AutoTokenizer, DataCollatorForSeq2Seq, Seq2SeqTrainer,
                          Seq2SeqTrainingArguments, set_seed)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "training" / "data"
IWSLT = ROOT / "dataset" / "iwslt15-en-vi" / "clean"

# ---------------------------------------------------------------- cấu hình (đã chọn qua thí nghiệm)
CONFIG = {
    "marian": {
        "base_model": "Helsinki-NLP/opus-mt-en-vi",
        "src_prefix": ">>vie<<",      # token ngôn ngữ đích: +3,5 BLEU với Marian gốc (mục 2.1b); train kèm token = E7
        "lr": 5e-5,                   # 1e-4 tệ hơn (E5)
        "steps": 10_000,              # 20.000 bước không hơn trên văn nói (E8)
        "batch": 32, "accum": 1,
        "optim": "adamw_torch",
        "freeze_embeddings": False,
    },
}
# Dữ liệu train: IWSLT (văn nói TED, lặp 3 lần — E4a) + 500k câu PhoMT (văn viết), đã bỏ câu trùng dev/test (E2)
# và 30% câu tiếng Anh viết thường + bỏ dấu câu giống đầu ra nhận dạng giọng nói (E6). Tạo bằng training/scripts/prepare_data.py.
TRAIN_PARTS = [(DATA / "e6_e2" / "iwslt", 3), (DATA / "e6_e2" / "phomt", 1)]
DEV = {"iwslt": (IWSLT / "dev.en", IWSLT / "dev.vi"),
       "phomt": (DATA / "phomt_dev_1500" / "en.txt", DATA / "phomt_dev_1500" / "vi.txt")}
MAX_LEN = 128
SEED = 42


def read_lines(path: Path) -> list[str]:
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    return lines[:-1] if lines and lines[-1] == "" else lines


def load_train() -> tuple[list[str], list[str]]:
    en, vi = [], []
    for folder, repeat in TRAIN_PARTS:
        e, v = read_lines(folder / "en.txt"), read_lines(folder / "vi.txt")
        assert len(e) == len(v), f"{folder}: số câu EN và VI lệch nhau"
        en += e * repeat
        vi += v * repeat
        print(f"  {folder.name}: {len(e):,} cặp × {repeat}")
    return en, vi


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=CONFIG, default="marian")
    ap.add_argument("--name", help="tên thư mục trong training/runs (mặc định: final_<model>)")
    ap.add_argument("--steps", type=int, help="ghi đè số bước (để chạy thử)")
    a = ap.parse_args()
    cfg = dict(CONFIG[a.model])
    if a.steps:
        cfg["steps"] = a.steps
    out = ROOT / "training" / "runs" / (a.name or f"final_{a.model}")
    out.mkdir(parents=True, exist_ok=True)
    set_seed(SEED); random.seed(SEED)
    print(f"Model: {cfg['base_model']}  | lưu vào {out}")
    print(f"GPU: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'KHÔNG CÓ (sẽ rất chậm)'}")

    # 1. Tokenizer và model gốc
    tok = AutoTokenizer.from_pretrained(cfg["base_model"])
    model = AutoModelForSeq2SeqLM.from_pretrained(cfg["base_model"])
    if cfg["freeze_embeddings"]:
        model.get_input_embeddings().weight.requires_grad_(False)
    n_train = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"Số tham số được train: {n_train / 1e6:.0f}M")

    # 2. Dữ liệu
    print("Dữ liệu train:")
    en, vi = load_train()
    print(f"  tổng: {len(en):,} cặp; {cfg['steps']:,} bước × batch {cfg['batch'] * cfg['accum']} "
          f"= {cfg['steps'] * cfg['batch'] * cfg['accum'] / len(en):.2f} epoch")

    def encode(batch):
        src = [(cfg["src_prefix"] + " " + s) if cfg["src_prefix"] else s for s in batch["en"]]
        x = tok(src, max_length=MAX_LEN, truncation=True)
        x["labels"] = tok(text_target=batch["vi"], max_length=MAX_LEN, truncation=True)["input_ids"]
        return x

    train_ds = Dataset.from_dict({"en": en, "vi": vi}).map(encode, batched=True, batch_size=2000, remove_columns=["en", "vi"])
    dev_ds, dev_refs = {}, {}
    for name, (pe, pv) in DEV.items():
        e, v = read_lines(pe), read_lines(pv)
        dev_ds[name] = Dataset.from_dict({"en": e, "vi": v}).map(encode, batched=True, remove_columns=["en", "vi"])
        dev_refs[name] = v

    # 3. Chấm điểm dev trong lúc train (BLEU, chrF++)
    def metrics_for(name):
        def compute(pred):
            ids = np.where(pred.predictions < 0, tok.pad_token_id, pred.predictions)
            hyp = [t.strip() for t in tok.batch_decode(ids, skip_special_tokens=True)]
            return {"bleu": sacrebleu.corpus_bleu(hyp, [dev_refs[name]]).score,
                    "chrf": sacrebleu.corpus_chrf(hyp, [dev_refs[name]], word_order=2).score}
        return compute

    class Trainer(Seq2SeqTrainer):
        def _get_eval_sampler(self, eval_dataset):
            # Chấm theo đúng thứ tự câu. Nếu để mặc định, group_by_length=True làm thư viện xáo thứ tự cả tập dev và
            # điểm dev ra vô nghĩa (~10 chrF++) — lỗi đã gặp, xem BAO_CAO_THUC_NGHIEM.md mục 7.3b.
            return torch.utils.data.SequentialSampler(eval_dataset)

        def evaluate(self, eval_dataset=None, ignore_keys=None, metric_key_prefix="eval", **kw):
            res = {}
            for name, ds in dev_ds.items():
                self.compute_metrics = metrics_for(name)
                res.update(super().evaluate(ds, ignore_keys, f"{metric_key_prefix}_{name}", **kw))
            print(f"  bước {self.state.global_step}: " + ", ".join(
                f"{k[5:]}={v:.2f}" for k, v in res.items() if k.endswith(("bleu", "chrf"))), flush=True)
            return res

    collator = DataCollatorForSeq2Seq(tok, model=model)

    every = max(100, cfg["steps"] // 5)
    args = Seq2SeqTrainingArguments(
        output_dir=str(out / "ckpt"), seed=SEED, max_steps=cfg["steps"], learning_rate=cfg["lr"],
        warmup_steps=min(500, cfg["steps"] // 10), lr_scheduler_type="linear", weight_decay=0.01,
        label_smoothing_factor=0.1, optim=cfg["optim"],
        per_device_train_batch_size=cfg["batch"], gradient_accumulation_steps=cfg["accum"],
        per_device_eval_batch_size=64, bf16=torch.cuda.is_available(), group_by_length=True,
        eval_strategy="steps", eval_steps=every, save_strategy="steps", save_steps=every, save_total_limit=1,
        load_best_model_at_end=True, metric_for_best_model="eval_iwslt_chrf", greater_is_better=True,
        predict_with_generate=True, generation_num_beams=4, generation_max_length=256,
        logging_steps=200, report_to=[], disable_tqdm=True, dataloader_num_workers=0,
    )

    # 4. Train
    trainer = Trainer(model=model, args=args, train_dataset=train_ds, eval_dataset=dev_ds,
                      data_collator=collator, processing_class=tok)
    t0 = time.time()
    trainer.train()
    minutes = (time.time() - t0) / 60

    # 5. Lưu model tốt nhất (theo chrF++ trên IWSLT dev)
    trainer.save_model(str(out / "best"))
    tok.save_pretrained(str(out / "best"))
    info = {"model": a.model, "config": cfg, "train_pairs": len(en), "minutes": round(minutes, 1),
            "best_checkpoint": trainer.state.best_model_checkpoint, "best_iwslt_chrf": trainer.state.best_metric}
    (out / "train_info.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nXong sau {minutes:.0f} phút. Model tốt nhất: {trainer.state.best_model_checkpoint} "
          f"(IWSLT dev chrF++ {trainer.state.best_metric:.2f}) → {out / 'best'}")
    print(f"Chấm trên tập test: training\\.venv\\Scripts\\python test.py mt --model {out / 'best'}"
          + (f' --prefix "{cfg["src_prefix"]}"' if cfg["src_prefix"] else ""))


if __name__ == "__main__":
    main()
