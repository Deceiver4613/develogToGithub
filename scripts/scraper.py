"""디벨로그 공개 게시글의 HTML과 글 정보를 가져옵니다."""

from datetime import datetime
from urllib.parse import quote, unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE = 'https://develog.develrocket.com'
HEADERS = {'User-Agent': 'DevelogPersonalBackup/1.0 (+public-page-only; GitHub Actions)'}
TIMEOUT = 20

def get_html(url):
    response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    return response.text


def article_urls(profile_html, handle):
    """해당 계정의 공개 게시글 링크만 수집합니다."""
    soup = BeautifulSoup(profile_html, 'html.parser')
    results = set()
    for a in soup.select('a[href]'):
        u = urlparse(urljoin(BASE, a['href']))
        if u.scheme != 'https' or u.netloc != urlparse(BASE).netloc:
            continue
        path = unquote(u.path).rstrip('/')
        prefix = f'/@{handle}/'
        if path.startswith(prefix) and len(path) > len(prefix):
            slug = path[len(prefix):]
            if '/' not in slug and slug not in {'followers', 'following', 'likes', 'about'}:
                results.add(BASE + quote(path, safe='/@-._~'))
    return sorted(results)


def get_title(soup):
    node = soup.find('h1')
    if node and node.get_text(' ', strip=True):
        return node.get_text(' ', strip=True)
    node = soup.select_one('meta[property="og:title"]')
    if node and node.get('content'):
        return node['content'].strip().removesuffix(' - Develog')
    raise ValueError('Article title missing')


def summarize_page_structure(soup):
    """본문 대신 태그·클래스 정보만 출력해 페이지 구조를 진단합니다."""
    overview = []
    for selector in ['main', 'article', '[role="main"]', 'h1', 'time', 'div[class*="content"]',
                     'div[class*="markdown"]', 'div[class*="viewer"]', 'section']:
        nodes = soup.select(selector)
        lengths = sorted((len(n.get_text(' ', strip=True)) for n in nodes), reverse=True)[:3]
        overview.append(f'{selector}:{len(nodes)} top_text_lengths={lengths}')
    return '; '.join(overview)


def get_body(soup):
    """게시글 본문 영역을 탐색하며 페이지 전체를 저장하지 않습니다."""
    selectors = [
        '[data-testid="post-content"]', '[data-testid="article-content"]',
        '[itemprop="articleBody"]', '[class*="markdown-body"]', '[class*="MarkdownBody"]',
        '[class*="markdownViewer"]', '[class*="MarkdownViewer"]',
        '[class*="markdown-viewer"]', '[class*="post-content"]',
        '[class*="postContent"]', '[class*="article-content"]',
        '[class*="articleContent"]', '[class*="contentBody"]',
        '[class*="viewer"]', 'article .prose', 'main article .markdown-body',
        'article .markdown-body', 'main .prose', '.tiptap', '.ProseMirror',
    ]
    for selector in selectors:
        nodes = soup.select(selector)
        if not nodes:
            continue
        node = max(nodes, key=lambda n: len(n.get_text(' ', strip=True)))
        if len(node.get_text(' ', strip=True)) >= 20 or node.find(['img', 'pre']):
            return node
    # 디벨로그 게시글에 댓글 입력창이나 하단 메뉴가 포함되는 경우가 있음.
    # 이런 요소만 복사본에서 제외하고 본문을 다시 검사함.
    for selector in ('article', 'main [role="article"]'):
        for node in soup.select(selector):
            cleaned = BeautifulSoup(str(node), 'html.parser')
            article = cleaned.select_one('article, [role="article"]')
            if article is None:
                continue
            for chrome in article.select('nav, form, footer, aside, script, style, iframe, button'):
                chrome.decompose()
            # 실제 내용이 충분하지 않으면 화면 전체를 본문으로 가져오지 않음
            if (len(article.get_text(' ', strip=True)) >= 70 and
                    len(article.select('p, pre, h2, h3, ul, ol, blockquote')) >= 2):
                return article
    raise ValueError('Recognized article body not found. DOM structure: ' + summarize_page_structure(soup))


def published_date(soup):
    """실제 게시일을 확인하며 동기화 날짜로 임의 대체하지 않습니다."""
    for selector, attr in [
        ('meta[property="article:published_time"]', 'content'),
        ('meta[name="datePublished"]', 'content'),
        ('meta[itemprop="datePublished"]', 'content'),
        ('time[datetime]', 'datetime'),
    ]:
        node = soup.select_one(selector)
        if node and node.get(attr):
            raw = node[attr].strip()
            try:
                day = datetime.fromisoformat(raw.replace('Z', '+00:00')).date()
                return day.isoformat(), raw
            except ValueError:
                pass
    raise ValueError('Publication date not found; refusing to invent an original date')


