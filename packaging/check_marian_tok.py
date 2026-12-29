"""Kiểm tra bộ tách từ gọn (engine/marian_tok.py) cho kết quả GIỐNG HỆT transformers.MarianTokenizer.

  python packaging/check_marian_tok.py [số câu, mặc định: cả IWSLT dev + test]

So ba thứ trên từng câu: token câu nguồn (đúng cách translate.py tạo, có ">>vie<< " và chuẩn hoá câu), token đích (text_target,
dùng cho phần đã khoá của bản tạm), và câu giải mã từ chính đầu ra của Marian E7 (CTranslate2, beam 1). Lệch một câu là báo.
"""
import sys
from pathlib import Path

import ctranslate2
from transformers import AutoTokenizer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline_a"))
from engine.marian_tok import MarianTokenizerLite   # noqa: E402
from engine.translate import prepare                 # noqa: E402

MT = ROOT / "pipeline_a" / "models" / "opus-mt-en-vi-ft-ct2"
D = ROOT / "dataset" / "iwslt15-en-vi" / "raw"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    hf, lite = AutoTokenizer.from_pretrained(str(MT)), MarianTokenizerLite(MT)
    en = (D / "tst2012.en").read_text(encoding="utf-8").splitlines() + (D / "tst2013.en").read_text(encoding="utf-8").splitlines()
    vi = (D / "tst2012.vi").read_text(encoding="utf-8").splitlines() + (D / "tst2013.vi").read_text(encoding="utf-8").splitlines()
    n = int(sys.argv[1]) if len(sys.argv) > 1 else len(en)
    en, vi = en[:n], vi[:n]
    # thêm vài câu khó: chữ hoa toàn bộ, ký tự lạ, số, emoji, chuỗi rỗng sau mã ngôn ngữ
    extra = ["HELLO WORLD, THIS IS A TEST", "naïve café — “quotes” … 3.14% ¥100", "😀 emoji test", "", "I'm   spaced   out"]
    ct2 = ctranslate2.Translator(str(MT), device="cpu", compute_type="int8")
    bad = 0
    srcs = []
    for s in en + extra:
        t = ">>vie<< " + prepare(s)
        a = hf.convert_ids_to_tokens(hf.encode(t))
        b = lite.convert_ids_to_tokens(lite.encode(t))
        if a != b:
            bad += 1
            print("NGUON lech:", s[:80], a[:8], b[:8])
        srcs.append(a)
    for s in vi + ["Xin chào", "ĐÈN ĐỎ", ""]:
        if hf(text_target=s).input_ids != lite(text_target=s).input_ids:
            bad += 1
            print("DICH lech:", s[:80])
    outs = ct2.translate_batch(srcs, beam_size=1, max_decoding_length=256, max_batch_size=64)
    for o in outs:
        toks = o.hypotheses[0]
        a = hf.decode(hf.convert_tokens_to_ids(toks), skip_special_tokens=True).strip()
        b = lite.decode(lite.convert_tokens_to_ids(toks), skip_special_tokens=True).strip()
        if a != b:
            bad += 1
            print("GIAI MA lech:", a[:80], "|", b[:80])
    print(f"đã so {len(srcs)} câu nguồn, {len(vi) + 3} câu đích, {len(outs)} câu giải mã: {bad} chỗ lệch")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
