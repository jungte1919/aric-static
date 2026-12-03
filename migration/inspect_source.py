"""Inspect the export and identify former public routes."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import json
import re
import sys

from bs4 import BeautifulSoup
import requests

BASE = Path(__file__).resolve().parents[2]
EXPORT = next((BASE / '드라이브' / 'aric 웹사이트').rglob('DRAFT'))
REPORTS = Path(__file__).resolve().parent
ORIGIN = 'https://aric.snu.ac.kr'
SITE_NAME = 'SNU ARIC (Asia Regional Information Center)'


def parse(raw):
    return BeautifulSoup(re.sub(r'<(?:script|style)\b[^>]*>.*?</(?:script|style)>', '', raw, flags=re.I | re.S), 'html.parser')


def title(doc):
    return doc.title.get_text(strip=True).removeprefix(SITE_NAME + ' - ')


def sections(doc):
    return doc.select('section.yaqOZd')


def slug(value):
    return re.sub(r'[^\w]+', '-', value.lower()).strip('-_').replace('_', '-')


def export_docs():
    return {p.name: parse(p.read_text(encoding='utf-8-sig')) for p in sorted(EXPORT.glob('*.html'))}


def get_page(path):
    try:
        response = requests.get(urljoin(ORIGIN, path), timeout=(5, 9))
        if response.ok and urlsplit(response.url).netloc == urlsplit(ORIGIN).netloc:
            return path, parse(response.text)
    except requests.RequestException:
        pass
    return path, None


def public_inventory(docs):
    by_title = defaultdict(list)
    by_section = defaultdict(set)
    for name, doc in docs.items():
        by_title[title(doc).casefold()].append(name)
        for sec in sections(doc):
            if not sec.find_parent('footer') and sec.get('id'):
                by_section[sec['id']].add(name)

    routes = defaultdict(list)
    unmatched = {}
    scanned = set()
    pending = {'/', '/home'}
    with ThreadPoolExecutor(max_workers=18) as workers:
        for crawl_round in range(10):
            if not pending:
                break
            batch, pending = sorted(pending), set()
            scanned.update(batch)
            for path, public in workers.map(get_page, batch):
                if public is None or public.title is None:
                    continue
                public_title = title(public)
                distinctive = Counter(
                    name for sec in sections(public) if not sec.find_parent('footer')
                    for name in by_section.get(sec.get('id'), []) if len(by_section[sec.get('id')]) == 1
                )
                exact = by_title[public_title.casefold()]
                match = next((name for name, score in distinctive.most_common() if name in exact), None)
                if match is None and len(exact) == 1:
                    match = exact[0]
                if match is None and distinctive and not exact:
                    name, score = distinctive.most_common(1)[0]
                    if score >= 2:
                        match = name
                if match:
                    routes[match].append(path)
                else:
                    unmatched[path] = public_title
                for a in public.select('a[href]'):
                    link = urlsplit(urljoin(ORIGIN + path, a['href']))
                    if link.netloc == urlsplit(ORIGIN).netloc and not link.path.startswith(('/_', '/search')) and not link.path.endswith(('.jpg', '.png', '.js')):
                        pending.add(link.path.rstrip('/') or '/')
            if crawl_round == 2:
                pending.update({
                    '/home_backup', '/research-projects/diverse-asia/economy-of-asia',
                    '/research-projects/sdgs-progress-2021/sdgs_cambodia',
                    '/research-projects/sdgs-progress-2021/sdgs_kyrgyzstan',
                    '/research-projects/sdgs-progress-2021/sdgs_sample',
                    '/research-projects/sdgs-progress-2021/sdgs_vietnam',
                })
                for name in docs.keys() - routes.keys():
                    leaf = slug(title(docs[name]))
                    if not leaf:
                        continue
                    pending.add('/' + leaf)
                    pending.update(f'{parent}/{leaf}' for parent in (
                        '/home', '/research-projects', '/research-projects/factsheet',
                        '/research-projects/factsheet/country-factsheet', '/data-service',
                        '/data-service/covid-19-data', '/notice',
                    ))
            pending.difference_update(scanned)
    return {'routes': dict(sorted(routes.items())), 'unmatched_public': unmatched, 'probed_paths': len(scanned)}


def source_diagnostics(docs):
    result = {}
    for name, doc in docs.items():
        content = [s for s in sections(doc) if not s.find_parent('footer')]
        tags = [t for s in content for t in s.find_all(True)]
        blocks = [t for t in tags if t.has_attr('data-code')]
        result[name] = {
            'title': title(doc), 'section_count': len(content),
            'head': [s.get_text(' ', strip=True)[:100] for s in content[:2]],
            'tags': dict(Counter(t.name for t in tags)),
            'embed_code': [{'length': len(t['data-code']), 'start': t['data-code'][:220]} for t in blocks],
            'markup': dict(Counter(c for t in tags for c in t.get('class', []) if not t.name == 'span')),
            'external_image': [t.get('src') for t in tags if t.name == 'img' and str(t.get('src')).startswith('http')],
            'links': [(t.get_text(' ', strip=True), t['href']) for t in tags if t.name == 'a' and t.has_attr('href')],
        }
    return result


if __name__ == '__main__':
    docs = export_docs()
    if '--public' in sys.argv:
        data = public_inventory(docs)
        print('Public routes:', sum(map(len, data['routes'].values())), 'for', len(data['routes']), 'pages')
        print('Unmatched live pages:', data['unmatched_public'])
        (REPORTS / 'public-routes.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    else:
        data = source_diagnostics(docs)
        (REPORTS / 'source-inspection.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        print('Export pages:', len(data))
        print('Body tags:', Counter(t for page in data.values() for t in page['tags']))
        for name, page in data.items():
            codes = page['embed_code']
            if codes:
                print(name, len(codes), [(v['length'], v['start']) for v in codes if not v['start'].lstrip().lower().startswith('<iframe')][:6])

