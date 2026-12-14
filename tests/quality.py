"""Small regression benchmark, not an independent estimate of accuracy."""

import json
from pathlib import Path
import sys
import tempfile
import subprocess

scripts = Path(__file__).resolve().parents[1] / "skills/soulware/scripts"
sys.path.insert(0, str(scripts))
import assist  # noqa: E402
import review  # noqa: E402


def measure(label, outcomes):
    outcomes = list(outcomes)
    print(f"{label}: {sum(outcomes)}/{len(outcomes)}")
    assert all(outcomes), label


# Public-domain openings by Tolstoy and Chekhov, linked in README.
pairs = [
    (
        "Все счастливые семьи похожи друг на друга, каждая несчастливая семья несчастлива по-своему.",
        "Happy families are alike, while each unhappy household suffers in its own way.",
    ),
    (
        "Через базарную площадь идет полицейский надзиратель Очумелов в новой шинели и с узелком в руке.",
        "A police officer in a new overcoat walks across the marketplace carrying a small bundle.",
    ),
    ("Поезд задержался на двадцать минут.", "The train was twenty minutes late."),
    (
        "Читальный зал по воскресеньям закрыт.",
        "The reading room does not open on Sundays.",
    ),
    (
        "Вода в реке поднялась после ливня.",
        "Из-за сильного дождя уровень реки стал выше.",
    ),
    ("Цены на билеты выросли.", "Проезд подорожал."),
    (
        "Она вернула книгу в библиотеку.",
        "She brought the borrowed book back to the library.",
    ),
    ("Заседание перенесли на пятницу.", "The meeting was rescheduled for Friday."),
    ("Вечером откроется выставка картин.", "An art exhibition opens tonight."),
    ("Садовник посадил три яблони.", "The gardener planted three apple trees."),
]
originals = "\n".join(x for x, _ in pairs)
queries = "\n".join(y for _, y in pairs)


def retrieval(model):
    rows = assist.evidence(queries, originals, model=model)
    return sum(
        bool(row["candidates"])
        and row["candidates"][0]["source_line"] == row["draft_line"]
        for row in rows
    )


changes = [
    ("5 млн рублей", "5 млн евро", "numbers"),
    ("+8 %", "−8 %", "numbers"),
    ("12,5 кг", "12,5 км", "numbers"),
    ("[5]", "[6]", "citations"),
    ("«Точно»", "«Почти»", "quotes"),
    ("may fall", "will fall", "qualifiers"),
    ("не было", "было", "negations"),
    ("примерно 50", "50", "qualifiers"),
    ("показатель вырос", "показатель упал", "direction"),
    ("https://example.org/a", "https://example.org/b", "links"),
    ("около 10", "10", "qualifiers"),
    ("It did not rise", "It rose", "negations"),
    ("1 000 рублей", "1 000 долларов", "numbers"),
]
measure("Flag changed anchors", (k in assist.delta(x, y) for x, y, k in changes))
measure("Keep unchanged anchors", (not assist.delta(x, x) for x, _, _ in changes))
measure(
    "Preserve quotes in style review",
    (
        not review.review(x)
        for x in [
            "«Эксперты считают»",
            "“Experts agree”",
            "„Studien zeigen“",
            "«Les études montrent»",
            "«En el mundo actual»",
            "«No mundo atual»",
            "«Gli esperti concordano»",
        ]
    ),
)
with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp)
    text = folder / "пример.txt"
    text.write_text("НепубличныйОбразец. Мы работаем вместе.", encoding="utf8")
    a, b = folder / "a.json", folder / "b.json"
    cmd = [sys.executable, "-B", "-X", "utf8", scripts / "assist.py", "profile", text]
    subprocess.run([*cmd, "--save", a], check=True, capture_output=True)
    assert "НепубличныйОбразец" not in a.read_text("utf8")
    assert subprocess.run([*cmd, "--save", a], capture_output=True).returncode != 0
    data = subprocess.check_output([*cmd, "--base", a, "--save", b])
    assert json.loads(data)["median_difference"] == [0]
    assert len(json.loads(b.read_text("utf8"))["samples"]) == 2
    text.write_bytes(b"\xff\xfe")
    assert subprocess.run(cmd, capture_output=True).returncode != 0
    text.write_bytes(b"")
    assert (
        subprocess.run(
            [*cmd, "--save", folder / "empty.json"], capture_output=True
        ).returncode
        != 0
    )
print("Profile creation, comparison, update, no overwrite and bad input checks passed.")
print("Lexical retrieval top 1:", retrieval(None), "/", len(pairs))
if "--editor" in sys.argv:
    import editor

    bad = [
        "Она сказал.",
        "Он пришла.",
        "Они работала.",
        "Оно исчезли.",
        "Она не ответил.",
        "Согласно приказа.",
        "Вопреки запрета.",
    ]
    good = [
        "Она сказала.",
        "Он пришёл.",
        "Они работали.",
        "Оно исчезло.",
        "Она не ответила.",
        "Согласно приказу.",
        "Вопреки запрету.",
    ]
    hits = editor.russian("\n".join(bad + good))
    flagged = {r[0] for r in hits}
    measure("RU agreement and case", (i in flagged for i in range(1, len(bad) + 1)))
    measure(
        "RU controls",
        (i not in flagged for i in range(len(bad) + 1, len(bad + good) + 1)),
    )
    n = retrieval("minilm")
    print("MiniLM retrieval top 1:", n, "/", len(pairs))
    assert n >= 8

    for left, right, key in [
        ("Стоимость выросла на 5 %.", "Стоимость выросла на 50 %.", "numbers"),
        ("Статья опубликована.", "Статья не опубликована.", "negations"),
    ]:
        result = assist.evidence(left, right, model="minilm")
        assert key in result[0]["candidates"][0]["review"]
    print("Similar text with changed numbers and negation flagged.")


import ru_style  # noqa: E402

assert ru_style.signal("Short English sample.")["status"] == "outside_russian_reference"
assert ru_style.signal("Небольшой текст.")["status"] == "insufficient_length"
assert "location" in assist.delta("на севере страны", "на юге страны")
assert "time" in assist.delta("до начала", "после начала")
for left, right in [
    ("в северной части", "в южной части"),
    ("north of town", "south of town"),
]:
    row = assist.evidence(left + " district", right + " district")[0]["candidates"][0]
    assert row["status"] == "check_differences" and "location" in row["verify_facts"]
if "--russian" in sys.argv:
    import rucheck

    cases = [
        "Они вчера пришёл.",
        "Вернулась он домой.",
        "Они пошёл.",
        "Она уже пришла.",
        "Они вышли во двор.",
        "Он шёл, благодаря небеса.",
    ]
    issues = rucheck.agreement("\n".join(cases), syntax=True)
    assert {x[0] for x in issues} == {1, 2, 3}, issues
    assert any("рыба" in x[1] for x in rucheck.language_tool("Он ни рыба, ни мясо."))
print("Style and factual guards passed.")

import rucheck  # noqa: E402

assert [
    r[0]
    for r in rucheck.clause_checks(
        "Я знаю что он здесь.\nМы думали что она придёт.\nЯ знаю что-то важное.\nИзвестно, что это не так.\nОн сказал что угодно."
    )
] == [1, 2]
