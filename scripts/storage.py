"""Markdown 파일명, 백업 기록(posts.json), 보관함 이동을 관리합니다."""

import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POSTS = ROOT / 'posts'
ARCHIVE = ROOT / 'archive'
MANIFEST = ROOT / 'posts.json'
ARCHIVE_AFTER_MISSES = 3

def safe_title(text):
    """한글을 포함한 제목은 유지하고 파일 경로에 사용할 수 없는 문자는 제거합니다."""
    text = unicodedata.normalize('NFC', text).strip()
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip(' .')
    return text[:90].rstrip(' .') or '글'


def choose_filename(title, date, url, occupied):
    base = f'{safe_title(title)}({date})'
    filename = f'{base}.md'
    if filename in occupied:
        digest = hashlib.sha256(url.encode('utf8')).hexdigest()[:8]
        filename = f'{base}-{digest}.md'
    return filename


def checked_path(folder, filename):
    if not isinstance(filename, str) or filename in {'', '.', '..'} or Path(filename).name != filename or not filename.endswith('.md'):
        raise ValueError('Unsafe filename in manifest')
    return folder / filename


def normalized_manifest(manifest):
    result = {}
    for url, data in manifest.items():
        if not isinstance(url, str):
            raise ValueError('Invalid manifest URL')
        if isinstance(data, str):
            result[url] = {'file': data, 'status': 'active', 'missing_count': 0}
        elif isinstance(data, dict):
            item = dict(data)
            checked_path(POSTS, item.get('file'))
            if item.get('status', 'active') not in ('active', 'archived'):
                raise ValueError('Invalid manifest status')
            item.setdefault('status', 'active')
            item.setdefault('missing_count', 0)
            result[url] = item
        else:
            raise ValueError('Invalid manifest entry')
    return result


def load_manifest():
    raw = json.loads(MANIFEST.read_text(encoding='utf8')) if MANIFEST.exists() else {}
    if not isinstance(raw, dict):
        raise ValueError('posts.json is not a JSON object')
    return raw, normalized_manifest(raw)


def save_manifest(raw, updated, manifest):
    if updated != manifest or raw != updated:
        MANIFEST.write_text(json.dumps(updated, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf8')


def save_article(url, source, title, date, updated, occupied):
    if url in updated:
        entry = updated[url]
        filename = entry['file']  # 기존 파일명은 수정하지 않음
    else:
        filename = choose_filename(title, date, url, occupied)
        entry = {'file': filename}
        occupied.add(filename)
    target = checked_path(POSTS, filename)
    if entry.get('status') == 'archived':
        archived = checked_path(ARCHIVE, filename)
        if archived.exists():
            archived.replace(target)
            print(f'Restored {filename}')
    old = target.read_text(encoding='utf8') if target.exists() else None
    if old != source:
        target.write_text(source, encoding='utf8')
        print(f'Updated {target.relative_to(ROOT)}')
    entry.update(status='active', missing_count=0)
    updated[url] = entry


def archive_missing(urls, updated, failures):
    # 일부 글 수집에 실패한 경우 보관 여부를 판단하지 않음
    if failures:
        return
    for url, entry in updated.items():
        if url in urls or entry.get('status') != 'active':
            continue
        entry['missing_count'] = int(entry.get('missing_count', 0)) + 1
        if entry['missing_count'] >= ARCHIVE_AFTER_MISSES:
            src = checked_path(POSTS, entry['file'])
            dst = checked_path(ARCHIVE, entry['file'])
            if not src.exists():
                failures.append(f'{url}: active post file missing: {src}')
                continue
            if dst.exists():
                failures.append(f'{url}: archive filename collision: {dst}')
                continue
            src.replace(dst)
            entry['status'] = 'archived'
            print(f'Archived {entry["file"]} after {ARCHIVE_AFTER_MISSES} missing scans')
        else:
            print(f'Not seen {entry["file"]}: {entry["missing_count"]}/{ARCHIVE_AFTER_MISSES} successful scans; not yet archived')
