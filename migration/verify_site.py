"""Verify the published directory over HTTP and audit the original external URLs."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import unquote, urljoin, urlsplit
import csv
import json
import re
import sys

from bs4 import BeautifulSoup
import requests

from inspect_source import EXPORT, export_docs, sections
from build_site import PROJECT, PUBLIC, AUDIT, ASSET_PREFIX, write_csv
from update_asean_publication import COVER, EDITION, PDF


class QuietServer(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=PUBLIC)

    def log_message(self, *_):
        pass

    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


def fetch_local(origin, url_path):
    response = requests.get(origin + url_path, timeout=10)
    return url_path, response.status_code, response.content


def normalize_text(text):
    return re.sub(r'\s+', '', text).replace('\u200b', '').replace('\u00ad', '')


def verify_content(source_docs, rendered, routes, home_fragments):
    problems = []
    relocated_home_links = {
        'h.24dcfc90a3ab18ae_57': ('h.24dcfc90a3ab18ae_54',),
        'h.3f7030b351b9529c_1': ('h.68973d73b165950c_0', 'h.4feaf6ded8f3a18_0',
                                'h.3f7030b351b9529c_21', 'h.3f7030b351b9529c_6'),
    }
    for name, doc in source_docs.items():
        path = '/' + requests.utils.quote(routes[name], safe='/')
        if path not in rendered:
            continue
        for section in sections(doc):
            anchor = section['id']
            moved = home_fragments.get(anchor) if name == 'Home.html' else None
            section_path = '/' + moved if moved else path
            if section_path not in rendered:
                continue
            migrated = rendered[section_path].find(id=anchor)
            if migrated is None:
                problems.append(f'{name}: section missing #{anchor}')
                continue
            if name == 'Home.html' and anchor in relocated_home_links:
                for link_id in relocated_home_links[anchor]:
                    item = rendered[section_path].find(id=link_id)
                    if item is None or not (item.has_attr('href') or item.find('a', href=True)):
                        problems.append(f'{name}: relocated home link missing #{link_id}')
                continue
            if 'LB7kq' in section.get('class', []):
                continue
            if name == 'ASEAN  Korea in Figures.html' and anchor in {
                'h.1992edd9cd943cb6_23', 'h.1992edd9cd943cb6_28',
                'h.362d0252f1eaf633_9', 'h.362d0252f1eaf633_3',
            }:
                continue
            images = [unquote(node.get('src', '')) for node in section.select('img.CENy8b')]
            copied = [unquote(urlsplit(urljoin(section_path, node['src'])).path).removeprefix('/' + ASSET_PREFIX)
                      for node in migrated.select('img[src]')]
            if name == 'Research  Projects.html' and anchor == 'h.2d14e733cc925667_113':
                copied = ['Research  Projects/bfe7b2e31aaca2ffe09ffd745a4a0e8d.jpg' if item == '/' + COVER else item
                          for item in copied]
            if images != copied:
                problems.append(f'{name}: asset placement or ordering differs #{anchor}')
            for chrome in section.select('.JmGwdf, .uArJ5e, .I1YLrd, .CWKJXd'):
                chrome.decompose()
            text = normalize_text(migrated.get_text())
            position = 0
            for node in section.select('p, h1, h2, h3, small'):
                snippet = normalize_text(node.get_text())
                if len(snippet) <= 2:
                    continue
                if name == 'Who we are.html' and node.name in {'h1', 'h2', 'h3'}:
                    if snippet.casefold() not in text.casefold():
                        problems.append(f'{name}: profile name or role missing #{anchor}')
                    continue
                match = text.find(snippet, position)
                if match < 0:
                    problems.append(f'{name}: source text missing or out of order #{anchor} {snippet[:50]}')
                else:
                    position = match + len(snippet)
        if name == 'ASEAN  Korea in Figures.html':
            edition = rendered[path]
            cover = edition.select_one('.source-content img')
            download = edition.select_one('a[download]')
            if (EDITION not in edition.h1.get_text() or not cover or not download
                    or urljoin(path, cover['src']) != '/' + COVER
                    or urljoin(path, download['href']) != '/' + PDF):
                problems.append(f'{name}: 2026 publication cover or PDF missing')
    return problems


def verify_local(origin):
    manifest = json.loads((AUDIT / 'manifest.json').read_text(encoding='utf-8'))
    expected = set(manifest['pages'].values())
    exported = {p.name for p in EXPORT.glob('*.html')}
    problems = []
    if set(manifest['pages']) != exported:
        problems.append('Exported HTML file names differ from the migration manifest')
    if len(expected) != len(exported):
        problems.append('One or more pages share a generated path')
    extra = set(manifest['extra_pages'])
    all_routes = expected | extra | {'home/', 'data-service/data-archive/un-sdgs/'}
    all_urls = {'/' + requests.utils.quote(route, safe='/') for route in all_routes}
    assets = {}
    for relative in manifest['assets']:
        assets['/assets/aric/' + requests.utils.quote(relative, safe='/')] = EXPORT / relative

    with ThreadPoolExecutor(max_workers=18) as workers:
        results = {path: (status, content) for path, status, content in workers.map(
            lambda path: fetch_local(origin, path), sorted(all_urls | assets.keys())
        )}

    docs = {}
    for path in sorted(all_urls):
        status, content = results[path]
        if status == 200:
            docs[path] = BeautifulSoup(content, 'html.parser')
        else:
            problems.append(f'{path} → HTTP {status}')
    for path, original in assets.items():
        status, content = results[path]
        if status != 200 or sha256(content).digest() != sha256(original.read_bytes()).digest():
            problems.append(f'{path} differs from the export (HTTP {status})')

    ids_by_page = {}
    for path, doc in docs.items():
        ids = Counter(node['id'] for node in doc.find_all(id=True))
        ids_by_page[path] = ids.keys()
        problems.extend(f'{path}: duplicate id #{value}' for value, count in ids.items() if count > 1)
        if path not in {'/home/', '/data-service/data-archive/un-sdgs/'} and len(doc.select('h1')) != 1:
            problems.append(f'{path}: expected exactly one H1')
        for img in doc.find_all('img'):
            if not img.has_attr('alt'):
                problems.append(f'{path}: missing alt attribute for {img.get("src")}')
        for frame in doc.find_all('iframe'):
            if not frame.get('title') or not frame.get('src'):
                problems.append(f'{path}: iframe lacks title or src')

    references = 0
    more = set()
    for path, doc in docs.items():
        for tag in doc.select('a[href], img[src], iframe[src], link[href], script[src]'):
            url = tag.get('href', tag.get('src'))
            parts = urlsplit(urljoin(origin + path, url))
            if parts.netloc != urlsplit(origin).netloc:
                continue
            references += 1
            target = parts.path
            if target.rstrip('/') == '/sitemap':
                problems.append(f'{path}: navigation still references the former all-pages index')
            if target not in results:
                more.add(target)
            if parts.fragment and unquote(parts.fragment) not in ids_by_page.get(target, set()):
                problems.append(f'{path} → broken fragment {target}#{parts.fragment}')
        for image in doc.select('img[srcset]'):
            more.add(urlsplit(urljoin(origin + path, image['srcset'])).path)

    fonts = ('InterVariable.woff2', 'InterVariable-Italic.woff2')
    for font in fonts:
        _, status, binary = fetch_local(origin, '/assets/fonts/' + font)
        if status != 200 or not binary.startswith(b'wOF2'):
            problems.append(f'{font}: expected a locally served WOFF2 file')

    with ThreadPoolExecutor(max_workers=8) as workers:
        for path, status, _ in workers.map(lambda path: fetch_local(origin, path), sorted(more)):
            if status != 200:
                problems.append(f'{path} → HTTP {status}')

    old_paths = {requests.utils.quote(path, safe='/') for paths in manifest['public_aliases'].values()
                 for path in paths if path != '/'}

    def verify_old_path(path):
        resp = requests.get(origin + path, allow_redirects=False, timeout=10)
        return path, resp.status_code, resp.headers.get('location', '')

    with ThreadPoolExecutor(max_workers=12) as workers:
        for path, status, destination in workers.map(verify_old_path, sorted(old_paths)):
            if status not in {301, 308} or unquote(destination) != unquote(path + '/'):
                problems.append(f'{path}: unexpected slash normalization HTTP {status} → {destination}')

    _, sitemap_status, _ = fetch_local(origin, '/sitemap/')
    if sitemap_status != 404:
        problems.append(f'/sitemap/ still responds with HTTP {sitemap_status}')
    for identifier, route in manifest['home_fragments'].items():
        if identifier not in ids_by_page.get('/' + route, set()):
            problems.append(f'An archived home fragment is absent: {route}#{identifier}')
    content_checks = verify_content(export_docs(), docs, manifest['pages'], manifest['home_fragments'])
    problems.extend(content_checks)
    summary = {'export_pages': len(expected), 'served_html_routes': len(docs), 'assets_identical': len(assets),
               'local_reference_occurrences': references, 'removed_index_status': sitemap_status,
               'content_order_checks': len(exported), 'legacy_no_slash_checks': len(old_paths),
               'home_fragment_checks': len(manifest['home_fragments']), 'problems': problems}
    (AUDIT / 'local-results.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return not problems


def probe(url):
    agent = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/133.0.0.0 Safari/537.36'}
    try:
        with requests.get(url, headers=agent, timeout=(6, 9), stream=True) as response:
            final = response.url
            host = urlsplit(final).netloc
            content_type = response.headers.get('content-type', '')
            code = response.status_code
            x_frame = response.headers.get('x-frame-options', '')
            csp = response.headers.get('content-security-policy', '')
            csp_ancestors = next((part.strip() for part in csp.split(';') if part.strip().startswith('frame-ancestors ')), '')
            snippet = ''
            if 'html' in content_type and any(domain in host for domain in ('google.com', 'youtube.com', 'youtubeeducation.com')):
                raw = next(response.iter_content(chunk_size=32768), b'')
                doc = BeautifulSoup(raw, 'html.parser')
                snippet = ' '.join((doc.title.get_text(' ', strip=True) if doc.title else '', doc.get_text(' ', strip=True)[:1500])).lower()
            if host == 'accounts.google.com' or ('you need access' in snippet or 'request access' in snippet or 'sign in - google accounts' in snippet):
                result = '로그인·공유 권한 필요'
            elif code in {401, 403} and host in {'drive.google.com', 'docs.google.com', 'lookerstudio.google.com'}:
                result = '권한 또는 서비스 제한'
            elif code in {404, 410}:
                result = '원본 응답 없음'
            elif code >= 400:
                result = '외부 서버 제한 또는 오류'
            elif 'this file has been deleted' in snippet or 'file you have requested does not exist' in snippet:
                result = '원본 응답 없음'
            elif 'video unavailable' in snippet or 'this video is unavailable' in snippet:
                result = '동영상 재생 불가'
            else:
                result = 'HTTP 접근 확인'
            return code, result, final, content_type, x_frame, csp_ancestors, ''
    except requests.RequestException as error:
        return '', '연결 미검증', '', '', '', '', type(error).__name__


def verify_external(reuse=False):
    with (PROJECT / 'EXTERNAL-REFERENCES.csv').open(encoding='utf-8-sig') as report:
        refs = list(csv.DictReader(report))
    urls = sorted({row['URL'] for row in refs})
    unique = {}
    result_fields = ('HTTP', '접근 결과', '최종 URL', '콘텐츠 유형', 'X-Frame-Options', 'CSP frame-ancestors', '연결 오류')
    previous = PROJECT / 'EXTERNAL-CHECKS.csv'
    if reuse and previous.exists():
        with previous.open(encoding='utf-8-sig') as report:
            unique.update({row['URL']: tuple(row[field] for field in result_fields) for row in csv.DictReader(report)})
    remaining = [url for url in urls if url not in unique]
    with ThreadPoolExecutor(max_workers=30) as workers:
        for index, (url, result) in enumerate(zip(remaining, workers.map(probe, remaining)), 1):
            unique[url] = result
            if index % 100 == 0:
                print(f'External URLs verified at HTTP level: {index}/{len(remaining)}', flush=True)
    states = Counter(unique[url][1] for url in urls)
    for row in refs:
        for key, value in zip(result_fields, unique[row['URL']]):
            row[key] = value
        if row['유형'] == 'embed' and row['접근 결과'] == 'HTTP 접근 확인':
            policy = (row['X-Frame-Options'] + ' ' + row['CSP frame-ancestors']).lower()
            denied = any(token in policy for token in ("sameorigin", "deny", "'self'", "'none'"))
            row['임베드 결과'] = '임베드 차단 정책 응답' if denied else 'HTTP 확인, 페이지 내 상호작용 별도'
        else:
            row['임베드 결과'] = ''
    write_csv('EXTERNAL-CHECKS.csv', list(refs[0]), [row.values() for row in refs])
    pending = [row for row in refs if row['접근 결과'] != 'HTTP 접근 확인' or row['임베드 결과'] == '임베드 차단 정책 응답']
    write_csv('EXTERNAL-PENDING.csv', list(refs[0]), [row.values() for row in pending])
    summary = {'unique_external_urls': len(urls), 'reference_occurrences': len(refs), 'http_results': dict(states),
               'iframe_policy_flags': sum(row['임베드 결과'] == '임베드 차단 정책 응답' for row in refs)}
    (AUDIT / 'external-results.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    if '--external' in sys.argv:
        verify_external(reuse='--reuse' in sys.argv)
    else:
        with ThreadingHTTPServer(('127.0.0.1', 0), QuietServer) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            exit_code = 0 if verify_local(f'http://127.0.0.1:{server.server_port}') else 1
            server.shutdown()
        raise SystemExit(exit_code)

