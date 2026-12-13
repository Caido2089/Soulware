# Prosecraft

One Codex skill for drafting, proofreading, style review and source comparison. Copy [skills/prosecraft](skills/prosecraft) to `~/.codex/skills/prosecraft` and start a new chat. No other Codex skills or server are required. The bundled Watermarks Remover CLI runs locally with Python 3.12.

> `$prosecraft Edit this paragraph in English. Keep the quotes and figures unchanged.`

## Установка

[Скачай архив](https://github.com/Caido2089/Prosecraft/archive/refs/heads/main.zip) и распакуй его. Скопируй только папку `skills/prosecraft` целиком в `~/.codex/skills/`. В Windows итоговый путь к основному файлу должен быть `%USERPROFILE%\.codex\skills\prosecraft\SKILL.md`. Открой новый диалог.

При обновлении старой версии замени папку `prosecraft`. Установленные ранее отдельные навыки можно оставить. Prosecraft работает самостоятельно.

## Одна команда

- `$prosecraft Сократи письмо, сохрани мой тон и обращение на «ты».`
- `$prosecraft Найди шаблонные фразы. Оставь исходный текст без изменений.`
- `$prosecraft Сверь статью с приложенными материалами, отредактируй её и проверь цитаты ещё раз.`
- `$prosecraft Проверь технические метки в моей копии документа без изменений.`

Для запуска скриптов рекомендуется Python 3.12. Используется стандартная библиотека. Проверить установочный комплект можно из корня проекта командой `python -X utf8 tests/check.py`.

## Что проверяется

Скрипт ищет русские и английские выражения. Грамматику, смысловые противоречия и переводные заимствования разбирает модель по контексту. Для других языков точность зависит от текста. Сравнение по словам ограничено для языков без пробелов между словами.

Анализатор стиля показывает повторы и фразы, которые стоит перечитать. По ним нельзя достоверно определить автора. Сравнение текстов ищет совпадения от семи слов в предоставленных файлах. Оценивать пересказы, ссылки и смысл совпадений нужно в контексте. Доступ к закрытым базам вузов в комплект не входит.

## Встроенный Watermarks Remover

Проверка невидимых символов и метаданных запускается локально из папки навыка. Сервис, Docker и ключи API не нужны. По просьбе об очистке Prosecraft сохраняет результат отдельно и повторно проверяет копию.

Для некоторых операций с PDF и вложениями могут понадобиться ExifTool, qpdf или Ghostscript. Модели для обработки пикселей, звука и статистических меток в комплект не входят. Удаление метаданных может нарушить цифровую подпись. Обрабатывай материалы, на которые у тебя есть права.

Восемь модулей в `scripts/watermarks` и сопроводительные материалы взяты из [Watermarks Remover](https://github.com/guillaumemeyer/watermarks-remover/tree/43f0c346102901656e83c06464a71931b5812687/service/scripts), © 2026 Guillaume Meyer and contributors. [Лицензия MIT для этого компонента](LICENSE-watermarks.txt).
