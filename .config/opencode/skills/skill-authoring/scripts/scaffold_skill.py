#!/usr/bin/env python3
"""Каркас нового навыка из assets/SKILL-template.md. Только stdlib.

По умолчанию — dry-run: показывает, что будет создано. Запись только с --write.

    python3 scaffold_skill.py --name my-skill --description "Используй, когда ..."
    python3 scaffold_skill.py --name my-skill --description "..." --write
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = SKILL_ROOT / "assets" / "SKILL-template.md"
SKILLS_DIR = SKILL_ROOT.parent
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Создать каркас навыка (по умолчанию dry-run)")
    ap.add_argument("--name", required=True, help="slug: a-z, 0-9, дефис (совпадёт с каталогом)")
    ap.add_argument("--description", required=True, help="что делает + триггерные фразы")
    ap.add_argument("--path", default=str(SKILLS_DIR), help="куда создать (по умолчанию каталог навыков)")
    ap.add_argument("--with-scripts", action="store_true", help="создать пустой scripts/")
    ap.add_argument("--write", action="store_true", help="реально создать файлы")
    args = ap.parse_args(argv)

    name, desc = args.name.strip(), args.description.strip()
    if not NAME_RE.match(name) or len(name) > 64:
        print("error: name — только a-z, 0-9 и дефис, до 64 символов", file=sys.stderr)
        return 1
    if not 20 <= len(desc) <= 1024:
        print("error: description должен быть 20..1024 символов", file=sys.stderr)
        return 1
    if not TEMPLATE.is_file():
        print(f"error: нет шаблона {TEMPLATE}", file=sys.stderr)
        return 1

    target = Path(args.path).expanduser().resolve() / name
    if target.exists():
        print(f"error: {target} уже существует — ничего не меняю", file=sys.stderr)
        return 1

    title = " ".join(w.capitalize() for w in name.split("-"))
    body = (TEMPLATE.read_text(encoding="utf-8")
            .replace("{{name}}", name)
            .replace("{{description}}", desc)
            .replace("{{title}}", title))
    files = {"SKILL.md": body}
    if args.with_scripts:
        files["scripts/.gitkeep"] = ""

    planned = [target / rel for rel in files]
    print(f"навык: {name}\nкаталог: {target}\nдата: {date.today().isoformat()}")
    for p in planned:
        print(f"  + {p.relative_to(target.parent)}")
    if not args.write:
        print("\ndry-run: добавь --write, чтобы создать")
        return 0

    for rel, content in files.items():
        p = target / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    print(f"\nсоздано. Проверка: python3 {SKILL_ROOT / 'scripts' / 'check_skill.py'} {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
