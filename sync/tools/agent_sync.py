#!/usr/bin/env python3
"""Асинхронная синхронизация памяти и конфигов агентов между устройствами.

OpenCode + Claude Code + Домовой/homelab. Хранилище — приватный GitHub-репозиторий
(по умолчанию git@github.com:sahanaservicii/Domovoy-.git). Только stdlib + git.
Секреты не читаются и не публикуются; при обнаружении файл пропускается,
а коммит прерывается.

Команды:
    python3 agent_sync.py status [--dry-run]
    python3 agent_sync.py push   [--dry-run] [--device-name NAME] [--location LOC]
    python3 agent_sync.py pull   [--dry-run] [--apply-templates] [--apply-memory]
    python3 agent_sync.py devices
    python3 agent_sync.py sync   [--dry-run]          # pull + push

Пути переопределяются флагами или переменными окружения:
    OPENCODE_CONFIG_HOME, CLAUDE_CONFIG_DIR, OPENCHAMBER_CONFIG_HOME, AGENT_SYNC_HOME
Работает на Linux (в т.ч. Android/Termux, Home Assistant), macOS и Windows.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_REMOTE = "git@github.com:sahanaservicii/Domovoy-.git"
DEFAULT_REPO_NAME = "github-domovoy"

# Пути внутри репозитория (совместимы с еженедельным github_sync.py).
REPO_SKILLS = Path(".config/opencode/skills")
REPO_AGENTS = Path(".config/opencode/agents")
REPO_CLAUDE = Path(".claude")
REPO_SYNC = Path("sync")
REPO_DEVICES = REPO_SYNC / "devices.json"
REPO_MEMORY = REPO_SYNC / "memory"
REPO_TEMPLATES = REPO_SYNC / "templates"
REPO_STATE = REPO_SYNC / "state"
MANAGED_REPO_PATHS = [".config/opencode", ".claude", "sync"]

# Имена, которые никогда не публикуются.
SECRET_NAME_RE = re.compile(
    r"(^|/)(secrets?|secrets\.[^/]*|\.ssh|\.env(\..*)?|.*(token|password|passwd|secret|credential|private[_-]?key|auth\.json|jwt[_-]|relay[_-]identity|service\.json).*|.*\.(key|pem|p12|pfx|sqlite|sqlite-wal|sqlite-shm|db))$",
    re.IGNORECASE,
)
PRIVATE_KEY_RE = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----")
TOKEN_RE = re.compile(
    rb"(?i)\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b"
    rb"|github_pat_[A-Za-z0-9_]{40,}"
    rb"|\bsk-(?:proj-)?[A-Za-z0-9]{24,}\b"
    rb"|\bxox[baprs]-[A-Za-z0-9-]{20,}\b"
)
ASSIGN_RE = re.compile(
    rb"(?i)(?:api[_-]?key|access[_-]?token|auth[_-]?token|password|passwd|secret)\s*[:=]\s*"
    rb"(?:\"([^\"\n]{8,})\"|'([^'\n]{8,})'|([A-Za-z0-9_-]{8,})(?![\w(.:/\\-]))"
)
CONFIG_EXT = {".json", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".env", ".py", ".js", ".ts", ".sh", ".ps1"}
PLACEHOLDER_RE = re.compile(r"(?i)(example|changeme|change_me|your[_-]|xxx+|placeholder|sample|local|none|null|test|dummy|redacted)")
SKIP_DIRS = {".git", "__pycache__", "node_modules", "secrets", ".ssh", "dist", "build", ".venv", "venv"}
MAX_FILE_SIZE = 2 * 1024 * 1024


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run(cmd: list[str], *, cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, text=True, capture_output=True)
    if check and p.returncode != 0:
        tail = (p.stderr or p.stdout or "").strip()[-300:]
        raise RuntimeError(f"команда {' '.join(cmd)}: rc={p.returncode}: {tail}")
    return p


def git_available() -> bool:
    return shutil.which("git") is not None


def secret_reason(rel: str, data: bytes) -> str | None:
    posix = rel.replace("\\", "/")
    if SECRET_NAME_RE.search(posix):
        return "имя файла похоже на секрет"
    if b"\x00" in data:
        return "бинарный файл"
    if len(data) > MAX_FILE_SIZE:
        return "файл слишком большой"
    if PRIVATE_KEY_RE.search(data) or TOKEN_RE.search(data):
        return "в содержимом найден ключ или токен"
    ext = Path(posix).suffix.lower()
    if ext in CONFIG_EXT:
        for m in ASSIGN_RE.finditer(data):
            val = next((g for g in m.groups() if g), b"")
            if not PLACEHOLDER_RE.search(val.decode("ascii", "ignore")):
                return "в конфиге найдено похожее на пароль/токен значение"
    return None


def sanitize_json_config(path: Path) -> bytes | None:
    """Убирать чувствительные ключи из копируемого конфига."""
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None

    def clean(node):
        if isinstance(node, dict):
            return {
                k: clean(v)
                for k, v in node.items()
                if not SECRET_NAME_RE.search(str(k)) and not re.search(r"(?i)(apikey|api_key|token|password|secret)", str(k))
            }
        if isinstance(node, list):
            return [clean(v) for v in node]
        return node

    return (json.dumps(clean(obj), ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def detect_paths(args) -> dict[str, Path]:
    home = Path.home()
    oc = Path(args.opencode_home or os.environ.get("OPENCODE_CONFIG_HOME") or home / ".config" / "opencode")
    if not oc.exists() and os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata and (Path(appdata) / "opencode").is_dir():
            oc = Path(appdata) / "opencode"
    cl = Path(args.claude_home or os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude")
    och = Path(args.openchamber_home or os.environ.get("OPENCHAMBER_CONFIG_HOME") or home / ".config" / "openchamber")
    hl = Path(args.homelab_home) if args.homelab_home else Path(__file__).resolve().parent
    state = Path(args.state_home) if args.state_home else (
        Path(os.environ.get("LOCALAPPDATA", "")) / "agent-sync" if os.name == "nt" else home / ".local" / "share" / "agent-sync"
    )
    return {"opencode": oc, "claude": cl, "openchamber": och, "homelab": hl, "state": state}


def load_identity(args, paths: dict[str, Path]) -> dict:
    paths["state"].mkdir(parents=True, exist_ok=True)
    ident_file = paths["state"] / "device.json"
    if ident_file.exists():
        try:
            ident = json.loads(ident_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            ident = {}
    else:
        ident = {}
    seed = f"{socket.gethostname()}:{uuid.getnode()}".encode("utf-8")
    ident.setdefault("fingerprint", hashlib.sha256(seed).hexdigest()[:8])
    wanted = args.device_name
    if not ident.get("id") or (wanted and ident.get("id_from") != wanted):
        base = wanted or ident.get("name") or socket.gethostname()
        ident["id"] = re.sub(r"[^a-z0-9._-]+", "-", base.lower()).strip("-")[:40] or "device"
        ident["id_from"] = wanted or ""
    ident["name"] = wanted or ident.get("name") or socket.gethostname()
    ident["os"] = {"Windows": "windows", "Darwin": "macos", "Linux": "linux"}.get(platform.system(), platform.system().lower())
    if args.location:
        ident["location"] = args.location
    ident.setdefault("location", "unknown")
    ident.setdefault("roles", [])
    ident["updated_utc"] = utc_now()
    ident_file.write_text(json.dumps(ident, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return ident


def repo_path(args, paths: dict[str, Path]) -> Path:
    if args.repo:
        return Path(args.repo)
    candidate = paths["homelab"] / DEFAULT_REPO_NAME
    if (candidate / ".git").is_dir():
        return candidate
    return paths["state"] / DEFAULT_REPO_NAME


class RepoLock:
    """Защита общего рабочего клона от параллельных запусков push/pull."""

    def __init__(self, repo: Path):
        self.lock = repo / ".agent-sync.lock"

    def __enter__(self):
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.mkdir(self.lock)
        except FileExistsError:
            age = datetime.now().timestamp() - self.lock.stat().st_mtime
            if age > 300:
                shutil.rmtree(self.lock, ignore_errors=True)
                os.mkdir(self.lock)
            else:
                raise RuntimeError(f"репозиторий занят другим запуском синхронизации ({self.lock})")
        (self.lock / "pid").write_text(str(os.getpid()), encoding="utf-8")
        return self

    def __exit__(self, *_):
        shutil.rmtree(self.lock, ignore_errors=True)


def ensure_repo(remote: str, repo: Path, dry_run: bool) -> Path | None:
    if not git_available():
        raise RuntimeError("git не найден в PATH")
    p = run(["git", "ls-remote", "--heads", remote], check=False)
    if p.returncode != 0:
        raise RuntimeError(f"нет доступа к {remote}: {(p.stderr or '').strip()[-200:]}")
    if dry_run:
        return None
    repo.parent.mkdir(parents=True, exist_ok=True)
    if not (repo / ".git").is_dir():
        lock = repo / ".agent-sync.lock"
        if lock.is_dir():
            shutil.rmtree(lock)  # ours: RepoLock уже захвачен вызывающим кодом
        if repo.exists() and any(repo.iterdir()):
            raise RuntimeError(f"{repo} не пустой и не git-репозиторий — не трогаю")
        run(["git", "clone", remote, str(repo)])
        os.mkdir(lock)
        (lock / "pid").write_text(str(os.getpid()), encoding="utf-8")
    cur = run(["git", "-C", str(repo), "remote", "get-url", "origin"], check=False).stdout.strip()
    if cur != remote:
        run(["git", "-C", str(repo), "remote", "set-url", "origin", remote])
    run(["git", "-C", str(repo), "config", "user.name", "Domovoy Sync"])
    run(["git", "-C", str(repo), "config", "user.email", "domovoy-sync@localhost"])
    dirty = [line for line in run(["git", "-C", str(repo), "status", "--porcelain"], check=False).stdout.splitlines()
             if ".agent-sync.lock" not in line]
    if dirty:
        raise RuntimeError(f"в {repo} есть незакоммиченные изменения — не трогаю")
    run(["git", "-C", str(repo), "fetch", "origin", "main"], check=False)
    head = run(["git", "-C", str(repo), "rev-parse", "--verify", "HEAD"], check=False)
    if head.returncode == 0:
        run(["git", "-C", str(repo), "pull", "--ff-only", "origin", "main"])
    elif run(["git", "-C", str(repo), "rev-parse", "--verify", "origin/main"], check=False).returncode == 0:
        run(["git", "-C", str(repo), "checkout", "-B", "main", "origin/main"])
    else:
        readme = repo / "README.md"
        if not readme.exists():
            readme.write_text("# Domovoy — общая память и конфиги агентов\n\nСинхронизация через `homelab/agent_sync.py`. Секреты не публикуются.\n", encoding="utf-8")
        run(["git", "-C", str(repo), "add", "README.md"])
        run(["git", "-C", str(repo), "commit", "-m", "chore: init agent sync"])
        run(["git", "-C", str(repo), "push", "origin", "HEAD:refs/heads/main"])
    return repo


def iter_files(root: Path):
    if not root.is_dir():
        return
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        yield p, rel.as_posix()


def collect_local(paths: dict[str, Path]) -> tuple[list[tuple[Path, str]], list[tuple[bytes, str]], list[str]]:
    """Собрать разрешённые артефакты: (файл, rel в репо), (байты, rel), предупреждения."""
    files: list[tuple[Path, str]] = []
    virtual: list[tuple[bytes, str]] = []
    warnings: list[str] = []

    def add_tree(src: Path, dst: str):
        if not src.is_dir():
            return
        for p, rel in iter_files(src):
            files.append((p, f"{dst}/{rel}"))

    def add_file(src: Path, dst: str):
        if src.is_file():
            files.append((src, dst))

    add_tree(paths["opencode"] / "skills", REPO_SKILLS.as_posix())
    add_tree(paths["opencode"] / "agents", REPO_AGENTS.as_posix())
    add_file(paths["claude"] / "CLAUDE.md", (REPO_CLAUDE / "CLAUDE.md").as_posix())
    for sub in ("agents", "skills", "commands"):
        add_tree(paths["claude"] / sub, (REPO_CLAUDE / sub).as_posix())

    add_file(paths["openchamber"] / "memory.json", (REPO_MEMORY / "openchamber-memory.json").as_posix())
    add_file(paths["openchamber"] / "preferences.json", (REPO_MEMORY / "preferences.json").as_posix())
    add_file(paths["homelab"] / "self_improve" / "LESSONS.md", (REPO_MEMORY / "LESSONS.md").as_posix())
    add_file(paths["homelab"] / "homelab.json", (REPO_MEMORY / "homelab.json").as_posix())
    add_file(paths["homelab"] / "agent_sync.py", (REPO_SYNC / "tools" / "agent_sync.py").as_posix())
    add_file(paths["homelab"] / "AGENT_SYNC.md", (REPO_SYNC / "tools" / "AGENT_SYNC.md").as_posix())

    # Конфиги публикуются только в виде очищенных шаблонов.
    for src, dst in (
        (paths["opencode"] / "opencode.json", REPO_TEMPLATES / "opencode.json"),
        (paths["claude"] / "settings.json", REPO_TEMPLATES / "claude-settings.json"),
    ):
        if src.is_file():
            data = sanitize_json_config(src)
            if data is None:
                warnings.append(f"не удалось очистить конфиг {src} — пропущен")
            else:
                virtual.append((data, dst.as_posix()))

    summary = {
        "generated_utc": utc_now(),
        "skills": len(list((paths["opencode"] / "skills").glob("*/SKILL.md"))) if (paths["opencode"] / "skills").is_dir() else 0,
        "agents": len(list((paths["opencode"] / "agents").glob("*.md"))) if (paths["opencode"] / "agents").is_dir() else 0,
        "claude_skills": len(list((paths["claude"] / "skills").glob("*/SKILL.md"))) if (paths["claude"] / "skills").is_dir() else 0,
        "lessons_bytes": (paths["homelab"] / "self_improve" / "LESSONS.md").stat().st_size
        if (paths["homelab"] / "self_improve" / "LESSONS.md").is_file() else 0,
    }
    virtual.append(((json.dumps(summary, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
                    (REPO_MEMORY / "knowledge-summary.json").as_posix()))
    return files, virtual, warnings


def copy_into_repo(repo: Path, files: list[tuple[Path, str]], virtual: list[tuple[bytes, str]],
                   warnings: list[str], *, dry_run: bool = False) -> dict:
    copied = 0
    skipped: list[str] = []
    entries: list[tuple[bytes, str]] = list(virtual)
    for src, rel in files:
        try:
            entries.append((src.read_bytes(), rel))
        except OSError as exc:
            warnings.append(f"не прочитан {src}: {exc}")
    for data, rel in entries:
        reason = secret_reason(rel, data)
        if reason:
            skipped.append(f"{rel} ({reason})")
            continue
        dst = repo / rel
        if dst.exists() and dst.read_bytes() == data:
            continue
        if not dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
        copied += 1
    return {"copied": copied, "skipped": skipped}


def read_devices(repo: Path) -> dict:
    f = repo / REPO_DEVICES
    if not f.is_file():
        return {"schema": 1, "devices": {}}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        data.setdefault("devices", {})
        return data
    except (OSError, ValueError):
        return {"schema": 1, "devices": {}}


def update_device_entry(repo: Path, ident: dict, summary: dict, commit: str) -> dict:
    data = read_devices(repo)
    # Один физический хост = одна запись: одинаковый fingerprint с другим именем
    # не должен создавать фантомное устройство в реестре.
    old_id = ident["id"]
    canonical = next(
        (k for k, v in data["devices"].items() if k != old_id and v.get("fingerprint") == ident.get("fingerprint")),
        old_id,
    )
    if canonical != old_id:
        data["devices"].pop(old_id, None)
        stale = repo / REPO_STATE / f"{old_id}.json"
        if stale.exists():
            stale.unlink()
        ident["id"] = canonical
    roles = set(ident.get("roles", []))
    paths = detect_paths_for_roles(repo)
    if paths["opencode"]:
        roles.add("opencode")
    if paths["claude"]:
        roles.add("claude-code")
    if paths["homelab"]:
        roles.add("domovoy")
    entry = {
        "id": ident["id"],
        "name": ident["name"],
        "fingerprint": ident.get("fingerprint"),
        "os": ident["os"],
        "location": ident.get("location", "unknown"),
        "roles": sorted(roles),
        "last_sync_utc": utc_now(),
        "last_commit": commit,
        "counts": {
            "skills": summary["skills"],
            "agents": summary["agents"],
            "claude_skills": summary["claude_skills"],
        },
    }
    data["devices"][ident["id"]] = entry
    data["updated_utc"] = utc_now()
    data["device_count"] = len(data["devices"])
    target = repo / REPO_DEVICES
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    state_file = repo / REPO_STATE / f"{ident['id']}.json"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(entry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data


def detect_paths_for_roles(repo: Path) -> dict[str, bool]:
    """Какие категории агентских данных реально присутствуют в этом репозитории."""
    return {
        "opencode": (repo / REPO_SKILLS).is_dir() or (repo / REPO_AGENTS).is_dir(),
        "claude": (repo / REPO_CLAUDE).is_dir(),
        "homelab": (repo / REPO_MEMORY / "LESSONS.md").is_file(),
    }


def commit_and_push(repo: Path, message: str) -> str:
    existing = [p for p in MANAGED_REPO_PATHS if (repo / p).exists()]
    if existing:
        run(["git", "-C", str(repo), "add", "--"] + existing)
    staged = run(["git", "-C", str(repo), "diff", "--cached", "--name-only"]).stdout.splitlines()
    for rel in staged:
        p = repo / rel
        if p.is_file():
            reason = secret_reason(rel, p.read_bytes())
            if reason:
                run(["git", "-C", str(repo), "reset", "--", rel], check=False)
                raise RuntimeError(f"секрет в индексе ({reason}): {rel} — публикация прервана")
    if run(["git", "-C", str(repo), "diff", "--cached", "--quiet"], check=False).returncode == 0:
        return run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"]).stdout.strip()
    run(["git", "-C", str(repo), "commit", "-m", message])
    run(["git", "-C", str(repo), "push", "origin", "HEAD:refs/heads/main"])
    return run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"]).stdout.strip()


def backup_local(path: Path, state: Path) -> Path | None:
    if not path.exists():
        return None
    bak_root = state / "backups" / utc_now().replace(":", "-")
    dst = bak_root / path.name
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dst)
    return dst


def apply_tree(repo_root: Path, repo_rel: str, local_root: Path, state: Path, stats: dict) -> None:
    src = repo_root / repo_rel
    if not src.is_dir():
        return
    for p, rel in iter_files(src):
        reason = secret_reason(f"{repo_rel}/{rel}", p.read_bytes())
        if reason:
            stats["skipped"].append(f"{repo_rel}/{rel} ({reason})")
            continue
        dst = local_root / rel
        if dst.exists() and dst.read_bytes() == p.read_bytes():
            continue
        if dst.exists():
            backup_local(dst, state)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        stats["updated"] += 1


def apply_file(repo_root: Path, repo_rel: str, local_dst: Path, state: Path, stats: dict, *, only_if_missing: bool = False) -> None:
    src = repo_root / repo_rel
    if not src.is_file():
        return
    data = src.read_bytes()
    reason = secret_reason(repo_rel, data)
    if reason:
        stats["skipped"].append(f"{repo_rel} ({reason})")
        return
    if local_dst.exists():
        if only_if_missing or local_dst.read_bytes() == data:
            return
        backup_local(local_dst, state)
    local_dst.parent.mkdir(parents=True, exist_ok=True)
    local_dst.write_bytes(data)
    stats["updated"] += 1


def do_pull(repo: Path, paths: dict[str, Path], args, ident: dict) -> dict:
    stats: dict = {"updated": 0, "skipped": []}
    apply_tree(repo, REPO_SKILLS.as_posix(), paths["opencode"] / "skills", paths["state"], stats)
    apply_tree(repo, REPO_AGENTS.as_posix(), paths["opencode"] / "agents", paths["state"], stats)
    apply_file(repo, (REPO_CLAUDE / "CLAUDE.md").as_posix(), paths["claude"] / "CLAUDE.md", paths["state"], stats)
    for sub in ("agents", "skills", "commands"):
        apply_tree(repo, (REPO_CLAUDE / sub).as_posix(), paths["claude"] / sub, paths["state"], stats)
    if args.apply_memory:
        apply_file(repo, (REPO_MEMORY / "LESSONS.md").as_posix(),
                   paths["homelab"] / "self_improve" / "LESSONS.md", paths["state"], stats)
        apply_file(repo, (REPO_MEMORY / "openchamber-memory.json").as_posix(),
                   paths["openchamber"] / "memory.json", paths["state"], stats)
        apply_file(repo, (REPO_MEMORY / "preferences.json").as_posix(),
                   paths["openchamber"] / "preferences.json", paths["state"], stats)
        # homelab.json содержит активную локацию устройства — не перезаписываем,
        # только создаём при отсутствии.
        apply_file(repo, (REPO_MEMORY / "homelab.json").as_posix(),
                   paths["homelab"] / "homelab.json", paths["state"], stats, only_if_missing=True)
    if args.apply_templates:
        apply_file(repo, (REPO_TEMPLATES / "opencode.json").as_posix(),
                   paths["opencode"] / "opencode.json", paths["state"], stats)
        apply_file(repo, (REPO_TEMPLATES / "claude-settings.json").as_posix(),
                   paths["claude"] / "settings.json", paths["state"], stats)
    devices = read_devices(repo)
    # Локальная копия реестра, чтобы устройства видели друг друга даже без сети.
    reg = paths["state"] / "devices.json"
    reg.write_text(json.dumps(devices, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"ok": True, "updated": stats["updated"], "skipped": stats["skipped"],
            "devices_seen": len(devices["devices"]), "commit": run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"]).stdout.strip()}


def do_push(repo: Path, paths: dict[str, Path], args, ident: dict) -> dict:
    files, virtual, warnings = collect_local(paths)
    copied = copy_into_repo(repo, files, virtual, warnings, dry_run=args.dry_run)
    if args.dry_run:
        return {"ok": True, "dry_run": True, "files_scanned": len(files) + len(virtual),
                "would_copy": copied["copied"], "skipped": copied["skipped"], "warnings": warnings}
    counts = {
        "skills": len(list((paths["opencode"] / "skills").glob("*/SKILL.md"))) if (paths["opencode"] / "skills").is_dir() else 0,
        "agents": len(list((paths["opencode"] / "agents").glob("*.md"))) if (paths["opencode"] / "agents").is_dir() else 0,
        "claude_skills": len(list((paths["claude"] / "skills").glob("*/SKILL.md"))) if (paths["claude"] / "skills").is_dir() else 0,
    }
    # Реестр обновляем до коммита, чтобы хэш коммита был в записи устройства.
    devices = update_device_entry(repo, ident, counts, "pending")
    (paths["state"] / "device.json").write_text(json.dumps(ident, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    commit = commit_and_push(repo, f"sync: {ident['id']} ({ident['os']}) {utc_now()}")
    devices["devices"][ident["id"]]["last_commit"] = commit
    (repo / REPO_DEVICES).write_text(json.dumps(devices, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    # Отдельный коммит только если хэш реально изменился (обычно нет).
    if run(["git", "-C", str(repo), "diff", "--quiet", "--", REPO_DEVICES.as_posix()], check=False).returncode != 0:
        commit_and_push(repo, f"sync: registry {ident['id']} {commit}")
    state_file = paths["state"] / "state.json"
    state_file.write_text(json.dumps({
        "last_push_utc": utc_now(), "device": ident["id"], "commit": commit,
        "files_scanned": len(files) + len(virtual), "copied": copied["copied"],
        "skipped": copied["skipped"], "warnings": warnings,
        "devices_seen": len(devices["devices"]),
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "device": ident["id"], "commit": commit, "copied": copied["copied"],
            "skipped": copied["skipped"], "warnings": warnings, "devices_seen": len(devices["devices"])}


def do_status(repo: Path | None, paths: dict[str, Path], ident: dict, remote: str) -> dict:
    files, virtual, warnings = collect_local(paths)
    local_state = paths["state"] / "state.json"
    last = {}
    if local_state.is_file():
        try:
            last = json.loads(local_state.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    devices = read_devices(repo) if repo and repo.is_dir() else {}
    return {
        "ok": True,
        "device": {"id": ident["id"], "name": ident["name"], "os": ident["os"], "location": ident["location"]},
        "remote": remote,
        "paths": {k: str(v) for k, v in paths.items()},
        "local_files": len(files) + len(virtual),
        "warnings": warnings,
        "last_push": last,
        "remote_devices": devices.get("devices", {}),
        "dry_run": repo is None,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["status", "push", "pull", "sync", "devices"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--remote", default=DEFAULT_REMOTE)
    ap.add_argument("--repo", help="локальный рабочий клон (по умолчанию homelab/github-domovoy или state/agent-sync-repo)")
    ap.add_argument("--device-name", help="стабильное имя устройства в реестре")
    ap.add_argument("--location", help="локация устройства (apartment/dacha/...)")
    ap.add_argument("--opencode-home")
    ap.add_argument("--claude-home")
    ap.add_argument("--openchamber-home")
    ap.add_argument("--homelab-home")
    ap.add_argument("--state-home")
    ap.add_argument("--apply-memory", action="store_true", help="при pull обновлять общую память (LESSONS, memory.json, preferences)")
    ap.add_argument("--apply-templates", action="store_true", help="при pull применять очищенные шаблоны конфигов")
    args = ap.parse_args()

    paths = detect_paths(args)
    ident = load_identity(args, paths)
    repo = repo_path(args, paths)
    remote_reachable = False
    try:
        remote_reachable = run(["git", "ls-remote", "--heads", args.remote], check=False).returncode == 0
    except Exception:
        remote_reachable = False

    try:
        if args.command == "devices":
            data = read_devices(repo) if repo.is_dir() else {}
            if not data and remote_reachable and not args.dry_run:
                with RepoLock(repo):
                    ensure_repo(args.remote, repo, False)
                data = read_devices(repo)
            devices = data.get("devices", {})
            print(f"Устройств в реестре: {len(devices)} (источник: {repo})")
            for d in sorted(devices.values(), key=lambda x: x.get("last_sync_utc", ""), reverse=True):
                print(f"  {d['id']:<24} {d.get('os','?'):<8} {d.get('location','?'):<10} "
                      f"{d.get('last_sync_utc','?')}  roles={','.join(d.get('roles', []))}")
            return 0

        if args.command == "status":
            payload = do_status(None if args.dry_run else (repo if repo.is_dir() else None), paths, ident, args.remote)
            payload["remote_reachable"] = remote_reachable
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0

        if not remote_reachable:
            raise RuntimeError(f"нет доступа к {args.remote} (проверьте SSH-ключ и сеть)")

        with RepoLock(repo):
            if args.dry_run:
                prepared = None
            else:
                prepared = ensure_repo(args.remote, repo, False)

            if args.command == "pull":
                if args.dry_run:
                    payload = {"ok": True, "dry_run": True,
                               "plan": f"fetch + pull --ff-only из {args.remote}, затем скопировать навыки/агентов/память с бэкапом перезаписываемых файлов"}
                else:
                    payload = do_pull(prepared, paths, args, ident)
            elif args.command == "push":
                payload = do_push(repo if args.dry_run else prepared, paths, args, ident)
            else:  # sync = pull + push
                if args.dry_run:
                    payload = {"ok": True, "dry_run": True, "plan": "pull (принять изменения), затем push (отдать свои)"}
                else:
                    pulled = do_pull(prepared, paths, args, ident)
                    pushed = do_push(prepared, paths, args, ident)
                    payload = {"ok": True, "pull": pulled, "push": pushed}

        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if payload.get("ok", False) else 1
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": str(exc)[:400]}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
