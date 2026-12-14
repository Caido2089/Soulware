"""Relative style signals, never authorship verdicts."""

import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "watermarks"))
from score_stylometry import score_text_stylometry  # noqa: E402

# 659 consecutive blocks (>=180 words, no crossing document boundaries)
# from UD Russian SynTagRus r2.15 test. Round to avoid floating point ties.
REFERENCE = {0.0325: 349, 0.1225: 152, 0.235: 127, 0.37: 29, 0.4375: 2}


def signal(text):
    letters = sum(x.isalpha() for x in text)
    if not letters or len(re.findall("[А-Яа-яЁё]", text)) / letters < 0.75:
        return {"status": "outside_russian_reference"}
    r = score_text_stylometry(text)
    if r.status != "ok" or r.score is None:
        return {"status": r.status}
    score = round(r.score, 6)
    tail = sum(n for x, n in REFERENCE.items() if x >= score) / sum(REFERENCE.values())
    return {
        "status": "review_style" if tail <= 0.05 else "no_outlier",
        "reference_upper_tail": round(tail, 4),
        "raw_style_score": score,
        "words": r.word_count,
        "reference_blocks": sum(REFERENCE.values()),
        "length_warning": not 120 <= r.word_count <= 300,
        "note": "Сигнал для редактора. Не устанавливает авторство.",
    }


if __name__ == "__main__":
    print(
        json.dumps(signal(Path(sys.argv[1]).read_text("utf-8-sig")), ensure_ascii=False)
    )
