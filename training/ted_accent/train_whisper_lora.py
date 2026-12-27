"""Hướng B: thích nghi Whisper cho giọng không chuẩn bằng LoRA, trên bộ TED theo giọng (phần train của split.json).

  python train_whisper_lora.py --id B1 --base openai/whisper-base.en

Dữ liệu: mỗi câu là đoạn âm thanh [start - 0,2 s, end + 0,2 s] và câu EN của phụ đề người làm (bỏ chú thích kiểu "(Laughter)").
Cân bằng: mỗi giọng lấy tối đa --cap-min phút lời nói (mặc định = giọng nhiều nhất ngoài Mỹ), để giọng Mỹ (272 phút train)
không lấn át; phần Mỹ được lấy cũng đóng vai trò giọng chuẩn để model không quên.
LoRA (peft) gắn vào q_proj, v_proj của mọi lớp attention; model gốc đứng yên. Train xong gộp LoRA vào trọng số (merge_and_unload)
nên model ra có đúng cấu trúc và cỡ như model gốc, chuyển được sang CTranslate2 cho faster-whisper như app đang dùng.
--speed: tăng cường đổi tốc độ (B2), chọn ngẫu nhiên hệ số trong khoảng cho mỗi câu mỗi lần lấy mẫu.
"""
import argparse
import json
import random
import re
import subprocess
import sys
import time
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from peft import LoraConfig, get_peft_model
from transformers import (Seq2SeqTrainer, Seq2SeqTrainingArguments, WhisperForConditionalGeneration,
                          WhisperProcessor)

ROOT = Path(__file__).resolve().parents[2]
DS = ROOT / "dataset" / "ted_accent"
RUNS = ROOT / "training" / "runs"
DP = ROOT / "dataset" / "ted_accent_whisper_label"
SR, PAD, SEED = 16000, 0.2, 42


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", s)).strip()


GAP = 0.6       # B5: khoảng lặng tối thiểu giữa hai câu để được cắt ở đó
MAX_WIN = 25.0


def windows(segs: list[dict]) -> list[list[int]]:
    """B5: gộp các câu nói liền nhau thành đoạn, chỉ cắt ở chỗ người nói ngừng (khoảng lặng >= GAP), để trong đoạn train không
    có mẩu lời nào thiếu nhãn (nguyên nhân B1–B4 lặp chữ ở mép đoạn)."""
    out, cur = [], []
    for k, s in enumerate(segs):
        if cur and (s["start"] - segs[cur[-1]]["end"] >= GAP or s["end"] - segs[cur[0]]["start"] > MAX_WIN):
            out.append(cur)
            cur = []
        cur.append(k)
    if cur:
        out.append(cur)
    return out


def load_part(ids: list[str], index: dict, cap_min: float | None, bad: set | None = None,
              clean_edges: bool = False) -> list[dict]:
    rng = random.Random(SEED)
    by_acc: dict[str, list[dict]] = {}
    for tid in ids:
        with wave.open(str(index[tid].get("_root", DS) / tid / "audio.wav")) as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        segs = [json.loads(ln) for ln in (index[tid].get("_root", DS) / tid / "segments.jsonl").read_text(encoding="utf-8").splitlines()]
        groups = windows(segs) if clean_edges else [[k] for k in range(len(segs))]
        for g in groups:
            if bad and any((tid, k) in bad for k in g):
                continue
            s0, s1 = segs[g[0]], segs[g[-1]]
            text = clean(" ".join(segs[k]["en"] for k in g))
            dur = s1["end"] - s0["start"]
            if text and 0.5 <= dur <= 29:
                if clean_edges:          # đệm bằng một nửa khoảng lặng hai bên (tối đa 0,4 s), không lấn sang lời câu khác
                    before = s0["start"] - (segs[g[0] - 1]["end"] if g[0] > 0 else 0.0)
                    after = (segs[g[-1] + 1]["start"] if g[-1] + 1 < len(segs) else s1["end"] + 1) - s1["end"]
                    lo, hi = s0["start"] - min(0.4, before / 2), s1["end"] + min(0.4, after / 2)
                else:
                    lo, hi = s0["start"] - PAD, s1["end"] + PAD
                a = audio[int(max(0, lo) * SR): int(hi * SR)].copy()
                by_acc.setdefault(index[tid]["accent"], []).append({"audio": a, "text": text, "dur": dur})
    out = []
    for acc, items in sorted(by_acc.items()):
        rng.shuffle(items)
        took, mins = [], 0.0
        for it in items:
            if cap_min is not None and mins >= cap_min:
                break
            took.append(it)
            mins += it["dur"] / 60
        print(f"  {acc:12} {len(took):4} câu, {mins:5.1f} phút", flush=True)
        out += took
    return out


class Data(torch.utils.data.Dataset):
    def __init__(self, items, speed=None):
        self.items, self.speed = items, speed

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        it = self.items[i]
        a = it["audio"]
        if self.speed:
            f = random.uniform(*self.speed)          # đổi tốc độ bằng nội suy lại (đổi cả cao độ, như "speed perturbation" của Kaldi)
            n = int(len(a) / f)
            a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)
        return {"audio": a, "text": it["text"]}


@dataclass
class Collator:
    proc: WhisperProcessor

    def __call__(self, batch):
        feats = self.proc.feature_extractor([b["audio"] for b in batch], sampling_rate=SR, return_tensors="pt").input_features
        lab = self.proc.tokenizer([b["text"] for b in batch], return_tensors="pt", padding=True)
        labels = lab.input_ids.masked_fill(lab.attention_mask.eq(0), -100)
        if (labels[:, 0] == self.proc.tokenizer.convert_tokens_to_ids("<|startoftranscript|>")).all():
            labels = labels[:, 1:]                   # model tự thêm token đầu khi dịch chuyển nhãn
        return {"input_features": feats, "labels": labels}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--base", default="openai/whisper-base.en")
    ap.add_argument("--cap-min", type=float, default=0, help="phút tối đa mỗi giọng; 0 = mức giọng nhiều nhất ngoài Mỹ")
    ap.add_argument("--epochs", type=float, default=3)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--speed", type=float, nargs=2, default=None, help="vd. 1.1 1.4: tăng cường nói nhanh")
    ap.add_argument("--eval-steps", type=int, default=0, help="chấm dev mỗi N bước (0 = mỗi epoch)")
    ap.add_argument("--max-wer", type=float, default=0, help="B3: bỏ câu train có WER(Whisper small.en, phụ đề) lớn hơn ngưỡng")
    ap.add_argument("--with-pseudo", action="store_true", help="thêm phần train nhãn Whisper (dataset/ted_accent_whisper_label)")
    ap.add_argument("--clean-edges", action="store_true", help="B5: chỉ cắt đoạn train ở khoảng lặng >= 0,6 s, gộp câu nói liền")
    ap.add_argument("--lora-part", choices=["all", "encoder"], default="all",
                    help="B4: chỉ gắn LoRA vào encoder (phần nghe), giữ nguyên decoder (phần sinh chữ, nơi quyết định khi nào dừng)")
    a = ap.parse_args()
    random.seed(SEED); torch.manual_seed(SEED)
    sp = json.loads((DS / "split.json").read_text(encoding="utf-8"))
    index = {t["id"]: t for t in json.loads((DS / "index.json").read_text(encoding="utf-8"))}
    if a.with_pseudo and (DP / "index.json").exists():   # nhãn Whisper (thư mục riêng), chỉ dùng để train
        index.update({t["id"]: dict(t, _root=DP) for t in json.loads((DP / "index.json").read_text(encoding="utf-8"))})
    cap = a.cap_min or max(v["train_phut"] for k, v in sp["summary"].items() if k != "us")
    print(f"giới hạn mỗi giọng: {cap} phút", flush=True)
    bad = None
    if a.max_wer:
        scores = [json.loads(x) for x in (DS / "label_scores.jsonl").read_text(encoding="utf-8").splitlines()]
        bad = {(r["id"], r["k"]) for r in scores if r["wer"] > a.max_wer}
        print(f"bỏ {len(bad)}/{len(scores)} câu train có WER > {a.max_wer}", flush=True)
    train_ids = sp["split"]["train"] + (sp["split"].get("train_pseudo", []) if a.with_pseudo else [])
    train = load_part(train_ids, index, cap, bad, a.clean_edges)
    dev = load_part(sp["split"]["dev"], index, None)
    out = RUNS / a.id
    proc = WhisperProcessor.from_pretrained(a.base)
    model = WhisperForConditionalGeneration.from_pretrained(a.base)
    model.config.forced_decoder_ids = None
    targets = ["q_proj", "v_proj"] if a.lora_part == "all" else r".*encoder\.layers\.\d+\.self_attn\.(q_proj|v_proj)"
    model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, target_modules=targets))
    model.print_trainable_parameters()
    args = Seq2SeqTrainingArguments(
        output_dir=str(out / "ckpt"), per_device_train_batch_size=a.batch, per_device_eval_batch_size=a.batch,
        learning_rate=a.lr, warmup_steps=50, num_train_epochs=a.epochs, fp16=True,
        eval_strategy="steps" if a.eval_steps else "epoch", save_strategy="steps" if a.eval_steps else "epoch",
        eval_steps=a.eval_steps or None, save_steps=a.eval_steps or None,
        save_total_limit=1, load_best_model_at_end=True, metric_for_best_model="eval_loss",
        logging_steps=25, report_to=[], remove_unused_columns=False, label_names=["labels"], seed=SEED,
        dataloader_num_workers=0)
    t0 = time.time()
    tr = Seq2SeqTrainer(model=model, args=args, train_dataset=Data(train, a.speed), eval_dataset=Data(dev),
                        data_collator=Collator(proc))
    tr.train()
    merged = model.merge_and_unload()
    merged.save_pretrained(out / "merged")
    proc.save_pretrained(out / "merged")
    meta = {"id": a.id, "base": a.base, "cap_min": cap, "train_sentences": len(train), "dev_sentences": len(dev),
            "epochs": a.epochs, "lr": a.lr, "rank": a.rank, "speed": a.speed, "minutes": round((time.time() - t0) / 60, 1),
            "log": tr.state.log_history}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    # chuyển sang CTranslate2 INT8 như các model Whisper của app
    subprocess.run(["ct2-transformers-converter", "--model", str(out / "merged"), "--output_dir", str(out / "ct2"),
                    "--quantization", "int8", "--copy_files", "tokenizer.json", "preprocessor_config.json", "--force"],
                   check=True)
    print("XONG", out / "ct2", flush=True)


if __name__ == "__main__":
    main()
