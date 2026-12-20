"""Run from the skill root with python -B -X utf8 -m unittest discover -s benchmarks."""
import importlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
assist = importlib.import_module("assist")


# Genre, original, edit, expected review category (None for benign edits).
CASES = [
    ("имена", "Анна сменила Ольгу.", "Ольга сменила Анну.", "name_order"),
    ("список", "Анна и Ольга пришли.", "Ольга и Анна пришли.", None),
    ("roles_en", "Julian invited Maria.", "Maria invited Julian.", "name_order"),
    ("fr_obligation", "Le client doit payer.", "Le client peut payer.", "obligations"),
    ("de_obligation", "Sie müssen zahlen.", "Sie dürfen zahlen.", "obligations"),
    ("es_obligation", "Debe pagar.", "Puede pagar.", "obligations"),
    ("it_obligation", "Deve pagare.", "Può pagare.", "obligations"),
    ("pt_obligation", "Deve pagar.", "Pode pagar.", "obligations"),
    ("metric", "The mean fell.", "The median fell.", "metric"),
    ("schedule", "Five calendar days", "Five working days", "schedule"),
    ("count", "Cinco dias", "Dez dias", "written_counts"),
    ("evidence", "Sales were expected to double.", "Sales doubled.", "forecast"),
    ("causality", "A is associated with B.", "A causes B.", "causality"),
    ("accent", "Le délai est prévu.", "Le de\u0301lai est pre\u0301vu.", None),
    ("permission", "The buyer must pay $2,000 within 30 days.", "The buyer may pay $2,000 within 30 days.", "obligations"),
    ("disclosure", "买方不得披露数据。", "买方可以披露数据。", "obligations"),
    ("delivery", "交付期为30天。", "交付期为60天。", "numbers"),
    ("deposit", "订金为人民币五万元。", "订金为人民币八万元。", "written_amounts"),
    ("fee", "The fee is $2,000.", "The fee is $2000.", None),
    ("пени", "Пени составляют 5 % в месяц.", "Пени составляют 5 % в год.", "number_context"),
    ("аванс", "Поставщик обязан вернуть аванс.", "Поставщик вправе вернуть аванс.", "obligations"),
    ("business", "The buyer must pay within 30 days.", "The buyer must pay within 30 business days.", "number_context"),
    ("parties", "Buyer pays Seller.", "Seller pays Buyer.", "party_order"),
    ("prefix", "Budget: $500", "Budget: €500", "numbers"),
    ("threshold", "x ≥ 10", "x > 10", "numbers"),
    ("inclusive", "x >= 10", "x ≥ 10", None),
    ("contraction", "They can’t enter", "They can enter", "negations"),
    ("apostrophe", "They can't enter", "They can’t enter", None),
    ("shift", "A doesn't pay. B pays.", "A pays. B doesn't pay.", "negation_context"),
    ("paragraphs", "Buyer pays Seller. Tenant pays Landlord.", "Tenant pays Landlord. Buyer pays Seller.", None),
    ("сокращение", "Итого 3 млн. евро", "Итого 3 млн. рублей", "numbers"),
    ("тысячи", "12 тыс. руб.", "12 тыс руб", None),
    ("миллиарды", "2,5 млрд.USD", "2,5 млрд USD", None),
    ("триллионы", "1 трлн. ₽", "1 трлн. €", "numbers"),
    ("группировка", "5 000кг", "5000 кг", None),
    ("температура", "5 °C", "5 °С", None),
    ("шкала", "5 °C", "5 °F", "numbers"),
    ("площадь", "5 км²", "5 м²", "numbers"),
    ("объём", "2 см³", "2 мм³", "numbers"),
    ("энергия", "5 mWh", "5 MWh", "numbers"),
    ("счётчик", "5 кВт·ч", "5 кВт⋅ч", None),
    ("chinese", "甲没有通过。乙通过。", "甲通过。乙没有通过。", "negation_context"),
    ("мощность", "Мощность 5 мВт", "Мощность 5 МВт", "numbers"),
    ("power", "Power 5mW", "Power 5MW", "numbers"),
    ("частота", "Частота 3 МГц", "Частота 3 кГц", "numbers"),
    ("время", "Срок 5 мс", "Срок 5 Мс", "numbers"),
    ("степень", "2.5e−3 W", "2.5e+3 W", "numbers"),
    ("степень_знак", "2.5e−3 W", "2.5e-3W", None),
    ("пробел", "5\u202fмВт", "5мВт", None),
    ("рубли", "Стоимость 50 руб.", "Стоимость 50 руб", None),
    ("миллионы", "Итого 3 млн руб.", "Итого 3 млн руб", None),
    ("валюты", "Итого 3 млн рублей", "Итого 3 млн евро", "numbers"),
    ("перенос_не", "А не принят, Б принят.", "А принят, Б не принят.", "negation_context"),
    ("образцы", "Образец А не прошёл проверку, образец Б прошёл.",
     "Образец А прошёл проверку, образец Б не прошёл.", "negation_context"),
    ("действие", "Не взять, а вернуть.", "Взять, а не вернуть.", "negation_context"),
    ("scope", "A did not pass. B passed.", "A passed. B did not pass.", "negation_context"),
    ("порядок", "А не принят. Б принят.", "Б принят. А не принят.", None),
    ("перенос", "Мы не согласны.", "мы не\nсогласны!", None),
    ("повтор", "А не принят. А не принят.", "А не принят. Б не принят.", "negation_context"),
    ("аналитика", "150 посещений", "150 посетителей", "number_context"),
    ("продажи", "В мае продажи выросли на 8 %, а в июне на 3 %.",
     "В мае продажи выросли на 3 %, а в июне на 8 %.", "number_context"),
    ("сводка", "В марте выручка отдела розничных продаж компании выросла на 9 %.",
     "В апреле выручка отдела розничных продаж компании выросла на 9 %.", "number_context"),
    ("опрос", "За — 20, против — 20.", "За — 20, воздержались — 20.", "number_context"),
    ("переписка", "Вера получила 50 евро.", "Лена получила 50 евро.", "number_context"),
    ("отчёт", "Расходы могут снизиться на 8 %.", "Расходы снизятся на 8 %.", "qualifiers"),
    ("договор", "Возврат не предусмотрен.", "Возврат предусмотрен.", "negations"),
    ("письмо", "Ответьте до пятницы.", "Ответьте после пятницы.", "time"),
    ("диссертация", "Метод проверен [12].", "Метод проверен [13].", "citations"),
    ("прямая речь", "Он сказал «Я приду».", "Он сказал «Я уйду».", "quotes"),
    ("валюта", "Цена 30 USD", "Цена 30 EUR", "numbers"),
    ("единица", "Груз 5 кг", "Груз 5 мг", "numbers"),
    ("знак", "Баланс −5", "Баланс +5", "numbers"),
    ("новости", "На севере похолодало.", "На юге похолодало.", "location"),
    ("прогноз", "Спрос вырос.", "Спрос упал.", "direction"),
    ("english", "Visitors: 12. Visits: 23.", "Visitors: 23. Visits: 12.", "number_context"),
    ("вёрстка", "За май 2 000 посещений.", "За май\n2\u202f000 посещений.", None),
    ("типографика", "Итог −5 %", "Итог -5%", None),
    ("абзацы", "В мае 8 %. В июне 3 %.", "В июне 3 %.\nВ мае 8 %.", None),
    ("проза", "Мы ждали. Мы ждали.", "Мы ждали.\nМы ждали.", None),
    ("регистр", "Может быть.", "может быть.", None),
]


class Regression(unittest.TestCase):
    def test_triage_preserves_review(self):
        diff = assist.delta("Total 500 €", "Total 500 euro")
        flags = assist.triage(diff)
        self.assertIn("numbers", flags["review"])
        self.assertNotIn("numbers", flags["priority"])
        self.assertEqual(set(diff), set(flags["review"] + flags["priority"]))
        self.assertIn("numbers", assist.triage(assist.delta("500 €", "500 £"))["priority"])

    def test_evidence_priority(self):
        row, = assist.evidence("Le client peut payer.", "Le client doit payer.")
        candidate = row["candidates"][0]
        self.assertIn("obligations", candidate["triage"]["priority"])
        self.assertIn("obligations", candidate["verify_facts"])

    def test_java8_overlay(self):
        import rucheck
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = Path("org/languagetool/resource/pt/entities/sample.ent")
            source = root / rel
            source.parent.mkdir(parents=True)
            xml = "<!-- 😩 --><example>😩</example>"
            source.write_bytes(xml.encode())
            with patch.object(rucheck, "JAR", root / "lt.jar"):
                self.assertIn("-jar", rucheck.lt_command(root / "tmp", "es"))
                self.assertIn("-cp", rucheck.lt_command(root / "tmp", "pt-BR"))
            self.assertEqual(source.read_text("utf8"), xml)
            self.assertEqual((root / "tmp" / rel).read_text("utf8"), "<!--   --><example>😩</example>")

    def test_long_reordered(self):
        chapters = [f"## Регион {i}\nПлан на май.\nСумма {i} евро." for i in range(500)]
        old = "\n".join(chapters)
        new = "\n".join(reversed(chapters)).replace("Сумма 247 евро.", "Сумма 248 евро.")
        row, = assist.section_changes(old, new)
        self.assertEqual(row["path"], ["Регион 247"])
        self.assertEqual(row["original_headings"], [742])
        self.assertEqual(row["revised_headings"], [757])
        self.assertIn("numbers", row["changes"])

    def test_swap_between_parents(self):
        a = "# A\n## Срок\n10 дней.\n# Б\n## Срок\n20 дней."
        b = "# A\n## Срок\n20 дней.\n# Б\n## Срок\n10 дней."
        a, b = (s.replace("## Срок\n", "## Срок\nУсловия поставки.\n") for s in (a, b))
        self.assertNotIn("numbers", assist.delta(a, b))
        rows = list(assist.section_changes(a, b))
        self.assertEqual([r["path"] for r in rows], [["A", "Срок"], ["Б", "Срок"]])
        self.assertTrue(all("numbers" in r["changes"] for r in rows))

    def test_duplicate_sections(self):
        row, = assist.section_changes("# X\nA\n# X\nB", "# X\nB")
        self.assertEqual(row["status"], "ambiguous")

    def test_fenced_headings(self):
        self.assertEqual(list(assist.sections("# A\n~~~\n# X\n~~~\n## B")), [("A",), ("A", "B")])

    def test_missing_section(self):
        a, b = assist.section_changes("# Old\nNo entry.", "# New\nEntry.")
        self.assertEqual((a["status"], b["status"]), ("removed", "added"))

    def test_language_routing(self):
        import editor
        import rucheck
        with patch.object(rucheck, "JAR"), patch("shutil.which", return_value="java"), \
                patch.object(rucheck, "lt_batch", return_value=[]) as batch, \
                patch.object(editor, "russian") as russian:
            for code in rucheck.LANGUAGES[1:]:
                editor.proofread("\nText", code)
                batch.assert_called_with([(2, "Text")], code)
            russian.assert_not_called()
        with self.assertRaises(ValueError):
            editor.proofread("Text", "xx")
        with patch("shutil.which", return_value=None), self.assertRaises(RuntimeError):
            editor.proofread("Text", "fr")

    def test_negation_candidate(self):
        row, = assist.evidence("А принят, Б не принят.", "А не принят, Б принят.")
        self.assertIn("negation_context", row["candidates"][0]["verify_facts"])

    def test_unit_boundaries(self):
        self.assertEqual(list(assist.anchors("5 Вт, 4 рубля, 3 рубрики, 2 Апреля")["numbers"]),
                         ["5Вт", "4рубля", "3", "2"])

    def test_scope_report(self):
        row, = assist.changed_blocks("А не принят, Б принят.", "А принят, Б не принят.")
        self.assertEqual(row["changes"]["negation_context"],
                         {"removed": ["а [не] принят"], "added": ["б [не] принят"]})

    def test_candidate(self):
        row = assist.evidence("Получено 150 посещений", "Получено 150 посетителей")[0]
        self.assertIn("number_context", row["candidates"][0]["verify_facts"])

    def test_locate_insert(self):
        blocks = list(assist.changed_blocks("А\nБ", "А\n\nДобавили 12 мест.\nБ"))
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["revised_lines"], [3])
        self.assertEqual(blocks[0]["changes"]["numbers"]["added"], ["12"])

    def test_unmarked_roles(self):
        row, = assist.changed_blocks("Анна сменила Ольгу.", "Ольга сменила Анну.")
        self.assertEqual(row["original_lines"], [1])

    def test_source_numbers(self):
        self.assertNotIn("numbers", assist.delta("https://a.org/23 [1]", "https://a.org/22 [2]"))

    def test_rhythm(self):
        result = assist.profile("Ты здесь?\n\nДа — я здесь. Мы рядом!")
        self.assertEqual((result["paragraphs"], result["short_sentences"], result["dashes"]), (2, 3, 1))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            def run(*args):
                return json.loads(subprocess.check_output(
                    [sys.executable, "-B", "-X", "utf8", SCRIPTS / "assist.py", *args], cwd=d))
            a, b = Path(d)/"a", Path(d)/"b"
            a.write_text("Маяк. Ты здесь?\n150 посещений", encoding="utf8")
            b.write_text("Маяк. Ты здесь?\n150 посетителей", encoding="utf8")
            self.assertIn("number_context", run("check", a, b)["changes"])
            run("profile", a, "--save", "profile.json")
            path = Path(d)/"profile.json"
            raw = path.read_text(encoding="utf8")
            self.assertNotIn("Маяк", raw)
            self.assertIn("dashes", run("profile", b, "--base", path)["reference_per_100_sentences"])
            legacy = json.loads(raw)
            for k in assist.rhythm("", []):
                legacy["samples"][0].pop(k)
            path.write_text(json.dumps(legacy), encoding="utf8")
            self.assertEqual(run("profile", a, "--base", path)["median_difference"], [0])


def case_test(a, b, expected):
    def check(self):
        changes = assist.delta(a, b)
        if expected:
            self.assertIn(expected, changes)
        else:
            self.assertFalse(changes)
    return check


for genre, original, edit, category in CASES:
    setattr(Regression, "test_" + genre.replace(" ", "_"), case_test(original, edit, category))
