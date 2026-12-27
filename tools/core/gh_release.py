# -*- coding: utf-8 -*-
import json
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

from core.locres import parse
from core.pak import load_config, save_config

REPO_OWNER = "bylka882-png"
REPO_NAME = "MysRu"


def _short(text: str, limit: int = 85) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rstrip() + "…"


def _parse_ver_tuple(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", tag)
    return tuple(map(int, nums)) if nums else (0,)


def _get_last_tag(root_dir: Path, exclude_version: str | None = None) -> str | None:
    subprocess.run(
        ["git", "-C", str(root_dir), "fetch", "--tags", "--quiet"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    res = subprocess.run(
        ["git", "-C", str(root_dir), "tag"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if res.returncode != 0:
        return None
    excl = exclude_version.lstrip("vV") if exclude_version else None
    tags = [
        t.strip()
        for t in res.stdout.splitlines()
        if t.strip() and t.strip().lstrip("vV") != excl
    ]
    if not tags:
        return None
    return max(tags, key=_parse_ver_tuple)


def _get_json_at_ref(root_dir: Path, ref: str, rel_path: str) -> dict[str, str]:
    res = subprocess.run(
        ["git", "-C", str(root_dir), "show", f"{ref}:{rel_path}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if res.returncode != 0 or not res.stdout.strip():
        return {}
    try:
        return json.loads(res.stdout)
    except json.JSONDecodeError:
        return {}


def _get_prev_release_json(root_dir: Path, current_version: str) -> tuple[str | None, dict[str, str]]:
    ru_dir = root_dir / "texts" / "ru"
    if not ru_dir.is_dir():
        return None, {}

    cur_clean = current_version.lstrip("vV")
    candidates = []
    for d in ru_dir.iterdir():
        if d.is_dir():
            m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", d.name)
            if m and d.name.lstrip("vV") != cur_clean:
                json_file = d / "ru_texts.json"
                if json_file.is_file():
                    candidates.append((tuple(map(int, m.groups())), d.name, json_file))

    if not candidates:
        return None, {}

    _, prev_name, prev_file = sorted(candidates)[-1]
    try:
        return prev_name, json.loads(prev_file.read_text(encoding="utf-8"))
    except Exception:
        return None, {}


def _locres_to_dict(locres_path: Path) -> dict[str, str]:
    _, _, _, _, _, strings = parse(locres_path)
    return {str(i): s for i, (s, _, _) in enumerate(strings)}


def get_version_changes(
    root_dir: Path,
    version: str,
    current_json_path: Path,
    locres_path: Path | None = None,
) -> tuple[str | None, list[tuple[str, str, str]]]:
    if locres_path and locres_path.is_file():
        current_data = _locres_to_dict(locres_path)
    elif current_json_path.is_file():
        current_data = json.loads(current_json_path.read_text(encoding="utf-8"))
    else:
        current_data = {}

    base_ref = _get_last_tag(root_dir, exclude_version=version)
    old_data = _get_json_at_ref(root_dir, base_ref, "texts/ru_texts.json") if base_ref else {}

    if not old_data:
        base_ref, old_data = _get_prev_release_json(root_dir, version)

    changes = []
    if current_data and old_data:
        for k, new_val in current_data.items():
            old_val = old_data.get(k)
            if old_val is not None and old_val != new_val:
                changes.append((k, old_val, new_val))

    return base_ref, changes


def build_release_notes(
    root_dir: Path,
    version: str,
    commit_msg: str,
    current_json_path: Path,
    locres_path: Path | None = None,
) -> str:
    last_tag, changes = get_version_changes(
        root_dir=root_dir,
        version=version,
        current_json_path=current_json_path,
        locres_path=locres_path,
    )

    lines = [
        f"# Mysteria \\~Occult Shadows\\~ — Русификатор {version}",
        "",
    ]

    if commit_msg:
        lines.append(commit_msg)
        lines.append("")

    if changes:
        lines.append(f"### Что изменилось (обновлено строк: {len(changes)})")
        lines.append("")
        max_items = 40
        for k, old_v, new_v in changes[:max_items]:
            lines.append(f"- **#{k}:** «{_short(old_v)}» → «{_short(new_v)}»")
        if len(changes) > max_items:
            lines.append(f"- *…и ещё {len(changes) - max_items} строк.*")
        lines.append("")
    elif last_tag:
        lines.append("### Что изменилось")
        lines.append("")
        lines.append(f"- Обновление пакета относительно версии `{last_tag}`.")
        lines.append("")

    lines.extend([
        "### Установка",
        "",
        "1. Откройте папку `Mystria\\Content\\Paks\\` в каталоге игры и создайте внутри папку `~mods`.",
        "2. Скопируйте скачанный `Mystria-WindowsNoEditor_Ru_P.pak` в `~mods`.",
        "3. Скопируйте оригинальный `Mystria-WindowsNoEditor.sig` из `Paks\\` в `~mods` и переименуйте его в `Mystria-WindowsNoEditor_Ru_P.sig`.",
        "4. Запустите игру и выберите русский язык в настройках.",
    ])

    return "\n".join(lines)


def get_github_token(config_path: Path) -> str | None:
    cfg = load_config(config_path)
    token = cfg.get("github_token", "").strip()
    if token:
        return token

    print("Для публикации релиза нужен GitHub Personal Access Token (с правом repo).")
    print("Создать: GitHub -> Settings -> Developer settings -> Personal access tokens -> Tokens (classic)")
    token = input("Вставьте токен (Enter = отмена): ").strip()
    if not token:
        return None

    cfg["github_token"] = token
    save_config(config_path, cfg)
    print(f"Токен сохранён в {config_path.name}.")
    return token


def _api_request(url: str, token: str, method: str = "GET", payload: dict | None = None) -> dict:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "MysRu-Release-Tool",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def publish_github_release(
    root_dir: Path,
    config_path: Path,
    version: str,
    commit_msg: str,
    current_json_path: Path,
    pak_path: Path,
    locres_path: Path | None = None,
) -> bool:
    if pak_path.name != "Mystria-WindowsNoEditor_Ru_P.pak" or not pak_path.is_file():
        print(f"[ОШИБКА] Не найден файл для загрузки: {pak_path}")
        return False

    tag_name = version.lstrip("vV")
    release_title = tag_name
    notes = build_release_notes(
        root_dir=root_dir,
        version=tag_name,
        commit_msg=commit_msg,
        current_json_path=current_json_path,
        locres_path=locres_path,
    )

    print("\n" + "-" * 60)
    print(f"Тег и название релиза: {tag_name}")
    print(f"Прикрепляемый файл:    {pak_path.name}")
    print("-" * 60)
    print(notes)
    print("-" * 60)

    ans = input("Опубликовать этот релиз на GitHub? [Y/n]: ").strip().lower()
    if ans and ans not in ("y", "yes", "д", "да"):
        print("Публикация релиза отменена.")
        return False

    token = get_github_token(config_path)
    if not token:
        print("Публикация отменена (нет токена).")
        return False

    host = "api." + "github.com"
    api_base = f"https://{host}/repos/{REPO_OWNER}/{REPO_NAME}/releases"
    try:
        print(f"Создание релиза {tag_name} на GitHub...")
        rel = _api_request(
            api_base,
            token=token,
            method="POST",
            payload={
                "tag_name": tag_name,
                "target_commitish": "main",
                "name": release_title,
                "body": notes,
                "draft": False,
                "prerelease": False,
            },
        )
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        print(f"[ОШИБКА GITHUB API {e.code}] {err_body}")
        return False

    upload_url_template = rel.get("upload_url", "")
    upload_url = re.sub(r"\{.*\}$", "", upload_url_template) + f"?name={pak_path.name}"

    print(f"Загрузка {pak_path.name} ({pak_path.stat().st_size / 1024:.1f} КБ)...")
    pak_bytes = pak_path.read_bytes()
    upload_req = urllib.request.Request(
        upload_url,
        data=pak_bytes,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/octet-stream",
            "User-Agent": "MysRu-Release-Tool",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(upload_req, timeout=60) as resp:
            asset_info = json.loads(resp.read().decode("utf-8"))
        print(f"Файл загружен: {asset_info.get('browser_download_url')}")
        print(f"Релиз опубликован: {rel.get('html_url')}")
        return True
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        print(f"[ОШИБКА ЗАГРУЗКИ ФАЙЛА {e.code}] {err_body}")
        return False
