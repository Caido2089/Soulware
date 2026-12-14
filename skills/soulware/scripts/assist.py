"""Local editorial evidence. Raw text stays on this machine."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import statistics
import sys
import unicodedata

NUM = r"[+−-]?\d+(?:[ \u00a0\u202f]\d{3}\b)*(?:[.,]\d+)*(?:\s*(?:%|‰|кг|км|kg|km|(?:млн|млрд)(?:\s*(?:руб\.?|рублей|евро|долларов|USD|EUR|RUB|₽|€|\$))?|°C|рубл(?:ь|я|ей)|доллар(?:а|ов)?|евро|руб\.|USD|EUR|RUB|₽|€|\$))?"
PATTERNS = {
    "numbers": NUM,
    "citations": r"\[\d+(?:[-–, ]+\d+)*\]",
    "quotes": r'«[^»]+»|“[^”]+”|"[^"]+"|„[^“]+“|「[^」]+」',
    "links": r'https?://[^\s<>"»\)]+|10\.\d{4,9}/[^\s<>"»\)]+',
    "negations": r"\b(?:не|нет|без|нельзя|никогда|not|never|no|without|nicht|kein|pas|sans|sin|não|non)\b|没有|并非",
    "qualifiers": r"\b(?:может|могут|примерно|около|предварительно|вероятно|may|might|could|about|estimate[ds]?|environ|puede|etwa|circa)\b",
    "location": r"\b(?:север(?:н\w*|[аеу]|ом)?|юг(?:[аеу]|ом)?|южн\w*|запад(?:н\w*|[аеу]|ом)?|восток(?:[аеу]|ом)?|восточн\w*|north(?:ern)?|south(?:ern)?|east(?:ern)?|west(?:ern)?)\b",
    "time": r"\b(?:до|после|раньше|позже|вчера|завтра|сегодня|before|after|yesterday|tomorrow|today)\b",
    "direction": r"\b(?:рост|вырос\w*|сниз\w*|упал\w*|увелич\w*|сократ\w*|rose|fell|increas\w*|decreas\w*)\b",
}
LANG = dict(
    ru="russian",
    en="english",
    de="german",
    fr="french",
    es="spanish",
    pt="portuguese",
    it="italian",
)


def read(path):
    return Path(path).read_text(encoding="utf-8-sig")


def words(s):
    return re.findall(
        r"[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+",
        unicodedata.normalize("NFC", s).casefold(),
    )


def profile(text):
    sizes = [
        len(words(x))
        for x in re.split(r"[.!?]+(?=\s|$)|[。？！]+|\n+", text)
        if words(x)
    ]
    return dict(
        words=len(words(text)),
        sentences=len(sizes),
        median_words=statistics.median(sizes) if sizes else None,
        nonempty_lines=len(lines(text)),
        questions=len(re.findall("[?？]", text)),
        exclamations=len(re.findall("[!！]", text)),
        address=Counter(
            x
            for x in words(text)
            if x
            in {
                "ты",
                "вы",
                "я",
                "мы",
                "i",
                "we",
                "you",
                "nous",
                "vous",
                "du",
                "sie",
                "tú",
                "usted",
            }
        ),
        limited_sample=len(sizes) < 5,
    )


def anchors(s):
    out = {}
    for key, pattern in PATTERNS.items():
        target = s
        if key == "numbers":
            for item in ("links", "citations"):
                target = re.sub(PATTERNS[item], " ", target, flags=re.I)
        hits = re.findall(pattern, target, re.I)
        if key == "numbers":
            hits = [re.sub(r"\s+", "", x.replace("−", "-")) for x in hits]
        out[key] = Counter(hits)
    return out


def delta(a, b):
    left, right = anchors(a), anchors(b)
    return {
        k: {
            "removed": list((left[k] - right[k]).elements()),
            "added": list((right[k] - left[k]).elements()),
        }
        for k in left
        if left[k] != right[k]
    }


def lines(text):
    return [(i, s.strip()) for i, s in enumerate(text.splitlines(), 1) if s.strip()]


def evidence(draft, source, stem=None, model=None):
    a, b = lines(draft), lines(source)
    if not a or not b:
        return []
    texts = [s for _, s in a + b]
    if model == "minilm":
        from editor import encode

        vectors = encode(texts)

        def sim(i, j):
            return float(vectors[i] @ vectors[j])
    elif model:
        from sentence_transformers import SentenceTransformer

        encoder = SentenceTransformer(
            str(Path(model).resolve(strict=True)),
            local_files_only=True,
            trust_remote_code=False,
        )
        vectors = encoder.encode(texts, normalize_embeddings=True)

        def sim(i, j):
            return float(vectors[i] @ vectors[j])
    else:
        sets = [set(stem.stemWords(words(t)) if stem else words(t)) for t in texts]
        df = Counter(w for row in sets for w in row)
        weights = {w: 1 + math.log((len(sets) + 1) / (n + 1)) for w, n in df.items()}
        norms = [math.sqrt(sum(weights[w] ** 2 for w in row)) or 1 for row in sets]

        def sim(i, j):
            return sum(weights[w] ** 2 for w in sets[i] & sets[j]) / (
                norms[i] * norms[j]
            )

    results = []
    # Penalize source vectors that match many queries equally well.
    # Keep raw cosine in output. Never treat a ranking score as factual support.
    margin = bool(model and min(len(a), len(b)) >= 20 and len(a) * len(b) <= 8000000)
    if margin:
        import numpy as np

        matrix = vectors[: len(a)] @ vectors[len(a) :].T
        penalty = np.partition(matrix, -4, axis=0)[-4:].mean(axis=0) * 0.5
    for i, (n, text) in enumerate(a):
        if margin:
            top = [
                (float(matrix[i, j]), int(j))
                for j in np.argsort(penalty - matrix[i], kind="stable")[:3]
            ]
        else:
            top = sorted(
                ((sim(i, len(a) + j), j) for j in range(len(b))), reverse=True
            )[:3]
        candidates = []
        for score, j in top:
            if score <= 0:
                continue
            differences = delta(b[j][1], text)
            critical = sorted(
                set(differences)
                & {
                    "numbers",
                    "location",
                    "time",
                    "negations",
                    "qualifiers",
                    "direction",
                }
            )
            candidates.append(
                {
                    "source_line": b[j][0],
                    "similarity": round(score, 4),
                    "review": differences,
                    "verify_facts": critical,
                    "status": "check_differences" if critical else "candidate_only",
                }
            )
        results.append(
            {"draft_line": n, "candidates": candidates, "margin_ranking": margin}
        )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="task", required=True)
    p = sub.add_parser("profile")
    p.add_argument("samples", nargs="+")
    p.add_argument("--save", type=Path)
    p.add_argument("--base", type=Path)
    p = sub.add_parser("check")
    p.add_argument("original")
    p.add_argument("revised")
    p = sub.add_parser("evidence")
    p.add_argument("draft")
    p.add_argument("source")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--minilm", action="store_true")
    g.add_argument("--lang", choices=LANG)
    g.add_argument("--model", type=Path)
    args = parser.parse_args()
    if args.task == "profile":
        result = [profile(read(p)) for p in args.samples]
        if args.base or args.save:
            previous = []
            if args.base:
                base = json.loads(read(args.base))
                if not isinstance(base, dict) or base.get("type") != "soulware-style":
                    parser.error("Expected a Soulware profile")
                previous = base["samples"]
                if not isinstance(previous, list) or not previous:
                    parser.error("Missing samples")
                for sample in previous:
                    if not isinstance(sample, dict) or set(sample) != set(result[0]):
                        parser.error("Invalid sample")
                    if not all(
                        type(v) in (int, float, bool) and math.isfinite(v) and v >= 0
                        for k, v in sample.items()
                        if k != "address"
                    ):
                        parser.error("Invalid measurement")
                    address = sample["address"]
                    if not isinstance(address, dict) or not all(
                        k in profile(k)["address"]
                        and len(words(k)) == 1
                        and type(v) is int
                        and v >= 0
                        for k, v in address.items()
                    ):
                        parser.error("Invalid address counts")
            if any(not x["sentences"] for x in result):
                parser.error("Empty sample")
            if args.save:
                with args.save.open("x", encoding="utf8") as f:
                    json.dump(
                        {"type": "soulware-style", "samples": previous + result},
                        f,
                        ensure_ascii=False,
                    )
            if previous:
                typical = statistics.median(x["median_words"] for x in previous)
                result = {
                    "reference_median": typical,
                    "samples": result,
                    "median_difference": [x["median_words"] - typical for x in result],
                }
    elif args.task == "check":
        a, b = read(args.original), read(args.revised)
        result = {
            "changes": delta(a, b),
            "same_line_count": len(lines(a)) == len(lines(b)),
        }
        if result["same_line_count"]:
            result["line_changes"] = [
                {"original_line": i, "revised_line": j, "changes": changes}
                for (i, x), (j, y) in zip(lines(a), lines(b))
                if (changes := delta(x, y))
            ]
    else:
        stem = None
        if args.lang:
            import snowballstemmer

            stem = snowballstemmer.stemmer(LANG[args.lang])
        if args.minilm:
            args.model = "minilm"
        result = {
            "method": "embeddings" if args.model else ("stems" if stem else "lexical"),
            "rows": evidence(read(args.draft), read(args.source), stem, args.model),
        }
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ImportError, ValueError, KeyError) as error:
        sys.exit(str(error))
