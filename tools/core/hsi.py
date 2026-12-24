# -*- coding: utf-8 -*-
import difflib
import html
import json
import re
import subprocess
import webbrowser
from pathlib import Path


def highlight_word_diff(old_str: str, new_str: str) -> tuple[str, str]:
    old_tokens = re.split(r"(\s+)", old_str)
    new_tokens = re.split(r"(\s+)", new_str)

    matcher = difflib.SequenceMatcher(None, old_tokens, new_tokens)
    old_out, new_out = [], []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        old_chunk = html.escape("".join(old_tokens[i1:i2]))
        new_chunk = html.escape("".join(new_tokens[j1:j2]))

        if tag == "equal":
            old_out.append(old_chunk)
            new_out.append(new_chunk)
        elif tag == "delete":
            old_out.append(f"<del>{old_chunk}</del>")
        elif tag == "insert":
            new_out.append(f"<ins>{new_chunk}</ins>")
        elif tag == "replace":
            old_out.append(f"<del>{old_chunk}</del>")
            new_out.append(f"<ins>{new_chunk}</ins>")

    return "".join(old_out), "".join(new_out)


def parse_json_lines(lines: list[str]) -> dict[str, str]:
    result = {}
    for line in lines:
        line = line.strip().rstrip(",")
        if not line or line in ("{", "}"):
            continue
        try:
            parsed = json.loads("{" + line + "}")
            result.update(parsed)
        except json.JSONDecodeError:
            if ":" in line:
                k, v = line.split(":", 1)
                result[k.strip().strip('"')] = v.strip().strip('"')
    return result


def generate_history_html(target_file: Path | None = None, open_browser: bool = True) -> Path | None:
    if target_file is None:
        raw_path = input("Перетащите файл сюда или введите путь: ").strip().strip('"').strip("'")
        file_path = Path(raw_path).resolve()
    else:
        file_path = target_file.resolve()

    if not file_path.is_file():
        print(f"Ошибка: файл не найден -> {file_path}")
        return None

    git_root_res = subprocess.run(
        ["git", "-C", str(file_path.parent), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if git_root_res.returncode != 0:
        print("Ошибка: этот файл не находится внутри Git-репозитория.")
        return None

    repo_root = Path(git_root_res.stdout.strip())
    rel_path = file_path.relative_to(repo_root).as_posix()

    SEP_COMMIT = "===COMMIT_START==="
    SEP_DIFF = "===DIFF_START==="

    cmd = [
        "git", "-C", str(repo_root), "log", "--follow", "-p", "-U0",
        "--date=format:%Y-%m-%d %H:%M",
        f"--pretty=format:{SEP_COMMIT}%h|%H|%an|%ae|%ad|%s|%b{SEP_DIFF}",
        "--", rel_path,
    ]

    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print("Ошибка выполнения git log:", res.stderr)
        return None

    cards_html = []
    export_data = []
    commits = [c.strip() for c in res.stdout.split(SEP_COMMIT) if c.strip()]

    for raw_commit in commits:
        header_part, _, diff_part = raw_commit.partition(SEP_DIFF)
        parts = header_part.split("|", 6)

        short_hash = parts[0].strip()
        full_hash = parts[1].strip() if len(parts) > 1 else short_hash
        author_name = parts[2].strip() if len(parts) > 2 else ""
        author_email = parts[3].strip() if len(parts) > 3 else ""
        commit_date = parts[4].strip() if len(parts) > 4 else ""
        subject = parts[5].strip() if len(parts) > 5 else ""
        body = " ".join(parts[6].split()) if len(parts) > 6 else ""

        minus_lines, plus_lines = [], []
        for line in diff_part.splitlines():
            if line.startswith(("--- ", "+++ ", "diff --git", "index ", "@@ ")):
                continue
            if line.startswith("-"):
                minus_lines.append(line[1:])
            elif line.startswith("+"):
                plus_lines.append(line[1:])

        old_dict = parse_json_lines(minus_lines)
        new_dict = parse_json_lines(plus_lines)
        all_keys = list(dict.fromkeys(list(old_dict.keys()) + list(new_dict.keys())))

        is_huge_initial = len(all_keys) > 150 and not old_dict
        items_html = []
        commit_changes = []

        for key in all_keys:
            k_esc = html.escape(key)
            if key in old_dict and key in new_dict:
                if old_dict[key] == new_dict[key]:
                    continue
                old_h, new_h = highlight_word_diff(old_dict[key], new_dict[key])
                items_html.append(f"""
                <div class="entry">
                    <div class="key-badge">#{k_esc}</div>
                    <div class="diff-box">
                        <div class="old-val"><span class="label">Было:</span> {old_h}</div>
                        <div class="new-val"><span class="label">Стало:</span> {new_h}</div>
                    </div>
                </div>""")
                commit_changes.append({"type": "mod", "key": key, "old": old_dict[key], "new": new_dict[key]})
            elif key in old_dict:
                old_h = html.escape(old_dict[key])
                items_html.append(f"""
                <div class="entry">
                    <div class="key-badge del-badge">#{k_esc} (удалено)</div>
                    <div class="diff-box">
                        <div class="old-val">{old_h}</div>
                    </div>
                </div>""")
                commit_changes.append({"type": "del", "key": key, "old": old_dict[key], "new": None})
            else:
                new_h = html.escape(new_dict[key])
                items_html.append(f"""
                <div class="entry">
                    <div class="key-badge add-badge">#{k_esc} (добавлено)</div>
                    <div class="diff-box">
                        <div class="new-val">{new_h}</div>
                    </div>
                </div>""")
                commit_changes.append({"type": "add", "key": key, "old": None, "new": new_dict[key]})

        export_data.append({
            "shortHash": short_hash,
            "fullHash": full_hash,
            "author": author_name,
            "email": author_email,
            "date": commit_date,
            "subject": subject,
            "body": body,
            "isInitial": is_huge_initial,
            "changes": commit_changes,
        })

        if not items_html:
            content_block = '<div class="empty-note">Нет текстовых изменений</div>'
        elif is_huge_initial:
            content_block = f'<details><summary>Показать все добавленные строки ({len(items_html)} шт.)</summary>{"".join(items_html)}</details>'
        else:
            content_block = "".join(items_html)

        desc_html = f'<div class="commit-desc">{html.escape(body)}</div>' if body else ""
        cards_html.append(f"""
        <section class="commit-card">
            <div class="commit-header">
                <span class="hash">{html.escape(short_hash)}</span>
                <span class="title">{html.escape(subject)}</span>
                <span class="meta">{html.escape(author_name)} • {html.escape(commit_date)}</span>
                <span class="count">{len(items_html)} изм.</span>
            </div>
            {desc_html}
            <div class="entries">{content_block}</div>
        </section>""")

    json_payload = json.dumps(export_data, ensure_ascii=False).replace("</", "<\\/")

    full_html = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<title>История изменений: {html.escape(file_path.name)}</title>
<style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0d1117; color: #c9d1d9; max-width: 1000px; margin: 0 auto; padding: 24px; line-height: 1.5; }}
    .top-bar {{ position: sticky; top: 0; background: #0d1117; padding: 12px 0; border-bottom: 1px solid #30363d; margin-bottom: 24px; z-index: 10; display: flex; gap: 12px; align-items: center; }}
    input#search {{ flex: 1; padding: 10px 14px; border-radius: 6px; border: 1px solid #30363d; background: #161b22; color: #fff; font-size: 15px; }}
    .btn {{ background: #238636; color: #fff; border: none; padding: 10px 16px; border-radius: 6px; font-size: 14px; font-weight: 600; cursor: pointer; white-space: nowrap; }}
    .btn:hover {{ background: #2ea043; }}
    .btn-secondary {{ background: #21262d; color: #c9d1d9; border: 1px solid #30363d; }}
    .btn-secondary:hover {{ background: #30363d; }}
    .commit-card {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; margin-bottom: 20px; padding: 16px 20px; }}
    .commit-header {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
    .hash {{ font-family: monospace; background: #21262d; color: #58a6ff; padding: 3px 8px; border-radius: 5px; font-size: 13px; }}
    .title {{ font-weight: 600; font-size: 17px; color: #f0f6fc; }}
    .meta {{ font-size: 12px; color: #8b949e; }}
    .count {{ margin-left: auto; font-size: 12px; color: #8b949e; background: #21262d; padding: 2px 8px; border-radius: 10px; }}
    .commit-desc {{ color: #8b949e; font-size: 14px; margin-top: 6px; }}
    .entries {{ margin-top: 14px; display: flex; flex-direction: column; gap: 12px; }}
    .entry {{ display: flex; gap: 12px; align-items: flex-start; border-top: 1px solid #21262d; padding-top: 12px; }}
    .key-badge {{ font-family: monospace; font-size: 12px; background: #1f242c; color: #79c0ff; padding: 3px 7px; border-radius: 4px; min-width: 52px; text-align: center; flex-shrink: 0; }}
    .diff-box {{ flex: 1; white-space: pre-wrap; word-break: break-word; font-size: 14px; }}
    .old-val {{ background: rgba(248, 81, 73, 0.1); border-left: 3px solid #f85149; padding: 6px 10px; border-radius: 0 4px 4px 0; margin-bottom: 4px; }}
    .new-val {{ background: rgba(46, 160, 67, 0.1); border-left: 3px solid #3fb950; padding: 6px 10px; border-radius: 0 4px 4px 0; }}
    .label {{ font-weight: 600; font-size: 12px; text-transform: uppercase; opacity: 0.75; margin-right: 4px; }}
    del {{ background: rgba(248, 81, 73, 0.35); color: #ffdcd7; text-decoration: none; border-radius: 3px; padding: 0 2px; }}
    ins {{ background: rgba(46, 160, 67, 0.35); color: #aff5b4; text-decoration: none; border-radius: 3px; padding: 0 2px; }}
    .empty-note {{ color: #8b949e; font-style: italic; font-size: 14px; }}
    summary {{ cursor: pointer; color: #58a6ff; font-weight: 500; }}
    .modal-backdrop {{ display: none; position: fixed; inset: 0; background: rgba(0, 0, 0, 0.7); z-index: 100; align-items: center; justify-content: center; }}
    .modal-backdrop.open {{ display: flex; }}
    .modal {{ background: #161b22; border: 1px solid #30363d; border-radius: 10px; width: 460px; max-width: 92vw; padding: 20px 24px; box-shadow: 0 12px 32px rgba(0,0,0,0.6); }}
    .modal h3 {{ margin: 0 0 14px; color: #f0f6fc; font-size: 18px; }}
    .opt-group {{ margin-bottom: 14px; padding-bottom: 12px; border-bottom: 1px solid #21262d; }}
    .opt-group-title {{ font-size: 12px; text-transform: uppercase; color: #8b949e; margin-bottom: 8px; font-weight: 600; }}
    .opt-item {{ display: flex; align-items: center; gap: 8px; margin-bottom: 6px; cursor: pointer; font-size: 14px; user-select: none; }}
    .opt-item input {{ accent-color: #238636; width: 16px; height: 16px; cursor: pointer; }}
    .modal-actions {{ display: flex; justify-content: flex-end; gap: 10px; margin-top: 16px; }}
</style>
</head>
<body>
    <div class="top-bar">
        <input type="text" id="search" placeholder="Поиск по номеру строки (#576), слову или названию коммита..." oninput="filterHistory()">
        <span id="stats" style="font-size: 13px; color: #8b949e;">Коммитов: {len(cards_html)}</span>
        <button class="btn" onclick="openExportModal()">Экспорт в TXT</button>
    </div>

    <div id="container">{"".join(cards_html)}</div>

    <div class="modal-backdrop" id="exportModal" onclick="if(event.target===this) closeExportModal()">
        <div class="modal">
            <h3>Настройки экспорта в TXT</h3>
            <div class="opt-group">
                <div class="opt-group-title">Шапка коммита</div>
                <label class="opt-item"><input type="checkbox" id="optHash" checked> Хеш коммита (сокращённый)</label>
                <label class="opt-item"><input type="checkbox" id="optFullHash"> Полный SHA-1 хеш (40 символов)</label>
                <label class="opt-item"><input type="checkbox" id="optTitle" checked> Название коммита (заголовок)</label>
                <label class="opt-item"><input type="checkbox" id="optDesc" checked> Описание коммита (тело)</label>
                <label class="opt-item"><input type="checkbox" id="optAuthor"> Имя автора</label>
                <label class="opt-item"><input type="checkbox" id="optEmail"> Email автора</label>
                <label class="opt-item"><input type="checkbox" id="optDate"> Дата и время коммита</label>
                <label class="opt-item"><input type="checkbox" id="optCount"> Счётчик количества правок</label>
            </div>
            <div class="opt-group">
                <div class="opt-group-title">Изменения в тексте</div>
                <label class="opt-item"><input type="checkbox" id="optChanges" checked onchange="toggleSubOpts()"> Включать сами изменения</label>
                <label class="opt-item" style="margin-left: 20px;"><input type="checkbox" id="optKeys" checked> Номер / ключ строки (#108)</label>
                <label class="opt-item" style="margin-left: 20px;"><input type="checkbox" id="optOld" checked> Старый текст (Было / -)</label>
                <label class="opt-item" style="margin-left: 20px;"><input type="checkbox" id="optNew" checked> Новый текст (Стало / +)</label>
            </div>
            <div class="opt-group" style="border-bottom: none; margin-bottom: 0; padding-bottom: 0;">
                <div class="opt-group-title">Фильтры и формат</div>
                <label class="opt-item"><input type="checkbox" id="optSkipInitial" checked> Пропустить первый коммит (инициализация на 2000+ строк)</label>
                <label class="opt-item"><input type="checkbox" id="optSkipEmpty" checked> Пропускать коммиты без правок (например, update)</label>
                <label class="opt-item"><input type="checkbox" id="optOnlyVisible"> Экспортировать только отфильтрованные поиском</label>
                <label class="opt-item"><input type="checkbox" id="optSep" checked> Разделительная черта между коммитами</label>
            </div>
            <div class="modal-actions">
                <button class="btn btn-secondary" onclick="closeExportModal()">Отмена</button>
                <button class="btn" onclick="runExport()">Скачать history_p.txt</button>
            </div>
        </div>
    </div>

<script>
const HISTORY_DATA = {json_payload};

function filterHistory() {{
    const q = document.getElementById('search').value.toLowerCase();
    document.querySelectorAll('.commit-card').forEach((card, idx) => {{
        const headerMatch = card.querySelector('.commit-header').innerText.toLowerCase().includes(q);
        let visibleEntries = 0;
        card.querySelectorAll('.entry').forEach(entry => {{
            const match = headerMatch || entry.innerText.toLowerCase().includes(q);
            entry.style.display = match ? 'flex' : 'none';
            if (match) visibleEntries++;
        }});
        const isVisible = (headerMatch || visibleEntries > 0);
        card.style.display = isVisible ? 'block' : 'none';
        card.dataset.visible = isVisible ? '1' : '0';
    }});
}}

function openExportModal() {{ document.getElementById('exportModal').classList.add('open'); }}
function closeExportModal() {{ document.getElementById('exportModal').classList.remove('open'); }}

function toggleSubOpts() {{
    const enabled = document.getElementById('optChanges').checked;
    ['optKeys', 'optOld', 'optNew'].forEach(id => {{
        document.getElementById(id).disabled = !enabled;
    }});
}}

function runExport() {{
    const cfg = {{
        hash: document.getElementById('optHash').checked,
        fullHash: document.getElementById('optFullHash').checked,
        title: document.getElementById('optTitle').checked,
        desc: document.getElementById('optDesc').checked,
        author: document.getElementById('optAuthor').checked,
        email: document.getElementById('optEmail').checked,
        date: document.getElementById('optDate').checked,
        count: document.getElementById('optCount').checked,
        changes: document.getElementById('optChanges').checked,
        keys: document.getElementById('optKeys').checked,
        oldVal: document.getElementById('optOld').checked,
        newVal: document.getElementById('optNew').checked,
        skipInitial: document.getElementById('optSkipInitial').checked,
        skipEmpty: document.getElementById('optSkipEmpty').checked,
        onlyVisible: document.getElementById('optOnlyVisible').checked,
        sep: document.getElementById('optSep').checked
    }};

    const cards = document.querySelectorAll('.commit-card');
    const blocks = [];

    HISTORY_DATA.forEach((c, idx) => {{
        if (cfg.onlyVisible && cards[idx] && cards[idx].dataset.visible === '0') return;
        if (cfg.skipInitial && c.isInitial) return;
        if (cfg.skipEmpty && c.changes.length === 0) return;

        const headerParts = [];
        if (cfg.fullHash) headerParts.push(c.fullHash);
        else if (cfg.hash) headerParts.push(c.shortHash);

        if (cfg.title && c.subject) headerParts.push(c.subject);
        if (cfg.desc && c.body) headerParts.push(c.body);

        const metaParts = [];
        if (cfg.author && c.author) metaParts.push(c.author);
        if (cfg.email && c.email) metaParts.push(`<${{c.email}}>`);
        if (cfg.date && c.date) metaParts.push(c.date);
        if (cfg.count) metaParts.push(`[изм: ${{c.changes.length}}]`);

        let lines = [];
        if (headerParts.length > 0) lines.push(headerParts.join(' - '));
        if (metaParts.length > 0) lines.push(metaParts.join(' | '));

        if (cfg.changes) {{
            if (c.changes.length === 0) {{
                lines.push('(нет текстовых изменений)');
            }} else {{
                c.changes.forEach(ch => {{
                    const prefix = cfg.keys ? `[#${{ch.key}}] ` : '';
                    if (ch.type === 'mod') {{
                        if (cfg.oldVal) lines.push(`${{prefix}}- ${{ch.old}}`);
                        if (cfg.newVal) lines.push(`${{prefix}}+ ${{ch.new}}`);
                    }} else if (ch.type === 'del') {{
                        if (cfg.oldVal) lines.push(`${{prefix}}- ${{ch.old}}`);
                    }} else if (ch.type === 'add') {{
                        if (cfg.newVal) lines.push(`${{prefix}}+ ${{ch.new}}`);
                    }}
                }});
            }}
        }}

        if (lines.length > 0) blocks.push(lines.join('\\n'));
    }});

    const joiner = cfg.sep ? '\\n\\n' + '-'.repeat(60) + '\\n\\n' : '\\n\\n';
    const textContent = blocks.join(joiner) + '\\n';

    const blob = new Blob([textContent], {{ type: 'text/plain;charset=utf-8' }});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'history_p.txt';
    a.click();
    URL.revokeObjectURL(url);
    closeExportModal();
}}
</script>
</body>
</html>"""

    out_file = file_path.parent / "history_p.html"
    out_file.write_text(full_html, encoding="utf-8")
    print(f"Готово! Файл истории сохранён: {out_file}")
    if open_browser:
        webbrowser.open(out_file.as_uri())
    return out_file


if __name__ == "__main__":
    generate_history_html()
