import json
import re
import sys
from pathlib import Path
from collections import defaultdict

rules = {
    "DE: Quelle oder Einleitung prüfen": r"\b(?:experten sind sich einig|in der heutigen welt|studien zeigen)\b",
    "ES: revisar fuente o introducción": r"\b(?:los expertos coinciden|en el mundo actual|los estudios demuestran)\b",
    "FR: vérifier la source ou l’introduction": r"\b(?:les experts s['’]accordent|dans le monde actuel|les études montrent)\b",
    "IT: verificare fonte o introduzione": r"\b(?:gli esperti concordano|nel mondo di oggi|gli studi dimostrano)\b",
    "PT: verificar fonte ou introdução": r"\b(?:os especialistas concordam|no mundo atual|estudos mostram)\b",
    "check attribution": r"\b(?:experts (?:believe|agree|say)|research shows|studies suggest)\b",
    "check conclusion": r"\b(?:plays? a (?:key|crucial|pivotal) role|this (?:highlights|underscores) the importance)\b",
    "check introduction": r"\b(?:in today['’]s (?:fast-paced )?world|it is (?:important|worth) (?:to note|noting) that)\b",
    "possible assistant reply": r"\b(?:as an ai language model|i hope this helps)\b",
    "проверить атрибуцию": r"\b(?:эксперты (?:считают|отмечают)|по мнению специалистов|исследования показывают|общеизвестно, что)\b",
    "проверить содержание вывода": r"\b(?:это (?:подч[её]ркивает|демонстрирует) (?:важность|значимость)|открывает новые горизонты|играет ключевую роль)\b",
    "проверить вводную фразу": r"\b(?:в современном мире|следует отметить, что|важно подчеркнуть, что|в условиях стремительного развития)\b",
    "возможная реплика ассистента": r"\b(?:как языковая модель|надеюсь, это поможет|вот (?:исправленный|обновл[её]нный) вариант)\b",
}


def review(s):
    starts, seen, out = defaultdict(list), defaultdict(list), []
    for i, line in enumerate(s.splitlines(), 1):
        line = re.sub(r"\s+", " ", line)
        # Exclude simple inline quotations from phrase checks only.
        unquoted = re.sub(r'«[^»]*»|„[^“]*“|“[^”]*”|"[^"]*"', " ", line)
        for label, pattern in rules.items():
            for m in re.finditer(pattern, unquoted, re.I):
                out.append([label, [i], m.group()])
        words = re.findall(r"\w+", line.casefold())
        if len(words) >= 5:
            starts[" ".join(words[:2])].append(i)
            seen[" ".join(words)].append(i)
    for mapping, n, label in [
        (starts, 3, "похожее начало строк"),
        (seen, 2, "повтор строки"),
    ]:
        for phrase, lines in mapping.items():
            if len(lines) >= n:
                out.append([label, lines, phrase[:90]])
    return out


if __name__ == "__main__":
    print(
        json.dumps(
            review(Path(sys.argv[1]).read_text(encoding="utf-8-sig")),
            ensure_ascii=False,
        )
    )
