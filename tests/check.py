import re
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
skill = root / "skills" / "soulware"
assert list(root.rglob("SKILL.md")) == [skill / "SKILL.md"]
entry = (skill / "SKILL.md").read_text("utf8")
assert "name: soulware\n" in entry
assert (skill / "agents/openai.yaml").is_file()
for doc in [skill / "SKILL.md", *skill.glob("references/*.md")]:
    body = doc.read_text("utf8")
    assert not re.search(
        r"\$(?:natural-writing|prose-edit|source-overlap|ai-style-review|remove-ai-marks)\b",
        body,
    )
    for link in re.findall(r"\]\((references/[^)]+)\)", body):
        assert (skill / link).is_file()
for link in re.findall(
    r"`\./([a-z-]+\.md)`", (skill / "references/watermarks.md").read_text("utf8")
):
    assert (skill / "references" / link).is_file()

for language in ("RU", "EN"):
    prompt = (root / "prompts" / f"Soulware-{language}.txt").read_text("utf8")
    assert 0 < len(prompt) <= 1500
    assert "Soulware" in prompt and "$soulware" not in prompt
    assert "scripts/" not in prompt and "references/" not in prompt


def run(script, *args):
    return json.loads(
        subprocess.check_output(
            [sys.executable, "-B", "-X", "utf8", skill / script, *args]
        )
    )


with tempfile.TemporaryDirectory() as tmp:
    source, draft = Path(tmp) / "source.txt", Path(tmp) / "draft.txt"
    source.write_text(
        "В мае библиотека открыла второй зал для вечерних занятий.", "utf8"
    )
    draft.write_text(
        "Следует отметить, что в мае библиотека открыла второй зал для вечерних занятий.",
        "utf8",
    )
    assert run("scripts/review.py", draft)
    assert run("scripts/compare.py", draft, source)["matches"][0]["words"] == 9
    draft.write_text("Марина, пришли смету до пятницы.", "utf8")
    assert not run("scripts/review.py", draft)
    assert not run("scripts/compare.py", draft, source)["matches"]

    def review(text):
        draft.write_text(text, encoding="utf8")
        return run("scripts/review.py", draft)

    assert (
        len(review("In today’s world, experts believe that this plays a key role."))
        == 3
    )
    assert review("В современном\u00a0мире люди читают книги.")
    assert not review("«Эксперты считают» — пример расплывчатой ссылки.")
    assert not review("She wrote, “Experts agree.”")
    for original, changed in [("+8 %", "−8 %"), ("8.1%", "8.2%"), ("8%", "8"), ("$500", "€500")]:
        prefix = "Расходы отдела изменились за месяц на "
        source.write_text(prefix + original, encoding="utf8")
        draft.write_text(prefix + changed, encoding="utf8")
        assert not run("scripts/compare.py", draft, source)["matches"]
    for phrase in [
        "The library opened a second reading room in May.",
        "La biblioteca abrió una segunda sala de lectura en mayo.",
    ]:
        for path in (source, draft):
            path.write_text(phrase, encoding="utf8")
        assert run("scripts/compare.py", draft, source)["matches"]

    for path in (source, draft):
        path.write_text("图书馆本周开放了新的阅览室。", encoding="utf8")
    assert run("scripts/compare.py", draft, source)["matches"][0]["unit"] == "tokens"

    import struct
    import zlib
    import zipfile

    def wm(name, *args):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                skill / "scripts/watermarks" / (name + "_file.py"),
                *args,
                "--json",
            ],
            capture_output=True,
        )
        assert result.returncode in (0, 1) and result.stdout, result.stderr
        return json.loads(result.stdout)

    def clean(src):
        original = src.read_bytes()
        dest = src.with_name("copy" + src.suffix)
        wm("inspect", src)
        wm("clean", src, "-o", dest, "--keep-non-ai-metadata")
        assert original == src.read_bytes()
        wm("inspect", dest)
        return dest

    draft.write_text("До\u200bход", encoding="utf8")
    assert wm("inspect", draft)["suspicious_total"] == 1
    assert clean(draft).read_text("utf8") == "Доход"

    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data))
        )

    png = Path(tmp) / "test.png"
    pixels = chunk(b"IDAT", zlib.compress(bytes([0, 10, 20, 30])))
    png.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"tEXt", b"Software\0ChatGPT")
        + pixels
        + chunk(b"IEND", b"")
    )
    data = clean(png).read_bytes()
    assert pixels in data and b"ChatGPT" not in data
    doc = Path(tmp) / "test.docx"
    with zipfile.ZipFile(doc, "w") as z:
        z.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>',
        )
        z.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Report 2026</w:t></w:r></w:p></w:body></w:document>',
        )
        z.writestr(
            "docProps/core.xml",
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>ChatGPT</dc:creator></cp:coreProperties>',
        )
    with zipfile.ZipFile(clean(doc)) as z:
        assert b"Report 2026" in z.read("word/document.xml")
        assert b"ChatGPT" not in z.read("docProps/core.xml")

wm_root = skill / "scripts/watermarks"
manifest = json.loads((skill / "references/watermarks-manifest.json").read_text("utf8"))
for name, digest in manifest["sha256"].items():
    assert hashlib.sha256((skill / name).read_bytes()).hexdigest() == digest, name
modules = list(wm_root.glob("*.py"))
assert len(modules) == 35
for module in modules:
    compile(module.read_bytes(), str(module), "exec")
corpus = skill / "benchmarks/corpus"
audit = run("scripts/watermarks/audit_dir.py", corpus, "--json")
assert audit["files_scanned"] == 8 and audit["summary"]["read"] == 8
score = run(
    "scripts/watermarks/score_stylometry.py", corpus / "coffee-brewing.txt", "--json"
)
assert score["word_count"] == 88 and score["score"] is not None
print(
    "Verified 35 modules, 50 upstream hashes, corpus audit, style, source and TXT/PNG/DOCX checks."
)

with tempfile.TemporaryDirectory() as tmp:
    a, b = Path(tmp) / "source.txt", Path(tmp) / "draft.txt"
    a.write_text(
        "В мае выручка может вырасти на +8 % [1].\n«Отчёт» не опубликован.",
        encoding="utf8",
    )
    b.write_text(
        "В мае выручка выросла на −8 % [2].\n«Обзор» опубликован.", encoding="utf8"
    )
    changes = run("scripts/assist.py", "check", a, b)["changes"]
    assert changes["numbers"] == {"removed": ["+8%"], "added": ["-8%"]}
    assert {"negations", "qualifiers", "quotes", "citations"} <= changes.keys()
    assert not run("scripts/assist.py", "check", a, a)["changes"]
    assert run("scripts/assist.py", "profile", a, b)[0]["limited_sample"]
    result = run("scripts/assist.py", "evidence", b, a)
    assert result["rows"][0]["candidates"][0]["source_line"] == 1
    a.write_text("Выручка 5.\nРасходы 7.", encoding="utf8")
    b.write_text("Выручка 7.\nРасходы 5.", encoding="utf8")
    assert len(run("scripts/assist.py", "check", a, b)["line_changes"]) == 2
    for example in [
        "Les études montrent",
        "En el mundo actual",
        "Studien zeigen",
        "No mundo atual",
        "Gli esperti concordano",
    ]:
        a.write_text(example, encoding="utf8")
        assert run("scripts/review.py", a)
    a.write_text("„Studien zeigen“", encoding="utf8")
    assert not run("scripts/review.py", a)
print("Author samples, evidence, revision and multilingual checks passed.")
with tempfile.TemporaryDirectory() as temp:
    destination = Path(temp) / "trial skills"
    setup = [sys.executable, "-B", "-X", "utf8", root / "install.py", "--skills-dir", destination]
    subprocess.run(setup, check=True, capture_output=True)
    subprocess.run([*setup, "--check"], check=True, capture_output=True)
    entry_copy = destination / "soulware" / "SKILL.md"
    entry_copy.write_text("local edits", encoding="utf8")
    assert subprocess.run(setup, capture_output=True).returncode != 0
    assert entry_copy.read_text("utf8") == "local edits"
print("Offline installation, verification and preservation of local edits passed.")
subprocess.run(
    [sys.executable, "-B", "-X", "utf8", "-m", "unittest", "discover", "-s", "benchmarks"],
    cwd=skill, check=True,
)
