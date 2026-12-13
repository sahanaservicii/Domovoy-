---
name: book-learner
description: Ежедневное офлайн-обучение на PDF-книгах: импорт из inbox, извлечение текста, конспект/выводы/уроки, индекс прогресса. Используй, когда нужно читать PDF-книги пачками, вести базу знаний по книгам или запускать ежедневный цикл book-learner.
---

# Book Learner — офлайн обучение на PDF

## Смысл
LLM не меняет веса. «Обучение» = накопленные артефакты, которые агент перечитывает и использует:
- `homelab/books/notes/<id>.md` — конспект, ключевые идеи, выводы, что применять.
- `homelab/books/index.json` — индекс книг и статусов.
- `homelab/books/state.json` — прогресс.
- `homelab/books/REPORT.md` — отчёт последнего запуска.
- `homelab/books/TOPICS.md` — тематический индекс базы (сети, ассемблер, Windows, Linux, архив по годам).
- При полезном общем правиле — добавить краткий урок в `homelab/self_improve/LESSONS.md` (без секретов, с источником).

## Файлы
- Конфиг: `homelab/books/config.json` (source_path, daily_limit=10, mode=flex).
- Скрипт: `homelab/books/book_learner.py` (stdlib).

## Команды
```bash
python3 homelab/books/book_learner.py status
python3 homelab/books/book_learner.py scan-source
python3 homelab/books/book_learner.py pull-source --limit 200          # АВТО: забрать PDF с телефона по ADB из source_path
python3 homelab/books/book_learner.py import-source --limit 10        # импорт из смонтированного source_path в inbox
python3 homelab/books/book_learner.py queue --limit 10
python3 homelab/books/book_learner.py extract-next --limit 10
python3 homelab/books/book_learner.py mark-noted --id <ID> [<ID> ...]
python3 homelab/books/book_learner.py mark-noted --all-extracted   # пакетно отметить все extracted после записи заметок
python3 homelab/books/book_learner.py report
python3 homelab/books/book_learner.py repair-text                     # починить cp1251-в-latin1 в text/*.txt (старые PDF «Хакера»)
python3 homelab/books/book_learner.py audit-notes --verbose           # аудит конспектов: missing / template / short (<900 симв.)
python3 homelab/books/digest.py "2012 01"                             # оглавление выпуска + вступление
python3 homelab/books/peek.py <ID> "<фраза>" 2000                     # фрагмент статьи по ключевой фразе
# Бэкап конспектов (homelab.py backup не включает books/):
tar czf homelab/backups/books-notes-$(date +%Y%m%d-%H%M%S).tar.gz books/notes books/index.json books/TOPICS.md books/REPORT.md
# Авто-режим одной командой (scan + pull + import + extract + report):
bash homelab/books/auto_learn.sh 10
```

## Рабочий цикл (до конца)
1. `status` / `scan-source`. Если источник `/storage/emulated/0/torent/xaker` смонтирован — `import-source --limit 10`. Если нет — работать с тем, что уже в `homelab/books/inbox/` (импорт через `android-device file-pick` делает пользователь).
2. `extract-next --limit N` (N = daily_limit или объём, согласованный с пользователем; для явного запроса «всё до конца» — обрабатывать весь выбранный объём).
3. Для каждой книги со статусом `extracted` прочитать `text/<id>.txt` фрагментами (не грузить целиком большие файлы) и создать/обновить `notes/<id>.md` по шаблону ниже. Обрабатывать пакетами, не останавливаться на полумере.
4. После записи заметок: `mark-noted --id <ID>...` или `mark-noted --all-extracted`.
5. `report`. Кратко сообщить: сколько обработано, какие книги, ключевые выводы, что осталось в очереди.
6. Не задавать уточняющих вопросов для рутины/продолжения; доводить до артефактов (заметки + report). Спрашивать только при реальном риске/неоднозначности/нехватке доступа.

## Шаблон заметки (notes/<id>.md)
```markdown
# <Название книги>
- Файл: `<filename>`
- ID: `<id>`
- Дата: <YYYY-MM-DD>
- Статус: прочитано (гибко/частично, по извлечённому тексту)

## О чём книга
(2-4 предложения)

## Ключевые идеи
- ...

## Практические выводы / что применять
- ...

## Цитаты/фрагменты (опционально)
- "..."

## Уровень уверенности
Высокий/средний/низкий (если текст неполный/скан/обрезан).
```

## Ограничения
- Офлайн. Не скачивать книги/пакеты.
- Не читать секреты. Не трогать инфраструктуру.
- Большие PDF: использовать извлечённый фрагмент (первые N страниц, config `extract_max_pages`), честно отмечать неполноту.
- Если PDF скан/пустой текст — пометить error/needs-ocr, не выдумывать содержание.
- «10 книг в день» — цель, но режим гибкий: качество важнее; в отчёте указать фактическое число.
