#!/usr/bin/env python3
"""Валидатор навыков агента (SKILL.md) по спецификации Agent Skills.

Только stdlib, без сети. Проверяет жёсткие правила фронтматтера, тело,
прогрессивное раскрытие и ссылки на ресурсы. Файлы не меняет.

Запуск:
    python3 check_skill.py                    # все навыки рядом (../../)
    python3 check_skill.py ..                 # один каталог навыка
    python3 check_skill.py ../<name>/SKILL.md # один файл
    python3 check_skill.py --json             # машинный вывод
    python3 check_skill.py --strict           # warning = ошибка

Код выхода: 0 — ошибок нет, 1 — есть error (или warning при --strict).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parents[2]
MAX_DESC = 1024
REC_DESC = 320
MAX_COMPAT = 500
MAX_BODY_LINES = 500
HARD_BODY_LINES = 1000
MAX_BODY_TOKENS = 5000
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RESERVED = {"anthropic", "claude"}
ALLOWED_KEYS = {
    "name", "description", "license", "compatibility", "metadata",
    "allowed-tools", "disable-model-invocation", "context", "user-invocable",
    "argument-hint", "model",
}
TRIGGERS = re.compile(
    r"(?i)(используй|использовать|применяй|применять|запускай|use when|"
    r"use this skill|when the user|когда нужно|когда пользователь|когда задача)"
)
ABS_PATH = re.compile(r"(?<![\w./-])(/(?:root|home|usr|etc|var|opt|srv|tmp)(?:/[\w.\-*]+)+)")
REL_REF = re.compile(r"`((?:scripts|references|assets)/[^`\s]+)`")
PARENT_REF = re.compile(r"`(\.\./[^`]+)`")
RESOURCE_DIRS = ("scripts", "references", "assets")
SIDE_EFFECT = re.compile(
    r"(?i)(rmtree|\.unlink\(|open\([^)]*['\"][wa]|write_text|write_bytes|"
    r"requests\.post|urlopen\([^)]*data|subprocess\.(?:run|call|check_output)|"
    r"\brm -rf\b|\bmkfs\b|\bdd if=)"
)


def split_frontmatter(text: str) -> tuple[dict[str, str], str, list[str]]:
    """Вернуть (поля, тело, проблемы). Парсер плоского YAML: key: value."""
    problems: list[str] = []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, ["нет фронтматтера (первая строка должна быть ---)"]
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, text, ["фронтматтер не закрыт ---"]
    fields: dict[str, str] = {}
    for raw in lines[1:end]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[:1].isspace():  # вложенные ключи (metadata) не разбираем
            continue
        if ":" not in raw:
            problems.append(f"строка фронтматтера без ':' -> {raw.strip()[:60]}")
            continue
        key, val = raw.split(":", 1)
        fields[key.strip()] = val.strip().strip('"').strip("'")
    return fields, "\n".join(lines[end + 1:]), problems


def check_skill(skill_file: Path) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    info: dict[str, str | int] = {"skill": skill_file.parent.name, "file": str(skill_file)}

    if not skill_file.is_file():
        hint = ""
        alt = skill_file.parent / "skill.md"
        if alt.is_file():
            hint = " (найден skill.md: имя файла должно быть ровно SKILL.md)"
        return {"skill": skill_file.parent.name, "errors": ["SKILL.md не найден" + hint],
                "warnings": [], "info": info}

    text = skill_file.read_text(encoding="utf-8", errors="replace")
    fields, body, problems = split_frontmatter(text)
    errors.extend(problems)

    name = fields.get("name", "")
    desc = fields.get("description", "")
    info["name"] = name
    info["description_len"] = len(desc)

    # --- жёсткие правила name
    if not name:
        errors.append("пустое поле name")
    elif not NAME_RE.match(name):
        errors.append(f"name '{name}': только a-z, 0-9 и одиночный дефис между ними")
    elif len(name) > 64:
        errors.append(f"name длиннее 64 символов ({len(name)})")
    elif name in RESERVED:
        errors.append(f"name '{name}' зарезервирован спецификацией")
    elif name != skill_file.parent.name:
        errors.append(f"name '{name}' не совпадает с каталогом '{skill_file.parent.name}'")

    # --- description: что + когда
    if not desc:
        errors.append("пустое поле description")
    else:
        if len(desc) > MAX_DESC:
            errors.append(f"description {len(desc)} > {MAX_DESC} символов")
        elif len(desc) > REC_DESC:
            warnings.append(f"description {len(desc)} символов — длинновато, цель ≤ {REC_DESC}")
        if not TRIGGERS.search(desc):
            warnings.append("в description нет триггерной фразы (используй, когда / use when)")

    compat = fields.get("compatibility", "")
    if len(compat) > MAX_COMPAT:
        errors.append(f"compatibility {len(compat)} > {MAX_COMPAT} символов")

    for key, val in fields.items():
        if key not in ALLOWED_KEYS:
            warnings.append(f"неизвестное поле фронтматтера: {key}")
        if key == "context" and val not in {"fork"}:
            errors.append(f"context: допустимо только 'fork', получено '{val}'")
        if key in {"disable-model-invocation", "user-invocable"} and val not in {"true", "false"}:
            errors.append(f"{key}: ожидается true/false, получено '{val}'")
        if key == "metadata" and val:
            errors.append("metadata должен быть блоком key: value с отступом, не строкой")
        if key == "license" and " " in val and not val.endswith((".md", ".txt")):
            warnings.append(f"license '{val[:40]}': обычно короткий SPDX-идентификатор")

    # --- тело
    if not re.search(r"^#\s+\S", body, re.M):
        errors.append("в теле нет заголовка H1")
    lines = body.count("\n") + 1
    info["body_lines"] = lines
    chars = len(body)
    info["body_tokens_est"] = chars // 4
    if lines > HARD_BODY_LINES:
        errors.append(f"тело {lines} строк (> {HARD_BODY_LINES}): вынеси в references/")
    elif lines > MAX_BODY_LINES:
        warnings.append(f"тело {lines} строк (> {MAX_BODY_LINES}): прогрессивное раскрытие")
    if chars // 4 > MAX_BODY_TOKENS:
        warnings.append(f"тело ~{chars // 4} токенов (> {MAX_BODY_TOKENS}): вынеси детали")

    # Локальное отклонение от спецификации: абсолютные пути к /root/workspace
    # допустимы, но только если файл существует (иначе это битая ссылка).
    abs_hits = sorted(set(ABS_PATH.findall(body)))
    if abs_hits:
        info["abs_paths"] = len(abs_hits)
        # проверяем только хостовые пути workspace; пути роутера/гетеронимных
        # систем (/etc, /tmp) проверять на этом хосте нельзя
        missing = [a for a in abs_hits
                   if a.startswith("/root/workspace")
                   and not any(ch in a for ch in "*?[]")
                   and not Path(a).exists()]
        if missing:
            warnings.append(f"несуществующие пути workspace: {missing[:3]}")

    for ref in PARENT_REF.findall(body):
        errors.append(f"ссылка выходит за каталог навыка: {ref}")

    for ref in REL_REF.findall(body):
        if ref.startswith("../") or "/../" in ref:
            errors.append(f"ссылка выходит за каталог навыка: {ref}")
        elif not (skill_file.parent / ref).exists():
            errors.append(f"ссылка на несуществующий ресурс: {ref}")

    for d in RESOURCE_DIRS:
        p = skill_file.parent / d
        if p.is_dir() and not any(p.iterdir()):
            warnings.append(f"пустой каталог {d}/")

    # --- скрипты: shebang и побочные эффекты
    scripts = sorted((skill_file.parent / "scripts").glob("*")) if (skill_file.parent / "scripts").is_dir() else []
    info["scripts"] = len(scripts)
    side_effects = False
    for s in scripts:
        if not s.is_file() or s.suffix not in {".py", ".sh"}:
            continue
        code = s.read_text(encoding="utf-8", errors="replace")
        if not code.startswith("#!"):
            warnings.append(f"{s.name}: нет shebang")
        if SIDE_EFFECT.search(code):
            side_effects = True
    if side_effects and fields.get("disable-model-invocation") != "true" and fields.get("user-invocable") != "false":
        warnings.append("скрипты пишут/удаляют/отправляют, а disable-model-invocation не стоит")

    return {"skill": info["skill"], "errors": errors, "warnings": warnings, "info": info}


def collect_targets(arg: str | None) -> list[Path]:
    if arg:
        p = Path(arg).expanduser().resolve()
        return [p / "SKILL.md" if p.is_dir() else p]
    if not SKILLS_DIR.is_dir():
        return []
    return sorted(p / "SKILL.md" for p in SKILLS_DIR.iterdir()
                  if p.is_dir() and not p.name.startswith("."))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Валидатор навыков SKILL.md")
    ap.add_argument("target", nargs="?", help="каталог навыка или путь к SKILL.md")
    ap.add_argument("--json", action="store_true", help="машинный вывод")
    ap.add_argument("--strict", action="store_true", help="warning считать ошибкой")
    args = ap.parse_args(argv)

    results = [check_skill(f) for f in collect_targets(args.target)]
    if not results:
        print("навыки не найдены", file=sys.stderr)
        return 1

    bad = [r for r in results if r["errors"] or (args.strict and r["warnings"])]
    if args.json:
        print(json.dumps({"ok": not bad, "results": results}, ensure_ascii=False, indent=2))
    else:
        for r in results:
            mark = "FAIL" if r["errors"] or (args.strict and r["warnings"]) else "ok"
            print(f"[{mark}] {r['skill']}"
                  f" (описание {r['info'].get('description_len', '?')}, "
                  f"тело {r['info'].get('body_lines', '?')} стр., "
                  f"~{r['info'].get('body_tokens_est', '?')} ток.)")
            for e in r["errors"]:
                print(f"  error: {e}")
            for w in r["warnings"]:
                print(f"  warn:  {w}")
        print(f"\nИТОГ: {len(results) - len(bad)}/{len(results)} без ошибок")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
