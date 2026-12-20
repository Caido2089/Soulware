import json
import re
import sys
import unicodedata
from pathlib import Path
from collections import defaultdict

HAN = re.compile(r"[\u3400-\u9fff]")


def tokens(path):
    words, lines = [], []
    for n, line in enumerate(
        Path(path).read_text(encoding="utf-8-sig").splitlines(), 1
    ):
        line = (
            unicodedata.normalize("NFC", line)
            .casefold()
            .replace("ё", "е")
            .replace("−", "-")
        )
        line = re.sub(r"([+-])\s+(?=\d)", r"\1", line)
        line = re.sub(r"(?<=\d)\s+%", "%", line)
        line = HAN.sub(r" \g<0> ", line)
        line = re.sub(r"([₽€$£¥])\s+(?=[+-]?\d)", r"\1", line)
        line = re.sub(r"(?<=\d)\s+(?=[₽€$£¥](?!\d))", "", line)
        for w in re.findall(r"[₽€$£¥]?[+-]?\d+(?:[.,]\d+)*[%₽€$£¥]?(?!\w)|\w+|[₽€$£¥]", line):
            words.append(w)
            lines.append(n)
    return words, lines


def matches(draft, source, k=7):
    a, la = draft
    b, lb = source
    index = defaultdict(list)
    for j in range(len(b) - k + 1):
        index[tuple(b[j : j + k])].append(j)
    for i in range(len(a) - k + 1):
        for j in index.get(tuple(a[i : i + k]), ()):
            if i and j and a[i - 1] == b[j - 1]:
                continue
            n = k
            while i + n < len(a) and j + n < len(b) and a[i + n] == b[j + n]:
                n += 1
            yield dict(
                draft_lines=[la[i], la[i + n - 1]],
                source_lines=[lb[j], lb[j + n - 1]],
                words=n,
                unit="tokens" if any(HAN.fullmatch(t) for t in a[i:i+n]) else "words",
                start=" ".join(a[i : i + k]),
            )


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("compare.py draft.txt source.txt [source2.txt ...]")
    draft = tokens(sys.argv[1])
    for path in sys.argv[2:]:
        if Path(path).samefile(sys.argv[1]):
            sys.exit("Source and draft must be different files")
        print(
            json.dumps(
                dict(source=path, matches=list(matches(draft, tokens(path)))),
                ensure_ascii=False,
            )
        )
