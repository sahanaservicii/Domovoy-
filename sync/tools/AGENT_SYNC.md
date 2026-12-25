# Асинхронная синхронизация агентов между устройствами

Общая память и конфиги для **OpenCode + Claude Code + Домового/homelab** на Windows,
Android и Home Assistant. Хранилище — приватный GitHub-репозиторий
`git@github.com:sahanaservicii/Domovoy-.git`, ветка `main`.
Инструмент: `homelab/agent_sync.py` (Python 3.8+ stdlib + `git`, без внешних пакетов).

Устройства не требуют прямой связи друг с другом: каждое делаёт `pull` (принимает
изменения) и `push` (отдаёт свои), а реестр `sync/devices.json` показывает, какие
устройства уже синхронизировались, их ОС, локацию, роли и состав знаний.

## Что синхронизируется

| В репозитории | Локально | Назначение |
|---|---|---|
| `.config/opencode/skills/` | `~/.config/opencode/skills/` | навыки OpenCode/Домового (объединение со всех устройств) |
| `.config/opencode/agents/` | `~/.config/opencode/agents/` | агенты OpenCode |
| `.claude/{CLAUDE.md,agents,skills,commands}` | `~/.claude/…` | память и навыки Claude Code |
| `sync/memory/LESSONS.md` | `homelab/self_improve/LESSONS.md` | банк уроков Домового |
| `sync/memory/openchamber-memory.json`, `preferences.json` | `~/.config/openchamber/…` | память и предпочтения OpenChamber |
| `sync/memory/homelab.json` | `homelab/homelab.json` | инвентарь локаций (только создаётся, если файла нет) |
| `sync/templates/*` | не применяется автоматически | очищенные от ключей шаблоны `opencode.json` / `settings.json` |
| `sync/devices.json`, `sync/state/*.json` | `~/.local/share/agent-sync/devices.json` | реестр устройств |
| `sync/tools/agent_sync.py`, `AGENT_SYNC.md` | клон репозитория | сам инструмент и инструкция для новых устройств |

**Никогда не синхронизируются:** `secrets/`, `.env`, `~/.ssh`, токены, ключи,
`github-auth.json`, `jwt-secret`, базы сессий (`*.sqlite`, `*.db`), `opencode.db`.
Фильтр работает по имени и содержимому; при обнаружении ключа/токена файл
пропускается, а коммит прерывается. `opencode.json` и `settings.json` публикуются
только в виде JSON без полей `apiKey`/`token`/`password`/`secret`.

## Команды

```bash
cd /root/workspace/homelab
python3 agent_sync.py status                       # состояние, пути, устройства
python3 agent_sync.py devices                      # реестр всех устройств
python3 agent_sync.py sync --device-name <имя> --location <apartment|dacha>
python3 agent_sync.py push --dry-run                # план без записи
python3 agent_sync.py pull --apply-memory           # принять изменения + общую память
python3 agent_sync.py pull --apply-templates        # применить шаблоны конфигов (осторожно)
```

`sync` = `pull` → `push`. Перед перезаписью локального файла его копия сохраняется
в `~/.local/share/agent-sync/backups/<время>/`. Локальные только файлы не удаляются.
По умолчанию `pull` обновляет навыки, агентов и `CLAUDE.md`; `--apply-memory`
дополнительно обновляет `LESSONS.md`, `memory.json`, `preferences.json`.

Пути переопределяются флагами (`--opencode-home`, `--claude-home`,
`--openchamber-home`, `--homelab-home`, `--state-home`, `--repo`, `--remote`)
или переменными `OPENCODE_CONFIG_HOME`, `CLAUDE_CONFIG_DIR`,
`OPENCHAMBER_CONFIG_HOME`, `AGENT_SYNC_HOME`.

## Настройка на устройстве

Требуется: Python 3 и `git`, SSH-ключ с доступом к приватному `Domovoy-`.
Секреты хранятся **только локально** на каждом устройстве, в репозиторий не попадают.

⚠ **Каждый блок выполняется на своей ОС, по отдельности.** Блок PowerShell
（`%`/`$env:`) нельзя вставлять в bash/Linux — там `$env:USERPROFILE`
превращается в `:USERPROFILE` и создаётся лишний каталог. Одновременный запуск
блоков «Android» и «Home Assistant» на одном хосте не создаёт фантомные записи
в реестре (записи дедуплицируются по аппаратному отпечатку), но такие команды
не настраивают реальные телефон/HA.

### Linux / Home Assistant (SSH в хост или контейнер аддона)

```bash
python3 -V && git --version
# если ключа ещё нет:
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_domovoy -N ""
# публичный ключ ~/.ssh/id_ed25519_domovoy.pub добавить в GitHub → Settings → SSH keys
git clone git@github.com:sahanaservicii/Domovoy-.git /opt/domovoy-sync
python3 /opt/domovoy-sync/sync/tools/agent_sync.py sync --device-name ha-dacha --location dacha \
  --repo /opt/domovoy-sync --homelab-home /config
```

Для Home Assistant путь к конфигу OpenCode/Claude обычно другой — проверьте
фактический `$HOME` внутри аддона и передайте `--opencode-home` / `--claude-home`.
Еженедельная задача `github_sync.py` использует тот же клон на сервере;
`agent_sync.py` защищён блокировкой `.agent-sync.lock` и не трогает чужие
незакоммиченные изменения.

### Windows (Git for Windows + Python 3) — только в PowerShell, не в bash

```powershell
python --version; git --version
ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\id_ed25519_domovoy"
type "$env:USERPROFILE\.ssh\id_ed25519_domovoy.pub"  # добавить в GitHub
git clone git@github.com:sahanaservicii/Domovoy-.git "$env:USERPROFILE\domovoy-sync"
python "$env:USERPROFILE\domovoy-sync\sync\tools\agent_sync.py" sync `
  --device-name win-pc --location apartment `
  --repo "$env:USERPROFILE\domovoy-sync"
```

Планировщик задач: «Создать задачу» → запуск `pythonw.exe` или `python.exe` с
аргументами `…\agent_sync.py sync --device-name win-pc --location apartment`,
триггер «При входе в систему» + повтор каждые 30 минут.

### Android / Termux

```bash
pkg install git python
termux-setup-storage
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_domovoy -N ""
cat ~/.ssh/id_ed25519_domovoy.pub   # добавить в GitHub
git clone git@github.com:sahanaservicii/Domovoy-.git ~/domovoy-sync
python3 ~/domovoy-sync/sync/tools/agent_sync.py sync --device-name phone --location apartment \
  --repo ~/domovoy-sync
```

cron (`crontab -e`, если установлен `termux-cron`):
```
*/30 * * * * python3 ~/domovoy-sync/sync/tools/agent_sync.py sync --device-name phone --location apartment >> ~/agent-sync.log 2>&1
```

### Регулярный запуск на сервере (OpenChamber / cron)

```
*/30 * * * * cd /root/workspace/homelab && python3 agent_sync.py sync --device-name domovoy-server --location dacha
```

## Проверка результата

```bash
python3 homelab/tests/test_agent_sync.py     # изолированный тест на локальном bare-репо
python3 agent_sync.py devices                # все устройства видны друг другу
git -C homelab/github-domovoy log --oneline -3
git -C homelab/github-domovoy ls-tree -r --name-only origin/main | grep -Ei 'secret|\.env|token|\.key'  # пусто
```

## Откат

Удалить расписание, ключ доступа к репозиторию и рабочий клон; в `Domovoy-`
нужные коммиты откатываются `git revert`. Локальные файлы, изменённые при `pull`,
восстанавливаются из `~/.local/share/agent-sync/backups/<время>/`.
