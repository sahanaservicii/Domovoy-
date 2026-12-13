#!/usr/bin/env python3
"""Юнит-тесты валидатора check_skill.py (stdlib unittest).

Запуск: python3 -m unittest discover -s scripts -p 'test_*.py' -v
"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("check_skill", HERE / "check_skill.py")
check_skill = importlib.util.module_from_spec(spec)
assert spec.loader
spec.loader.exec_module(check_skill)


VALID = """---
name: demo-skill
description: "Используй, когда нужно проверить демо-навык и его ресурсы."
---

# Demo

## Инструкция
1. Прочитать `references/notes.md`.
2. Запустить `scripts/run.py`.
"""


class CheckSkillTest(unittest.TestCase):
    def make(self, name: str, text: str, extra: dict[str, str] | None = None) -> Path:
        root = Path(tempfile.mkdtemp()) / name
        root.mkdir(parents=True)
        (root / "SKILL.md").write_text(text, encoding="utf-8")
        for rel, content in (extra or {}).items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        return root / "SKILL.md"

    def test_valid(self):
        f = self.make("demo-skill", VALID, {"references/notes.md": "x",
                                            "scripts/run.py": "#!/usr/bin/env python3\n"})
        r = check_skill.check_skill(f)
        self.assertEqual(r["errors"], [], r["errors"])

    def test_name_mismatch(self):
        f = self.make("other-dir", VALID)
        r = check_skill.check_skill(f)
        self.assertTrue(any("не совпадает" in e for e in r["errors"]))

    def test_no_frontmatter(self):
        f = self.make("demo-skill", "# just a body\n")
        r = check_skill.check_skill(f)
        self.assertTrue(any("фронтматтер" in e for e in r["errors"]))

    def test_description_without_trigger(self):
        text = VALID.replace("Используй, когда нужно проверить демо-навык и его ресурсы.",
                             "Навык про демо.")
        f = self.make("demo-skill", text, {"references/notes.md": "x",
                                           "scripts/run.py": "#!/usr/bin/env python3\n"})
        r = check_skill.check_skill(f)
        self.assertTrue(any("триггер" in w for w in r["warnings"]))

    def test_absolute_path_warned(self):
        text = VALID + "\nСмотри /root/workspace/definitely-missing-xyz/file.py\n"
        f = self.make("demo-skill", text, {"references/notes.md": "x",
                                          "scripts/run.py": "#!/usr/bin/env python3\n"})
        r = check_skill.check_skill(f)
        self.assertTrue(any("workspace" in w for w in r["warnings"]), r["warnings"])
        self.assertEqual(r["errors"], [], r["errors"])

    def test_missing_reference(self):
        f = self.make("demo-skill", VALID, {"scripts/run.py": "#!/usr/bin/env python3\n"})
        r = check_skill.check_skill(f)
        self.assertTrue(any("notes.md" in e for e in r["errors"]))

    def test_bad_name_chars(self):
        text = VALID.replace("name: demo-skill", "name: Demo_Skill")
        f = self.make("demo-skill", text, {"references/notes.md": "x",
                                           "scripts/run.py": "#!/usr/bin/env python3\n"})
        r = check_skill.check_skill(f)
        self.assertTrue(any("a-z" in e for e in r["errors"]))

    def test_double_hyphen_rejected(self):
        text = VALID.replace("name: demo-skill", "name: demo--skill")
        f = self.make("demo--skill", text, {"references/notes.md": "x",
                                            "scripts/run.py": "#!/usr/bin/env python3\n"})
        r = check_skill.check_skill(f)
        self.assertTrue(any("a-z" in e or "дефис" in e for e in r["errors"]), r["errors"])

    def test_reserved_name_rejected(self):
        text = VALID.replace("name: demo-skill", "name: claude")
        f = self.make("claude", text, {"references/notes.md": "x",
                                       "scripts/run.py": "#!/usr/bin/env python3\n"})
        r = check_skill.check_skill(f)
        self.assertTrue(any("зарезервирован" in e for e in r["errors"]), r["errors"])

    def test_compatibility_too_long(self):
        text = VALID.replace("---\n\n# Demo", 'compatibility: "' + "x" * 501 + '"\n---\n\n# Demo')
        f = self.make("demo-skill", text, {"references/notes.md": "x",
                                           "scripts/run.py": "#!/usr/bin/env python3\n"})
        r = check_skill.check_skill(f)
        self.assertTrue(any("compatibility" in e for e in r["errors"]), r["errors"])

    def test_side_effect_script_warns(self):
        script = "#!/usr/bin/env python3\nopen('x','w').write('1')\n"
        f = self.make("demo-skill", VALID, {"references/notes.md": "x", "scripts/run.py": script})
        r = check_skill.check_skill(f)
        self.assertTrue(any("disable-model-invocation" in w for w in r["warnings"]), r["warnings"])

    def test_lowercase_filename_hint(self):
        root = Path(tempfile.mkdtemp()) / "demo-skill"
        root.mkdir(parents=True)
        (root / "skill.md").write_text(VALID, encoding="utf-8")
        r = check_skill.check_skill(root / "SKILL.md")
        self.assertTrue(any("SKILL.md" in e for e in r["errors"]), r["errors"])

    def test_body_too_long_is_error(self):
        text = VALID + "\n" + "строка\n" * 1001
        f = self.make("demo-skill", text, {"references/notes.md": "x",
                                           "scripts/run.py": "#!/usr/bin/env python3\n"})
        r = check_skill.check_skill(f)
        self.assertTrue(any("1000" in e or "строк" in e for e in r["errors"]), r["errors"])

    def test_existing_absolute_path_is_quiet(self):
        text = VALID + "\nСмотри /root/workspace/homelab/homelab.py\n"
        f = self.make("demo-skill", text, {"references/notes.md": "x",
                                          "scripts/run.py": "#!/usr/bin/env python3\n"})
        r = check_skill.check_skill(f)
        self.assertFalse(any("workspace" in w for w in r["warnings"]), r["warnings"])

    def test_parent_reference_rejected(self):
        text = VALID + "\nСмотри `../other-skill/SKILL.md`\n"
        f = self.make("demo-skill", text, {"references/notes.md": "x",
                                           "scripts/run.py": "#!/usr/bin/env python3\n"})
        r = check_skill.check_skill(f)
        self.assertTrue(any("выходит за каталог" in e for e in r["errors"]), r["errors"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
