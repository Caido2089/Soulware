import json
from pathlib import Path
import subprocess
import sys
import tempfile

skills = Path(__file__).resolve().parents[1] / "skills"
for name in ("prosecraft", "natural-writing", "prose-edit", "source-overlap", "ai-style-review", "remove-ai-marks"):
    assert ("name: " + name + "\n") in (skills/name/"SKILL.md").read_text("utf8")
    assert (skills/name/"agents/openai.yaml").is_file()

def run(script, *args):
    return json.loads(subprocess.check_output([sys.executable, "-X", "utf8", skills/script, *args]))

with tempfile.TemporaryDirectory() as tmp:
    source, draft = Path(tmp)/"source.txt", Path(tmp)/"draft.txt"
    source.write_text("В мае библиотека открыла второй зал для вечерних занятий.", "utf8")
    draft.write_text("Следует отметить, что в мае библиотека открыла второй зал для вечерних занятий.", "utf8")
    assert run("ai-style-review/scripts/review.py", draft)
    assert run("source-overlap/scripts/compare.py", draft, source)["matches"][0]["words"] == 9
    draft.write_text("Марина, пришли смету до пятницы.", "utf8")
    assert not run("ai-style-review/scripts/review.py", draft)
    assert not run("source-overlap/scripts/compare.py", draft, source)["matches"]
    def review(text):
        draft.write_text(text, encoding="utf8")
        return run("ai-style-review/scripts/review.py", draft)

    assert len(review("In today’s world, experts believe that this plays a key role.")) == 3
    assert review("В современном\u00a0мире люди читают книги.")
    assert not review("«Эксперты считают» — пример расплывчатой ссылки.")
    assert not review('She wrote, “Experts agree.”')
    for original, changed in [("+8 %", "−8 %"), ("8.1%", "8.2%"), ("8%", "8")]:
        prefix = "Расходы отдела изменились за месяц на "
        source.write_text(prefix + original, encoding="utf8")
        draft.write_text(prefix + changed, encoding="utf8")
        assert not run("source-overlap/scripts/compare.py", draft, source)["matches"]
    for phrase in ["The library opened a second reading room in May.", "La biblioteca abrió una segunda sala de lectura en mayo."]:
        for path in (source, draft):
            path.write_text(phrase, encoding="utf8")
        assert run("source-overlap/scripts/compare.py", draft, source)["matches"]
print("Six skill entry points and both local checks passed.")
