#!/usr/bin/env python3
"""디벨로그 글 목록을 확인하고 GitHub 백업을 동기화합니다."""

import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import requests
from scraper import BASE, get_html, article_urls
from converter import article_markdown
from storage import POSTS, ARCHIVE, load_manifest, save_manifest, save_article, archive_missing

ROOT = Path(__file__).resolve().parents[1]

def load_handle():
    # 사용자 계정을 반드시 지정해야 하며 기본 계정으로 임의 동기화하지 않음
    config_path = ROOT / 'config.json'
    config = json.loads(config_path.read_text(encoding='utf8')) if config_path.exists() else {}
    if not isinstance(config, dict):
        raise ValueError('config.json must be a JSON object')
    value = os.getenv('DEVELOG_HANDLE') or config.get('develog_handle', '')
    if not isinstance(value, str):
        raise ValueError('develog_handle must be a string')
    handle = value.strip().lstrip('@')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', handle):
        raise ValueError('Set your Develog username in config.json (develog_handle) before running.')
    return handle


def main():
    handle = load_handle()
    POSTS.mkdir(parents=True, exist_ok=True)
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    raw_manifest, manifest = load_manifest()
    # 다른 계정의 백업 기록과 섞이지 않도록 검사
    for saved_url in manifest:
        if unquote(urlparse(saved_url).path).split('/')[1:2] != [f'@{handle}']:
            raise ValueError('posts.json contains another account. Use a fresh repository for a new handle.')
    profile_url = f'{BASE}/@{quote(handle)}'
    urls = article_urls(get_html(profile_url), handle)
    print(f'Profile: {profile_url}; found {len(urls)} linked posts; manifest entries: {len(manifest)}')
    if not urls:
        print('Zero links: archiving disabled for safety; an empty response may be a loading failure.')
        return

    failures = []
    updated = {url: dict(item) for url, item in manifest.items()}
    occupied = {item['file'] for item in updated.values()}
    for url in urls:
        try:
            source, title, date = article_markdown(url, get_html(url), handle)
            save_article(url, source, title, date, updated, occupied)
        except (requests.RequestException, ValueError, OSError) as exc:
            failures.append(f'{url}: {exc}')
        time.sleep(0.5)

    archive_missing(urls, updated, failures)
    save_manifest(raw_manifest, updated, manifest)
    if failures:
        for failure in failures:
            print(f'ERROR: {failure}', file=sys.stderr)
        raise RuntimeError(f'{len(failures)} post(s) could not be backed up safely')


if __name__ == '__main__':
    main()
