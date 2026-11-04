"""HTML 본문을 Markdown으로 변환하고 사이트 UI를 제거합니다."""

import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from markdownify import markdownify as html_to_md
from scraper import get_title, get_body, published_date

def normalize_image_urls(node, url):
    for img in node.select('img'):
        if not img.get('src') and img.get('data-src'):
            img['src'] = img['data-src']
        if img.get('src'):
            img['src'] = urljoin(url, img['src'])
    for a in node.select('a[href]'):
        a['href'] = urljoin(url, a['href'])


def strip_site_chrome(markdown):
    """게시글 본문은 유지하고 끝부분의 디벨로그 UI만 제거합니다.

    '공유', '댓글' 같은 단어는 본문에도 나올 수 있으므로 일괄 삭제하지 않습니다.
    페이지 하단 UI임이 확인되는 경우에만 잘라냅니다.
    """
    lines = markdown.splitlines()
    if not lines:
        return markdown
    nonempty = [(i, line.strip()) for i, line in enumerate(lines) if line.strip()]
    # 작성자 프로필 링크 뒤에 알림·팔로우 UI가 이어지면 하단 UI로 판단
    # 바로 앞에 독립된 '공유' 항목이 있다면 해당 항목부터 제거
    owner_pattern = re.compile(r'^\[[^\]\n]+\]\(https://develog\.develrocket\.com/@[^/)\s]+/?\)$')
    owner_indices = [i for i, line in nonempty if owner_pattern.fullmatch(line)]
    notification = '새 글이 올라오면 Develog 알림으로 알려드려요'
    candidates = []
    for i in owner_indices:
        following = [v for k, v in nonempty if i < k <= i + 14]
        if any(notification in v for v in following) and any(v == '팔로우' for v in following):
            candidates.append(i)
    cut = None
    if candidates:
        i = candidates[-1]
        # 본문 속 예시와 혼동하지 않도록 작성자 영역이 글 끝에 있을 때만 제거
        if len([1 for k, _ in nonempty if k > i]) <= 12:
            cut = i
            prev = [(k, v) for k, v in nonempty if k < i]
            if prev and prev[-1][1] in ('공유', 'Share'):
                cut = prev[-1][0]
    # 다른 형태의 하단 UI도 공유 항목과 댓글 수가 글 끝에 있을 때만 제거
    if cut is None:
        comment_pattern = re.compile(r'^#{1,6}\s*댓글\s*\d+\s*$')
        comments = [i for i, v in nonempty if comment_pattern.fullmatch(v)]
        for i in reversed(comments):
            suffix = [v for k, v in nonempty if k >= i]
            if len(suffix) <= 4:
                prev = [(k, v) for k, v in nonempty if k < i]
                if prev and prev[-1][1] in ('공유', 'Share'):
                    cut = prev[-1][0]
                    break
    if cut is None:
        # 댓글 영역이 실제로 붙어 있는 경우, 본문 끝의 댓글 입력 안내를 기준으로 자름
        comment_heading = re.compile(r'^#{1,6}\s*댓글\s*\d+\s*$')
        for i, line in nonempty:
            if not comment_heading.fullmatch(line):
                continue
            next_lines = [v for k, v in nonempty if i < k <= i + 12]
            if any('댓글을 작성하려면 로그인이 필요합니다' in v for v in next_lines):
                cut = i
                # 작성자 카드와 공유 문구도 댓글 영역 앞에 있으면 제외
                before = [(k, v) for k, v in nonempty if k < i]
                for k, v in reversed(before[-12:]):
                    if v in ('공유', 'Share'):
                        cut = k
                        break
    if cut is not None:
        return '\n'.join(lines[:cut]).rstrip()
    return markdown


def md_quote(value):
    return json.dumps(value, ensure_ascii=False)


def article_markdown(url, html, handle):
    soup = BeautifulSoup(html, 'html.parser')
    title = get_title(soup)
    body = get_body(soup)
    normalize_image_urls(body, url)
    md = strip_site_chrome(html_to_md(str(body), heading_style='ATX', bullets='-', code_language='').strip())
    if len(md) < 10:
        raise ValueError('Extracted Markdown too short; refusing potentially incomplete backup')
    date, published = published_date(soup)
    source_header = ('---\n' + f'title: {md_quote(title)}\n' +
                     f'source: {md_quote(url)}\n' +
                     f'author: {md_quote(handle)}\n' +
                     (f'published: {md_quote(published)}\n' if published else '') +
                     '---\n\n')
    return source_header + md + '\n', title, date


