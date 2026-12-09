"""BƯỚC 1 — Chuẩn bị dữ liệu.

Việc đầu tiên khi làm: có những bộ dữ liệu nào, dùng bộ nào cho việc gì, chia train/dev/test ra sao.

    python quy_trinh/01_chuan_bi_du_lieu.py --kiem-tra     # chỉ kiểm tra dữ liệu đã có chưa
    python quy_trinh/01_chuan_bi_du_lieu.py                # tạo mọi tập con và dữ liệu đo (bỏ qua phần đã có)

| bộ dữ liệu | dùng cho | cách lấy |
|---|---|---|
| IWSLT'15 En–Vi | train (133k), dev = tst2012, test = tst2013 | dataset/iwslt15-en-vi |
| PhoMT (VinAI) | train (lấy 500k / 3 triệu), dev (1.500), test | dataset/PhoMT |
| PhoST (VinAI) | đo Pipeline A, C bằng giọng TED thật (dev 31 bài, test 28 bài) | Hugging Face vinai/PhoST (cần đăng nhập, đồng ý điều khoản) |
| FLEURS en_us | test phụ ngoài TED (đã tải, chưa dùng) | Hugging Face google/fleurs |
| ảnh phụ đề tự sinh | đo Pipeline B (chưa có bộ công khai ảnh chữ Anh + bản dịch Việt) | pipeline_b/tools/make_hardsub.py |
"""
import argparse
from _chung import ROOT, PY_APP, PY_TRAIN, tieu_de, chay

KIEM_TRA = {
    "IWSLT'15": ROOT / "dataset/iwslt15-en-vi/clean/train.en",
    "PhoMT": ROOT / "dataset/PhoMT/detokenization/train/train.en",
    "PhoST (âm thanh test)": ROOT / "dataset/PhoST/audio_data/test/wav",
    "PhoST (âm thanh dev)": ROOT / "dataset/PhoST/audio_data/dev/wav",
    "FLEURS en_us": ROOT / "dataset/FLEURS/data/en_us/test.tsv",
    "tập con train/dev (make_subsets)": ROOT / "training/data/phomt_train_500k/en.txt",
    "dữ liệu E2 (bỏ câu trùng)": ROOT / "training/data/e2/iwslt/en.txt",
    "dữ liệu E6 (thêm nhiễu ASR)": ROOT / "training/data/e6_e2/iwslt/en.txt",
    "dữ liệu E9 (ngữ cảnh câu trước)": ROOT / "training/data/e7_e6_e2/iwslt_ctx/en.txt",
    "clip PhoST test (Pipeline A, C)": ROOT / "pipeline_a/samples/phost/test",
    "clip PhoST dev": ROOT / "pipeline_a/samples/phost/dev",
    "ảnh phụ đề test / test_hard (Pipeline B)": ROOT / "pipeline_b/samples/hardsub/test_hard/labels.jsonl",
}


def kiem_tra() -> list[str]:
    thieu = []
    for ten, p in KIEM_TRA.items():
        co = p.exists() and (p.is_file() or any(p.iterdir()))
        print(f"  [{'có' if co else 'THIẾU'}] {ten}: {p.relative_to(ROOT)}")
        if not co:
            thieu.append(ten)
    return thieu


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kiem-tra", action="store_true")
    a = ap.parse_args()
    tieu_de("BƯỚC 1 — Chuẩn bị dữ liệu", "có đủ dữ liệu train/dev/test cho lõi dịch và dữ liệu đo cho từng pipeline")
    thieu = kiem_tra()
    if a.kiem_tra:
        return
    if not (ROOT / "dataset/iwslt15-en-vi").exists() or not (ROOT / "dataset/PhoMT").exists():
        raise SystemExit("Thiếu IWSLT'15 hoặc PhoMT trong dataset/ (tải tay, xem training/README.md).")
    tr = ROOT / "training" / "scripts"
    if "tập con train/dev (make_subsets)" in thieu:
        chay(PY_TRAIN, "make_subsets.py", tr)                    # 500k PhoMT train, 1.500 PhoMT dev (seed 42)
    if "dữ liệu E2 (bỏ câu trùng)" in thieu:
        chay(PY_TRAIN, "prepare_data.py e1 e2 e3", tr)           # e1: thô, e2: bỏ câu trùng dev/test, e3: làm sạch
    if "dữ liệu E6 (thêm nhiễu ASR)" in thieu:
        chay(PY_TRAIN, "prepare_data.py e6 --base e2", tr)       # 30% câu EN viết thường + bỏ dấu câu
    if "dữ liệu E9 (ngữ cảnh câu trước)" in thieu:
        chay(PY_TRAIN, "prepare_data.py e7 --base e6_e2", tr)    # "câu trước ||| câu hiện tại"
    pa = ROOT / "pipeline_a"
    for split in ("dev", "test"):
        if f"clip PhoST {split}" in thieu or not any((pa / "samples/phost" / split).glob("*.wav")):
            if not (ROOT / f"dataset/PhoST/audio_data/{split}/wav").exists():
                print(f"  Chưa có PhoST {split}: đăng nhập Hugging Face rồi tải (xem pipeline_a/tools/fetch_phost.py).")
                continue
            # ghép các câu có nhãn, khoảng lặng > 1,5 s thay bằng 0,8 s im lặng (PhoST chỉ chép lời ~89% thời lượng)
            chay(PY_APP, f"tools/fetch_phost.py --split {split} --talks 0 --minutes 3", pa)
    pb = ROOT / "pipeline_b"
    for split, n, hard in (("dev", 100, ""), ("test", 200, ""), ("dev", 150, "--hard"), ("test", 200, "--hard")):
        name = split + ("_hard" if hard else "")
        if not (pb / "samples/hardsub" / name / "labels.jsonl").exists():
            chay(PY_APP, f"tools/make_hardsub.py --split {split} --n {n} {hard}".strip(), pb)
    print("\nSau khi chuẩn bị:")
    kiem_tra()


if __name__ == "__main__":
    main()
