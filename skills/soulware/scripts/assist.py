"""Local editorial evidence. Raw text stays on this machine."""

import argparse
from collections import Counter
from difflib import SequenceMatcher
import json
import math
from pathlib import Path
import re
import statistics
import sys
import unicodedata
from facts import SIGNALS, written_counts, triage

# NUM is searched with re.I. Keep SI prefixes case-sensitive and retain
# the matched spelling in number_key (mW and MW differ by nine orders).
SI = (
    r"(?-i:(?:[пнмкМГТ]|мк)?(?:Вт|Дж|Гц|Па|В|А|Ом)|"
    r"(?:[pnumkMGTµμ])?(?:W|J|Hz|Pa|V|A|Ω|Wh)|"
    r"(?:[кМмГ]?Вт[·⋅]ч|(?:км|см|мм|м|km|cm|mm|m)[²³])|"
    r"(?:мк|[мнМ])с|[munMµμ]s|мг|mg|мм|mm|мл|mL|ml|°[CFС])\b"
)
CURRENCY = r"(?:(?:рубл(?:ь|я|ей)|руб|доллар(?:а|ов)?|евро|euros?|USD|EUR|RUB|GBP|JPY|CNY)\b|[₽€$£¥])"
PREFIX = r"(?:[₽€$£¥]|(?<!\w)(?:USD|EUR|RUB|GBP|JPY|CNY))"
SCALE = r"(?:тыс|млн|млрд|трлн)"
NUM = (
    rf"(?:(?:<=|>=|!=|[<>≤≥≠≈])[^\S\r\n]*)?(?:[+−-]?{PREFIX}[^\S\r\n]*)?"
    r"[+−-]?\d+(?:[ \u00a0\u202f]\d{3}(?!\d))*(?:[.,]\d+)*(?:[eE][+−-]?\d+)?"
    rf"(?:\s*(?:%|‰|(?:кг|км|kg|km)\b|{SI}|"
    rf"{SCALE}\b(?:\s*{CURRENCY})?|{CURRENCY}))?"
)
PATTERNS = {
    **SIGNALS,
    "numbers": NUM,
    "obligations": (
        r"\b(?:обязан[аоы]?|вправе|должен|должн[аыо]|запрещено|разрешено|"
        r"must|shall|required|permitted|prohibited|mandatory|optional|forbidden|"
        r"doit|doivent|devra|devront|peut|peuvent|autorisé[e]?s?|interdit[e]?s?|"
        r"muss|müssen|darf|dürfen|verpflichtet|verboten|erlaubt|"
        r"debe[n]?|deberá[n]?|puede[n]?|podrá[n]?|prohibid[oa]s?|"
        r"deve|devono|dovrà|può|possono|vietat[oaie]|"
        r"devem|deverá|deverão|pode|podem|proibid[oa]s?)\b|不得|禁止|必须|应当|可以|无须"
    ),
    "written_amounts": r"[零〇一二两三四五六七八九十百千万亿壹贰叁肆伍陆柒捌玖拾佰仟萬億]+(?:元|圆|圓)",
    "citations": r"\[\d+(?:[-–, ]+\d+)*\]",
    "quotes": r'«[^»]+»|“[^”]+”|"[^"]+"|„[^“]+“|「[^」]+」',
    "links": r'https?://[^\s<>"»\)]+|10\.\d{4,9}/[^\s<>"»\)]+',
    "negations": r"\b(?:не|нет|без|нельзя|никогда|not|never|no|without|nicht|kein(?:e|em|en|er|es)?|nie|ohne|pas|sans|jamais|sin|nunca|não|non|senza|nessun[oa]?|sem)\b|没有|并非",
    "qualifiers": r"\b(?:может|могут|примерно|около|предварительно|вероятно|may|might|could|about|estimate[ds]?|environ|puede|etwa|circa)\b",
    "location": r"\b(?:север(?:н\w*|[аеу]|ом)?|юг(?:[аеу]|ом)?|южн\w*|запад(?:н\w*|[аеу]|ом)?|восток(?:[аеу]|ом)?|восточн\w*|north(?:ern)?|south(?:ern)?|east(?:ern)?|west(?:ern)?)\b",
    "time": (
        r"\b(?:до|после|раньше|позже|вчера|завтра|сегодня|before|after|yesterday|tomorrow|today|"
        r"avant|après|hier|demain|antes|después|depois|amanhã|vor|nach|gestern|morgen|prima|dopo|domani|"
        r"понедельник[ау]?|вторник[ау]?|сред[ауые]|четверг[ау]?|пятниц[ауые]|суббот[ауые]|воскресень[еяю]|"
        r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|"
        r"montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|lunes|martes|miércoles|jueves|viernes|"
        r"sábado|domingo|lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica|"
        r"(?:segunda|terça|quarta|quinta|sexta)-feira)\b"
    ),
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
        **rhythm(text, sizes),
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


def rhythm(text, sizes):
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if words(p)]
    return {
        "short_sentences": sum(n <= 6 for n in sizes),
        "long_sentences": sum(n >= 20 for n in sizes),
        "paragraphs": len(paragraphs),
        "median_paragraph_words": statistics.median(
            [len(words(p)) for p in paragraphs] or [0]
        ),
        "parentheses": text.count("("),
        "dashes": len(re.findall(r"(?<!\S)[—–](?=\s)", text)),
        "colons": len(re.findall(r":(?!\d)", text)),
    }


def numeric_text(text):
    for key in ("links", "citations"):
        text = re.sub(PATTERNS[key], " ", text, flags=re.I)
    # Strip an abbreviation dot only before a currency, before splitting clauses.
    return re.sub(rf"(\d\s*{SCALE})\.(?=\s*{CURRENCY})", r"\1 ", text, flags=re.I)


def expand_negatives(text):
    text = re.sub(r"\b(?:cannot|can['’]t)\b", "can not", text, flags=re.I)
    text = re.sub(r"\bwon['’]t\b", "will not", text, flags=re.I)
    return re.sub(r"(?<=[a-z])n['’]t\b", " not", text, flags=re.I)


def anchors(s):
    out = {}
    for key, pattern in PATTERNS.items():
        target = numeric_text(s) if key == "numbers" else s
        if key == "negations":
            target = expand_negatives(s)
        hits = re.findall(pattern, target, re.I)
        if key == "numbers":
            hits = [number_key(x) for x in hits]
        elif key not in {"citations", "quotes", "links"}:
            hits = [x.casefold() for x in hits]
        out[key] = Counter(hits)
    return out


def number_key(value):
    value = value.replace("−", "-").replace("°С", "°C").replace("⋅", "·")
    value = value.replace(">=", "≥").replace("<=", "≤").replace("!=", "≠")
    value = re.sub(r"\s+", "", value)
    if re.fullmatch(r"[+−-]?(?:\$|USD)[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", value, re.I):
        value = value.replace(",", "")
    return value


PARTY = re.compile(
    r"\b(?:buyer|seller|supplier|customer|client|contractor|tenant|landlord|"
    r"покупател[ьяю]|продавец|продавц[ау]|поставщик[ау]?|заказчик[ау]?|"
    r"исполнител[ьяю]|подрядчик[ау]?)\b|买方|卖方|甲方|乙方", re.I
)


def party_order(text):
    """Word order is a review cue, not a grammatical assignment of roles."""
    pairs = Counter()
    for clause in re.split(r"[.!?;。！？；\n]", text):
        parties = PARTY.findall(clause.casefold())
        if len(set(parties)) > 1:
            pairs[" → ".join(parties)] += 1
    return pairs


def reversed_names(a, b):
    """Only flag reversed capitalized pairs with the same intervening action."""
    def pairs(text):
        found = {}
        for clause in re.split(r"[.!?;\n]", text):
            tokens = re.findall(r"[^\W\d_]+", clause)
            caps = [i for i, t in enumerate(tokens) if len(t) >= 3 and t.istitle()]
            for i, j in zip(caps, caps[1:]):
                if 2 <= j - i <= 7:
                    def stem(t):
                        return re.sub(r"(?<=[а-яё])(?:ой|ом|ей|ем|[ауыиеяю])$", "", t.casefold())
                    x, y = stem(tokens[i]), stem(tokens[j])
                    verb = " ".join(tokens[i+1:j]).casefold()
                    if x != y and not set(verb.split()) <= set("et de da di and und и с e y or ou oder или".split()):
                        found[x, verb, y] = " ".join(tokens[i:j+1])
        return found

    left, right = pairs(a), pairs(b)
    return [(left[x, verb, y], right[y, verb, x])
            for x, verb, y in left if (x, verb, y) not in right
            and (y, verb, x) in right and (y, verb, x) not in left]


# Compare local wording only for unchanged quantities. This is a review
# hint; it cannot resolve pronouns, infer subjects or prove a contradiction.
def contexts(text):
    text = numeric_text(text)
    result = Counter()
    for clause in re.split(r"[;!?]|[.,](?!\d)|\s+(?:а|но|but)\s+", text, flags=re.I):
        hits = list(re.finditer(NUM, clause, re.I))
        for i, hit in enumerate(hits):
            start = hits[i-1].end() if i else 0
            end = hits[i+1].start() if i+1 < len(hits) else len(clause)
            prefix = words(clause[start:hit.start()])
            before = prefix if len(prefix) <= 7 else prefix[:3] + ["…"] + prefix[-4:]
            after = words(clause[hit.end():end])[:3]
            key = number_key(hit.group())
            result[key, " ".join(before + ["[" + key + "]"] + after)] += 1
    return result


def negation_contexts(text):
    """Track local wording, preserving multiplicity but ignoring clause order."""
    result = Counter()
    for clause in re.split(r"[;!?。！？]|[.,](?!\d)", expand_negatives(text)):
        tokens = re.findall(r"没有|并非|[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+",
                            unicodedata.normalize("NFC", clause).casefold())
        for i, token in enumerate(tokens):
            if re.fullmatch(PATTERNS["negations"], token):
                context = tokens[max(0, i-4):i] + [f"[{token}]"] + tokens[i+1:i+5]
                result[" ".join(context)] += 1
    return result


def delta(a, b):
    a, b = unicodedata.normalize("NFC", a), unicodedata.normalize("NFC", b)
    if a == b:
        return {}
    left, right = anchors(a), anchors(b)
    counts_a, counts_b = written_counts(a), written_counts(b)
    if counts_a - counts_b and counts_b - counts_a:
        left["written_counts"], right["written_counts"] = counts_a, counts_b
    if PARTY.search(a) or PARTY.search(b):
        left["party_order"] = party_order(a)
        right["party_order"] = party_order(b)
    if left["negations"] and left["negations"] == right["negations"]:
        left["negation_context"] = negation_contexts(a)
        right["negation_context"] = negation_contexts(b)
    changes = {
        k: {
            "removed": list((left[k] - right[k]).elements()),
            "added": list((right[k] - left[k]).elements()),
        }
        for k in left
        if left[k] != right[k]
    }
    if "party_order" not in changes and (swaps := reversed_names(a, b)):
        changes["name_order"] = {"removed": [x for x, _ in swaps], "added": [y for _, y in swaps]}
    if left["numbers"] & right["numbers"]:
        old, new = contexts(a), contexts(b)
        removed, added = old - new, new - old
        shared = {k for k, _ in removed} & {k for k, _ in added}
        if shared:
            changes["number_context"] = {
                name: [s for k, s in items.elements() if k in shared]
                for name, items in (("removed", removed), ("added", added))
            }
    return changes


def sections(text):
    """Index ATX sections by heading path, keeping duplicate paths visible."""
    index = {}
    stack = []
    fence = None
    for n, line in enumerate(text.splitlines(), 1):
        marker = re.match(r"^ {0,3}(\x60{3,}|~{3,})(.*)$", line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            continue
        if marker:
            fence = marker[1]
            continue
        heading = re.match(r"^ {0,3}(#{1,6})[ \t]+(.+)$", line)
        if heading:
            level = len(heading[1])
            title = re.sub(r"\s+#+$", "", heading[2].strip())
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            key = tuple(title for _, title in stack)
            index.setdefault(key, []).append((n, []))
        elif stack and line.strip():
            index[key][-1][1].append(line.strip())
    return index


def section_changes(a, b):
    left, right = sections(a), sections(b)
    for key in dict.fromkeys((*left, *right)):
        old, new = left.get(key, []), right.get(key, [])
        row = dict(path=list(key), original_headings=[n for n, _ in old],
                   revised_headings=[n for n, _ in new])
        if max(len(old), len(new)) > 1:
            if old != new:
                yield dict(row, status="ambiguous")
            continue
        before = "\n".join(old[0][1]) if old else ""
        after = "\n".join(new[0][1]) if new else ""
        if old and new and before == after:
            continue
        status = "added" if not old else "removed" if not new else "edited"
        yield dict(row, status=status, changes=delta(before, after))


def changed_blocks(a, b):
    left, right = lines(a), lines(b)
    matcher = SequenceMatcher(None, [s for _, s in left], [s for _, s in right])
    for tag, i, j, k, m in matcher.get_opcodes():
        if tag == "equal":
            continue
        old, new = left[i:j], right[k:m]
        yield {
            "type": tag,
            "original_lines": [n for n, _ in old],
            "revised_lines": [n for n, _ in new],
            "changes": delta(" ".join(s for _, s in old), " ".join(s for _, s in new)),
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
                & (set(SIGNALS) | {
                    "written_counts",
                    "numbers",
                    "number_context",
                    "obligations",
                    "written_amounts",
                    "party_order",
                    "name_order",
                    "location",
                    "time",
                    "negations",
                    "negation_context",
                    "qualifiers",
                    "direction",
                })
            )
            candidates.append(
                {
                    "source_line": b[j][0],
                    "similarity": round(score, 4),
                    "review": differences,
                    "verify_facts": critical,
                    "triage": triage(differences),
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
                    fields = set(result[0])
                    if not isinstance(sample, dict) or set(sample) not in (
                        fields, fields - rhythm("", []).keys()
                    ):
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
                    "reference_per_100_sentences": {
                        key: round(statistics.median(rates), 2)
                        for key in ("short_sentences", "long_sentences", "questions",
                                    "exclamations", "parentheses", "dashes", "colons")
                        if (rates := [100 * x[key] / x["sentences"] for x in previous
                                      if key in x and x["sentences"]])
                    },
                    "samples": result,
                    "median_difference": [x["median_words"] - typical for x in result],
                }
    elif args.task == "check":
        a, b = read(args.original), read(args.revised)
        result = {
            "changes": delta(a, b),
            "same_line_count": len(lines(a)) == len(lines(b)),
            "changed_blocks": list(changed_blocks(a, b)),
            "section_changes": list(section_changes(a, b)),
        }
        result["triage"] = triage(result["changes"])
        for item in result["changed_blocks"] + result["section_changes"]:
            if "changes" in item:
                item["triage"] = triage(item["changes"])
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
