"""Offline Russian checks. UTF-16 offsets are used by the LanguageTool CLI."""

import bisect
from functools import lru_cache
import json
from pathlib import Path
import re
import subprocess
import tempfile

CACHE = Path.home() / ".cache" / "soulware"
SYNTAX = "slovnet_syntax_news_v1.tar"
VECTORS = "navec_news_v1_1B_250K_300d_100q.tar"
JAR = CACHE / "LanguageTool-6.5" / "languagetool-commandline.jar"
SUBJECTS = {"он": "masc", "она": "femn", "оно": "neut", "они": "plur"}


@lru_cache(maxsize=1)
def parser():
    from navec import Navec
    from slovnet import Syntax

    import hashlib
    from russian_assets import ASSETS

    for name in (SYNTAX, VECTORS):
        with (CACHE / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != ASSETS[name][1]:
                raise ValueError("Unexpected syntax model hash: " + name)
    syntax = Syntax.load(str(CACHE / SYNTAX))
    syntax.navec(Navec.load(str(CACHE / VECTORS)))
    return syntax


def agreement(text, *, syntax=False):
    import pymorphy3

    morph = pymorphy3.MorphAnalyzer()

    @lru_cache(maxsize=16384)
    def tags(word):
        return [v.tag for v in morph.parse(word) if v.is_known]

    seen = set()
    out = []

    def check(number, sub, verb, fragment, parsed):
        if (number, fragment) in seen:
            return
        forms = tags(verb.lower())
        past = [v for v in forms if v.POS == "VERB" and v.tense == "past"]
        if not past or any(v.POS not in ("VERB", "PRTS") for v in forms) and not parsed:
            return
        if any(str(v.gender or v.number) == SUBJECTS[sub.lower()] for v in past):
            return
        seen.add((number, fragment))
        out.append([number, fragment, "Проверь согласование подлежащего со сказуемым."])

    batches = []
    for number, line in enumerate(text.splitlines(), 1):
        for m in re.finditer(
            r"\b(он|она|оно|они)[ \t]+(?:не[ \t]+)?([а-яё]+)\b", line, re.I
        ):
            check(number, m[1], m[2], m[0], False)
        for m in re.finditer(
            r"\b(согласно|вопреки|благодаря)[ \t]+([а-яё]+)\b", line, re.I
        ):
            forms = tags(m[2].lower())
            if m[1].lower() == "благодаря" and any(v.case == "accs" for v in forms):
                continue
            if forms and all(
                v.POS == "NOUN" and str(v.case) not in ("datv", "None") for v in forms
            ):
                out.append(
                    [
                        number,
                        m[0],
                        "Проверь управление. Предлог обычно требует дательного падежа.",
                    ]
                )
        if syntax and re.search(r"\b(?:он|она|оно|они)\b", line, re.I):
            from razdel import sentenize, tokenize

            for sentence in sentenize(line):
                tokens = list(tokenize(sentence.text))
                if 1 < len(tokens) <= 180:
                    batches.append((number, sentence.text, tokens))
    if batches:
        engine = parser()
        for start in range(0, len(batches), 16):
            chunk = batches[start : start + 16]
            parsed = engine.map([[w.text for w in row[2]] for row in chunk])
            for (number, sentence, tokens), tree in zip(chunk, parsed, strict=True):
                for i, node in enumerate(tree.tokens):
                    j = int(node.head_id) - 1
                    if (
                        node.rel != "nsubj"
                        or node.text.lower() not in SUBJECTS
                        or j < 0
                        or j == i
                    ):
                        continue
                    if any(
                        n.head_id == node.id and n.rel == "conj" for n in tree.tokens
                    ):
                        continue
                    if any(
                        n.head_id == node.head_id
                        and n.rel == "nsubj"
                        and n.id != node.id
                        for n in tree.tokens
                    ):
                        continue
                    if (
                        i + 1 < len(tokens)
                        and tokens[i + 1].text.lower() in ("с", "со")
                        and j > i
                        and tokens[j].text.lower().endswith("ли")
                    ):
                        continue
                    lo, hi = sorted([i, j])
                    middle = tree.tokens[lo + 1 : hi]
                    # Do not link the subject to a predicate in a different clause.
                    if any(
                        w.text in (";", ":", "!", "?") or w.rel == "nsubj"
                        for w in middle
                    ):
                        continue
                    if any(w.text == "," for w in middle) and any(
                        any(
                            tag.POS == "VERB" and tag.tense == "past"
                            for tag in tags(w.text.lower())
                        )
                        for w in middle
                        if w.text.isalpha()
                    ):
                        continue
                    fragment = sentence[tokens[lo].start : tokens[hi].stop]
                    check(number, node.text, tokens[j].text, fragment, True)
    return sorted(out)


def lt_command(temp, lang):
    """Some Java 8 XML parsers reject supplementary characters in comments."""
    import os

    cmd = ["java", "-Dfile.encoding=UTF-8"]
    if lang.startswith("pt-"):
        root = JAR.parent / "org/languagetool"
        sources = [root / "rules/pt/grammar.xml", *(root / "resource/pt/entities").glob("*.ent")]
        patched = False
        for source in sources:
            if not source.is_file():
                continue
            xml = source.read_text(encoding="utf8")
            clean = re.sub(r"<!--.*?-->", lambda m: re.sub(r"[\U00010000-\U0010ffff]", " ", m[0]),
                           xml, flags=re.S)
            if clean != xml:
                overlay = Path(temp) / source.relative_to(JAR.parent)
                overlay.parent.mkdir(parents=True, exist_ok=True)
                overlay.write_bytes(clean.encode("utf8"))
                patched = True
        if patched:
            return cmd + ["-cp", os.pathsep.join((str(temp), str(JAR))),
                          "org.languagetool.commandline.Main"]
    return cmd + ["-jar", str(JAR)]


def lt_batch(rows, lang="ru"):
    text = "\n\n".join(x[1] for x in rows)
    # Convert Java offsets to Python indices even with emoji.
    offsets = [0]
    for ch in text:
        offsets.append(offsets[-1] + 1 + (ord(ch) > 65535))
    starts = [0]
    for _, line in rows[:-1]:
        starts.append(starts[-1] + len(line) + 2)
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "draft.txt"
        path.write_bytes(text.encode("utf8"))
        p = subprocess.run(
            [
                *lt_command(temp, lang),
                "-c",
                "utf-8",
                "-l",
                lang,
                "--json",
                str(path),
            ],
            capture_output=True,
            timeout=240,
            check=True,
        )
    data = json.loads(p.stdout.decode("utf8"))
    if data.get("warnings", {}).get("incompleteResults"):
        raise ValueError("Incomplete LanguageTool result")
    for m in data["matches"]:
        a = bisect.bisect_left(offsets, m["offset"])
        b = bisect.bisect_left(offsets, m["offset"] + m["length"])
        idx = bisect.bisect_right(starts, a) - 1
        if b > starts[idx] + len(rows[idx][1]):
            continue
        frag = text[a:b]
        if (
            m["rule"]["id"] == "MORFOLOGIK_RULE_RU_RU"
            and frag[:1].isupper()
            and a > starts[idx]
        ):
            # Unknown capitalized names are especially noisy in literary prose.
            continue
        options = ", ".join(v["value"] for v in m["replacements"][:3])
        category = (
            "Словарная подсказка, возможен ложный сигнал. "
            if m["rule"]["id"] == "MORFOLOGIK_RULE_RU_RU"
            else ""
        )
        yield [
            rows[idx][0],
            text[a:b],
            category
            + m["rule"]["id"]
            + " · "
            + m["message"]
            + (" → " + options if options else ""),
        ]


LANGUAGES = ("ru", "en-US", "en-GB", "de-DE", "fr", "es", "it", "pt-BR", "pt-PT")


def language_tool(text, lang="ru"):
    if lang not in LANGUAGES:
        raise ValueError(f"Unsupported language: {lang}")
    rows = []
    size = 0
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        if len(line) > 50000:
            raise ValueError("Split lines longer than 50000 characters")
        if rows and size + len(line) > 60000:
            yield from lt_batch(rows, lang)
            rows = []
            size = 0
        rows.append((i, line))
        size += len(line) + 2
    if rows:
        yield from lt_batch(rows, lang)


def clause_checks(text):
    """High-precision prompts for clauses with an explicit subject."""
    pattern = re.compile(
        r"\b(?:зна(?:ю|ешь|ет|ем|ете|ют|л[аио]?)|дума(?:ю|ешь|ет|ем|ете|ют|л[аио]?)|"
        r"сказал[аио]?|понял[аио]?|уверен[аыо]?|счита(?:ю|ешь|ет|ем|ете|ют)|"
        r"вид(?:ел[аио]?|им|ишь|ит|ят)|вижу|сообщил[аио]?|оказалось|известно)"
        r"[ \t]+что[ \t]+(?:он|она|они|оно|я|мы|вы|ты|это|уже|все|всё|здесь|там)\b",
        re.IGNORECASE,
    )
    for n, line in enumerate(text.splitlines(), 1):
        for match in pattern.finditer(line):
            yield [n, match[0], "Проверь, нужна ли запятая перед придаточным с «что»."]
