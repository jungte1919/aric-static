"""Build the standalone Future Imperfect migration from the unchanged export."""

from base64 import b64decode
from collections import Counter
from html import escape
from io import BytesIO
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, quote, unquote, urlsplit, urlunsplit
from zipfile import ZipFile
import csv
import json
import posixpath
import re
import shutil
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from PIL import Image, ImageOps

from build_korean import HOME_SHARE_IMAGE, build_korean, home_share_metadata
from inspect_source import BASE, EXPORT, ORIGIN, SITE_NAME, export_docs, sections, title
from update_asean_publication import COVER, EDITION, update_publication

PROJECT = Path(__file__).resolve().parents[1]
PUBLIC = PROJECT / 'public'
AUDIT = PROJECT / 'migration'
THEME = BASE / '드라이브' / 'html5up-future-imperfect'
KOREAN = 'https://sites.google.com/view/snuarickor/home'
LOGO = 'b5a71e71fffd56d2c73f2bdadb12ec7f.jpg'
CENTER_LOGO = '003df8e7709cc9f530f8c61221913ff7.jpg'
HOME_UPDATES = 'notice/whats-new/'
HOME_OVERVIEW = 'home/overview/'
VALUES_SEMINAR_ID = 'asian-cities-values-seminar-2026'
VALUES_SEMINAR_TITLE = 'Mapping Values in Asia through the Social Value Survey in Asian Cities'
VALUES_SEMINAR_POSTER = 'https://snuac.snu.ac.kr/2015_snuac/wp-content/uploads/2026/09/260904_poster.png'
VALUES_SEMINAR_EVENT = 'https://snuac.snu.ac.kr/?u_event=' + quote('아시아대도시가치조사를-통해-본-아시아의-가치지')
HOME_SUBPAGES = {
    HOME_UPDATES: ("What's New", range(3, 16)),
    HOME_OVERVIEW: ('Data, research & partners', range(16, 19)),
}
HOME_FRAGMENTS = {}
NAV = [
    ('Home', 'Home.html', '홈'),
    ('About', 'Who we are.html', '센터 소개'),
    ('Data', 'Data Service.html', '데이터'),
    ('Factsheets', 'Factsheet.html', '팩트시트'),
    ('Research & Projects', 'Research  Projects.html', '연구 및 프로젝트'),
    ('News', 'Annoncement.html', '센터 소식'),
]
UNKNOWN_ROUTES = {'SDGs_Kyrgyzstan.html': '/research-projects/sdgs-progress-2021/sdgs_kyrgyzstan'}
STALE_ROUTES = {'/data-service/data-archive/un-sdgs': 'UN SDGs.html'}
SOURCE_ONLY = {'Home_backup.html', 'sample page.html', 'SDGs_Sample.html', 'Untitled page.html'}
ASSET_PREFIX = 'assets/aric/'
HEADINGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
HTML_TAGS = HEADINGS | {'p', 'small', 'br', 'ul', 'ol', 'li', 'strong', 'em', 'b', 'i', 's', 'sub', 'sup',
                        'caption', 'table', 'thead', 'tbody', 'tfoot', 'tr', 'td', 'th', 'blockquote', 'hr', 'figure', 'figcaption'}
BLOCKS = HTML_TAGS - {'small', 'br', 'strong', 'em', 'b', 'i', 's', 'sub', 'sup'}
IGNORED_CLASSES = {'uArJ5e', 'JmGwdf', 'I1YLrd', 'McKOwe'}
MEDIA_DIRECTORIES = {
    'Research  Projects.html', 'Socio-economic Data.html', 'Factsheet.html',
    'Overview Factsheet.html', 'Healthcare Factsheet.html', 'Government Sector.html',
    'SDGs Progress 2021.html',
}
INVENTORY = []
ISSUES = []
ASSET_USES = Counter()
ASSETS = {item.relative_to(EXPORT).as_posix(): item for item in EXPORT.rglob('*') if item.is_file() and item.suffix.lower() != '.html'}
SIZE = {}
RECOVERED_EMBEDS = json.loads((AUDIT / 'recovered-embeds.json').read_text(encoding='utf-8'))


def esc(value):
    return escape(str(value), quote=True)


def relative(current, dest):
    value = posixpath.relpath(dest.rstrip('/') or '.', current.rstrip('/') or '.')
    value = quote(value, safe='/')
    if not dest or dest.endswith('/'):
        return value.rstrip('/') + '/'
    return value


def anchor_url(current, dest, query='', fragment=''):
    if dest == current and fragment and not query:
        return '#' + quote(unquote(fragment), safe='.-_')
    return relative(current, dest) + ('?' + query if query else '') + ('#' + quote(unquote(fragment), safe='.-_') if fragment else '')


def write_public(name, content):
    file = PUBLIC / name
    file.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        file.write_bytes(content)
    else:
        file.write_text(content, encoding='utf-8', newline='\n')


def write_csv(name, headings, rows):
    with (PROJECT / name).open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(headings)
        writer.writerows(rows)


def setup_assets():
    stylesheet = (THEME / 'assets/css/main.css').read_text(encoding='utf-8')
    stylesheet = re.sub(r'^@import[^\n]+\n', '', stylesheet, flags=re.M)
    write_public('assets/css/future-imperfect.css', stylesheet)
    write_public('assets/css/aric.css', (AUDIT / 'aric.css').read_text(encoding='utf-8'))
    write_public('assets/js/aric-ui.js', (AUDIT / 'aric-ui.js').read_text(encoding='utf-8'))
    for font in (AUDIT / 'fonts').iterdir():
        write_public('assets/fonts/' + font.name, font.read_bytes())
    shutil.copy2(THEME / 'LICENSE.txt', PUBLIC / 'LICENSE-HTML5-UP.txt')
    for name, source in ASSETS.items():
        dest = PUBLIC / ASSET_PREFIX / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)


def get_text(node):
    return re.sub(r'\s+', ' ', node.get_text(' ', strip=True)).strip()


def has_only_link(sec):
    links = sec.find_all('a', href=True)
    return bool(links) and get_text(sec) == ' '.join(get_text(a) for a in links)


def source_url(url):
    parts = urlsplit(url)
    if parts.netloc in ('www.google.com', 'google.com') and parts.path == '/url':
        return parse_qs(parts.query).get('q', [url])[0]
    return url


def fallback_url(url):
    parts = urlsplit(url)
    if parts.netloc in {'www.youtubeeducation.com', 'www.youtube.com', 'www.youtube-nocookie.com'} and parts.path.startswith('/embed/'):
        return 'https://www.youtube.com/watch?v=' + parts.path.split('/')[2]
    if parts.netloc in {'datastudio.google.com', 'lookerstudio.google.com'} and '/embed/reporting/' in parts.path:
        return urlunsplit(('https', 'lookerstudio.google.com', parts.path.replace('/embed/reporting/', '/reporting/'), parts.query, parts.fragment))
    if parts.netloc == 'drive.google.com' and parts.path.endswith('/preview'):
        return urlunsplit((parts.scheme, parts.netloc, parts.path.removesuffix('/preview') + '/view', parts.query, parts.fragment))
    return url


def style_value(node, name):
    match = re.search(r'(?:^|;)\s*' + name + r'\s*:\s*([^;]+)', node.get('style', ''), flags=re.I)
    return match[1].strip() if match else ''


def outer(tag, content, **attrs):
    properties = ''.join(f' {key.rstrip("_").replace("_", "-")}="{esc(value)}"' for key, value in attrs.items() if value)
    if tag in {'br', 'hr', 'img'}:
        return f'<{tag}{properties}>'
    return f'<{tag}{properties}>{content}</{tag}>'


def image_dimensions(name):
    if name not in SIZE:
        with Image.open(ASSETS[name]) as image:
            SIZE[name] = image.size
    return SIZE[name]


def is_meaningful(node):
    return bool(get_text(node) or node.find(['img', 'iframe', 'hr', 'table']) or node.select_one('[data-code]'))


def adapt_asean_dashboard(code):
    # The World Bank API accepts multiple country codes in one request. Keep
    # the exported per-country requests as fallback for incomplete batches.
    marker = 'for (const countryCode of ASEAN_CODES) {\n                    try {\n                        const url = '
    if code.count(marker) != 1:
        raise ValueError('World Bank fetch block changed in the embedded export')
    batch = '''
                try {
                    const countries = ASEAN_CODES.join(';');
                    const query = new URLSearchParams({
                        format: 'json', per_page: 1000, date: START_YEAR + ':' + END_YEAR
                    });
                    const url = WB_API_BASE + '/country/' + countries + '/indicator/' + indicatorCode + '?' + query;
                    const response = await fetch(url, {signal: AbortSignal.timeout(12000)});
                    const records = response.ok ? (await response.json())?.[1] : null;
                    if (Array.isArray(records)) {
                        const byCountry = new Set(records.map(record => record?.countryiso3code));
                        if (ASEAN_CODES.every(country => byCountry.has(country))) {
                            allData = records.filter(record => record && ASEAN_CODES.includes(record.countryiso3code))
                                .map(record => ({...record, country: {...record.country, id: record.countryiso3code}}));
                        }
                    }
                } catch (error) {
                    console.warn('World Bank batch request failed:', error);
                }
                '''
    fallback = marker.replace('of ASEAN_CODES', 'of (allData.length ? [] : ASEAN_CODES)')
    return code.replace(marker, batch + fallback, 1)


def media_tile(content):
    fragment = BeautifulSoup(content, 'html.parser')
    image = fragment.find('img')
    image_link = image.find_parent('a')
    title_link = next(link for link in fragment.find_all('a') if get_text(link))
    if image_link and image_link.get('href') == 'qdeb-dashboard/' and title_link.get('href') == 'factsheet/':
        # QDEB already has its own card on the same page.
        image_link['href'] = title_link['href']
    if not title_link.select('[id]'):
        label = get_text(title_link)
        title_link.clear()
        title_link.append(label)
    media = image_link or image
    stage = fragment.new_tag('div', attrs={'class': 'tile-media'})
    media.wrap(stage)
    if image_link and image_link.get('href') == title_link.get('href') and not image_link.get('id'):
        image_link.unwrap()
    elif image_link:
        destination = image_link['href'].rstrip('/').rsplit('/', 1)[-1]
        label = 'QDEB Dashboard' if destination == 'qdeb-dashboard' else destination.replace('-', ' ')
        image_link['aria-label'] = label
    title_link['class'] = [*title_link.get('class', []), 'tile-title']
    classes = 'mini-post media-tile' + (' tile-single-link' if len(fragment.select('a[href]')) == 1 else '')
    return outer('article', str(fragment), class_=classes)


def profile_card(content, identifier):
    card = BeautifulSoup(content, 'html.parser')
    heading = card.find(list(HEADINGS)).extract()
    anchor = heading.find('a') or heading
    person, role = get_text(heading).split(' - ', 1)
    person = {'JUNGTAE Park': 'Jungtae Park', 'Jiyoon won': 'Jiyoon Won'}.get(person, person)
    role = {'DiRECTOr': 'Director', 'Research assistant': 'Research Assistant'}.get(role, role)
    anchor.clear()
    anchor.append(person)
    role_text = outer('span', '<span class="visually-hidden"> - </span>' + esc(role), class_='profile-role')
    heading.append(BeautifulSoup(role_text, 'html.parser'))

    portrait = ''
    image = card.find('img')
    if image:
        portrait = str(image.find_parent(class_='source-column').extract())
        grid = card.select_one('.source-grid')
        for column in grid.select(':scope > .source-column'):
            column.unwrap()
        grid.unwrap()
    for br in card.select('div > br:only-child'):
        br.decompose()
    empty = ' aria-hidden="true"' if not portrait else ''
    initials = ''.join(part[0].upper() for part in person.split()[:2])
    portrait_class = 'profile-portrait' if portrait else 'profile-portrait profile-monogram'
    initials_attr = f' data-initials="{esc(initials)}"' if not portrait else ''
    return f'''<article class="mini-post profile-card" id="{esc(identifier)}">
<div class="profile-layout">
<div class="{portrait_class}"{empty}{initials_attr}>{portrait}</div>
<header class="profile-heading-block">{heading}</header>
<div class="profile-bio">{card}</div>
</div>
</article>'''


def format_data_steps(content):
    fragment = BeautifulSoup(content, 'html.parser')
    steps = fragment.select_one('ol > li:only-child > ul:only-child')
    if not steps:
        return content
    enclosing = steps.find_parent('ol')
    ordered = fragment.new_tag('ol', attrs={'class': 'data-steps'})
    for item in steps.find_all('li', recursive=False):
        paragraph = item.find('p', recursive=False)
        if paragraph and paragraph.string and ':' in paragraph.string:
            label, description = paragraph.string.split(':', 1)
            paragraph.clear()
            strong = fragment.new_tag('strong')
            strong.string = label
            paragraph.extend([strong, ':' + description])
        ordered.append(item.extract())
    if enclosing.get('id'):
        ordered['id'] = enclosing['id']
    enclosing.replace_with(ordered)
    return str(fragment)


def format_region_links(content):
    fragment = BeautifulSoup(content, 'html.parser')
    for group in fragment.find_all('div', id=True):
        paragraphs = group.find_all('p', recursive=False)
        if paragraphs and all(paragraph.find('a') and get_text(paragraph) == get_text(paragraph.a) for paragraph in paragraphs):
            group['class'] = ['region-links']
        elif len(group.find_all('ul', recursive=False)) > 1:
            group['class'] = [*group.get('class', []), 'region-ul-grid']
    return str(fragment)


class Page:
    def __init__(self, name, doc, route, routes, legacy):
        self.name = name
        self.doc = doc
        self.route = route
        self.routes = routes
        self.legacy = legacy
        self.ko = name == ' _.html'
        self.lang = 'ko' if self.ko else 'en'
        self.information_page = route.startswith(('data-service/', 'research-projects/'))
        self.section_number = 0
        self.ids = set()
        self.embed_count = 0
        self.in_publications = False

    def issue(self, item, detail, url=''):
        ISSUES.append([self.name, '/' + self.route, self.section_number, item, detail, url])

    def register(self, kind, label, url):
        INVENTORY.append([self.name, '/' + self.route, self.section_number, kind, label, url])

    def id(self, node):
        value = node.get('id', '')
        if not value or value in self.ids:
            return ''
        self.ids.add(value)
        return value

    def link(self, href, label):
        url = source_url(href)
        if url.startswith('//'):
            url = 'https:' + url
        parts = urlsplit(url)
        target = unquote(parts.path)
        if not parts.netloc and not parts.scheme:
            if self.name == 'COVID-19  Data.html' and target == '  .html' and label == '일상 회복 현황판':
                target = ' _.html'
            if not target:
                if self.name == 'Home.html' and unquote(parts.fragment) in HOME_FRAGMENTS:
                    return anchor_url(self.route, HOME_FRAGMENTS[unquote(parts.fragment)], parts.query, parts.fragment)
                return anchor_url(self.route, self.route, parts.query, parts.fragment)
            if target in self.routes:
                destination = self.routes[target]
                if target == 'Home.html':
                    destination = HOME_FRAGMENTS.get(unquote(parts.fragment), destination)
                return anchor_url(self.route, destination, parts.query, parts.fragment)
            if target in ASSETS:
                ASSET_USES[target] += 1
                return anchor_url(self.route, ASSET_PREFIX + target, parts.query, parts.fragment)
            self.issue(label, '내보낸 상대 경로에 대상 없음', href)
            return ''
        if parts.scheme in {'http', 'https'}:
            if parts.hostname == 'aric.snu.ac.kr':
                name = self.legacy.get(target.rstrip('/') or '/')
                if name:
                    if target.rstrip('/') in STALE_ROUTES:
                        self.issue(label, '응답하지 않는 예전 UN SDGs 주소를 확인된 현재 경로에 연결', href)
                    destination = self.routes[name]
                    if name == 'Home.html':
                        destination = HOME_FRAGMENTS.get(unquote(parts.fragment), destination)
                    return anchor_url(self.route, destination, parts.query, parts.fragment)
                self.issue(label, '기존 도메인의 대상 페이지를 내보내기에서 식별하지 못함', href)
            self.register('link', label, url)
            return url
        if parts.scheme in {'mailto', 'tel'}:
            return url
        self.issue(label, '인식할 수 없는 링크 방식', href)
        return ''

    def asset(self, value):
        return unquote(urlsplit(value).path) if value else ''

    def image(self, node):
        value = node.get('src', '')
        name = self.asset(value)
        alt = node.get('alt') or node.get('aria-label') or ''
        if name in ASSETS:
            ASSET_USES[name] += 1
            src = relative(self.route, ASSET_PREFIX + name)
            width, height = image_dimensions(name)
            if name == CENTER_LOGO:
                alt = '서울대학교 아시아연구소' if self.ko else 'Seoul National University Asia Center'
            if not alt and node.parent and node.parent.name == 'a':
                alt = node.parent.get('aria-label', '') or 'Image link'
            srcset = ''
            if self.name == 'Who we are.html' and name.startswith('Who we are/'):
                portrait = node.find_parent('section').find(list(HEADINGS))
                alt = get_text(portrait).split(' - ', 1)[0].title()
                with Image.open(ASSETS[name]) as original:
                    thumbnail = ImageOps.exif_transpose(original).convert('RGB')
                    thumbnail.thumbnail((360, 450), Image.Resampling.LANCZOS)
                    output = BytesIO()
                    thumbnail.save(output, format='JPEG', quality=86, optimize=True)
                asset = 'assets/portraits/' + PurePosixPath(name).name
                write_public(asset, output.getvalue())
                srcset = f' srcset="{esc(relative(self.route, asset))}"'
            markup = f'<img src="{esc(src)}"{srcset} alt="{esc(alt)}" width="{width}" height="{height}" loading="lazy" decoding="async">'
            if self.information_page and not node.find_parent('a') and not getattr(self, 'media_directory', False):
                return outer('a', markup, class_='figure-link', href=src, aria_label='Open full-size image')
            return markup
        if urlsplit(value).scheme in {'http', 'https'}:
            self.register('image', alt or value, value)
            return f'<img src="{esc(value)}" alt="{esc(alt)}" loading="lazy" decoding="async">'
        self.issue(alt or name, '이미지 원본 없음', value)
        return ''

    def frame(self, src, label, original='', height='', local=False):
        self.embed_count += 1
        if not local:
            src = source_url(src)
            if src.startswith('//'):
                src = 'https:' + src
            if urlsplit(src).scheme not in {'http', 'https'}:
                self.issue(label, '임베드 URL을 확인할 수 없음', src)
                return ''
            original = original or fallback_url(src)
            self.register('embed', label, src)
            if original != src:
                self.register('embed-open', label, original)
        if height and str(height).isdigit():
            size = max(220, min(950, int(height)))
        else:
            size = 720 if local or '/embed/reporting/' in src or 'run.app' in src else 460
        open_text = '원본 열기' if self.ko else 'Open original'
        top_link = f'<a href="{esc(original)}" target="_blank" rel="noopener">{open_text}</a>' if original else ''
        permissions = 'allow-scripts allow-forms allow-popups allow-downloads'
        if not local:
            permissions += ' allow-same-origin allow-popups-to-escape-sandbox allow-presentation'
        frame = f'<iframe src="{esc(src)}" title="{esc(label)}" loading="lazy" height="{size}" sandbox="{permissions}" allow="fullscreen" allowfullscreen></iframe>'
        if urlsplit(src).hostname in {'datastudio.google.com', 'lookerstudio.google.com'}:
            frame = f'<template data-embed-report>{frame}</template>'
        return f'''<figure class="embed">
<figcaption><span>{esc(label)}</span>{top_link}</figcaption>
{frame}
</figure>'''

    def embedded_code(self, node, context):
        code = node['data-code']
        parsed = BeautifulSoup(code, 'html.parser')
        frames = parsed.select('iframe[src]')
        if frames and not parsed.find(['script', 'table']):
            return ''.join(self.frame(f['src'], f.get('title') or context, height=f.get('height', '')) for f in frames)
        if parsed.find('table') and not parsed.find('script'):
            content = parsed.body or parsed
            return ''.join(self.render(child, context) for child in content.children if not isinstance(child, Tag) or child.name != 'style')
        if self.name == 'Asean WB  IMF Dashboard.html':
            asset = 'assets/embeds/asean-wb-imf.html'
            write_public(asset, adapt_asean_dashboard(code))
            self.issue('ASEAN World Bank Dashboard', '내장 앱이 Plotly CDN, World Bank·IMF API 및 원본 코드의 CORS 프록시에 의존')
            imf = self.link('https://www.imf.org/external/datamapper/', 'Open IMF DataMapper')
            return (self.frame(relative(self.route, asset), 'ASEAN World Bank Dashboard', local=True, height=850)
                    + f'<p><a href="{esc(imf)}">Open IMF DataMapper</a></p>')
        if self.name == 'Factsheet.html':
            asset = 'assets/embeds/factsheet-map.html'
            write_public(asset, code)
            mmap = b64decode(parsed.select_one('#mmap').string)
            download = 'assets/embeds/factsheet-map.mmap'
            write_public(download, mmap)
            with ZipFile(BytesIO(mmap)) as archive:
                write_public('assets/embeds/factsheet-map.png', archive.read('Preview.png'))
                namespace = {'m': 'http://schemas.mindjet.com/MindManager/Application/2003'}
                tree = ET.fromstring(archive.read('Document.xml'))
                root = tree.find('m:OneTopic/m:Topic', namespace)

                def outline(topic):
                    text = topic.find('m:Text', namespace)
                    label = esc(text.get('PlainText', '')) if text is not None else ''
                    subtopics = topic.findall('m:SubTopics/m:Topic', namespace)
                    nested = outer('ul', ''.join(outline(child) for child in subtopics)) if subtopics else ''
                    return f'<li>{label}{nested}</li>'

                outline_html = outer('ul', outline(root))
            links = (
                f'<p class="map-actions"><a href="{esc(relative(self.route, download))}" download>Download Factsheet Map (.mmap)</a>'
                f'<a href="{esc(relative(self.route, "assets/embeds/factsheet-map.png"))}">View map preview</a></p>'
            )
            return (self.frame(relative(self.route, asset), 'Factsheet Map', local=True)
                    + links + f'<details><summary>Read map outline</summary>{outline_html}</details>')
        self.issue(context, '알 수 없는 HTML 임베드 형식')
        return ''

    def widget(self, node, context):
        placeholder = node.select_one('.CWKJXd')
        iframe = node.select_one('iframe[src]')
        code = node.select_one('[data-code]')
        if code is not None:
            return self.embedded_code(code, context)
        if iframe is not None:
            label = iframe.get('aria-label') or iframe.get('title') or context
            if label == 'IFRAME':
                label = context
            link = node.select_one('[data-embed-open-url]')
            original = link.get('data-embed-open-url') if link else ''
            return self.frame(iframe['src'], label, original, iframe.get('height', ''))
        if placeholder is not None:
            label = get_text(placeholder)
            section = node.find_parent('section')
            recovered = RECOVERED_EMBEDS.get(section.get('id')) if section is not None else None
            if recovered and recovered['page'] == self.name:
                name = recovered['label']
                return self.frame(recovered['src'], name, recovered['open'])
            self.issue(label, 'Google Sites 내보내기에 로드 실패 자리표시자만 있으며 원본 URL 없음')
            text = '원본 링크 없음' if self.ko else 'Original source unavailable'
            return f'<p class="resource-unavailable"><strong>{esc(label)}</strong> · {text}</p>'
        if node.select_one('a[href]'):
            return ''.join(self.render(child, context) for child in node.children)
        self.issue(context, '내보낸 임베드에 원본 URL 없음')
        return ''

    def render(self, node, context):
        if isinstance(node, Comment):
            return ''
        if isinstance(node, NavigableString):
            return esc(node)
        if not isinstance(node, Tag):
            return ''
        cls = set(node.get('class', []))
        name = node.name
        if cls & IGNORED_CLASSES or name in {'script', 'style', 'svg', 'button'}:
            return ''
        identifier = self.id(node)
        if name == 'img':
            return self.image(node)
        if node.has_attr('data-code'):
            return self.embedded_code(node, context)
        if 'OWlOyc' in cls:
            content = self.widget(node, context)
            return outer('div', content, id=identifier) if identifier else content
        if name == 'iframe':
            if node.get('src'):
                return self.frame(node['src'], node.get('aria-label') or context, height=node.get('height', ''))
            self.issue(context, '내보낸 iframe에 주소 없음')
            return ''
        text = ''.join(self.render(child, context) for child in node.children)
        if name == 'a':
            label = get_text(node) or node.get('aria-label') or node.get('title') or context
            if not text.strip():
                text = esc(label)
            href = self.link(node['href'], label) if node.get('href') else ''
            if not href:
                return outer('span', text, id=identifier) if identifier else text
            is_korean = href == KOREAN
            css = 'button source-button' if 'FKF6mc' in cls else ''
            external = node.get('target') == '_blank' and href.startswith(('https://', 'http://'))
            accessible_name = f'{label} — {context}' if label.lower() in {'click here', 'here'} else ''
            return outer('a', text, href=href, id=identifier, class_=css, target='_blank' if external else '',
                         rel='noopener' if external else '', lang='ko' if is_korean else '',
                         aria_label=accessible_name, hreflang='ko' if is_korean else '')
        if name == 'span':
            if style_value(node, 'font-weight') in {'700', '800', '900', 'bold'}:
                text = outer('strong', text)
            if style_value(node, 'font-style') == 'italic':
                text = outer('em', text)
            vertical = style_value(node, 'vertical-align')
            if vertical in {'super', 'sub'}:
                text = outer('sup' if vertical == 'super' else 'sub', text)
            return outer('span', text, id=identifier) if identifier else text
        if name in HTML_TAGS:
            if name == 'h1':
                name = 'h2'
            if name in {'th', 'td'}:
                return outer(name, text, id=identifier, scope='col' if name == 'th' and not node.get('scope') else node.get('scope'),
                             colspan=node.get('colspan'), rowspan=node.get('rowspan'))
            if name == 'table':
                return outer('div', outer(name, text, id=identifier), class_='table-scroll', tabindex='0', role='region', aria_label=context)
            if not text.strip() and name not in {'br', 'hr'}:
                return outer('span', '', id=identifier, class_='source-anchor') if identifier else ''
            return outer(name, text, id=identifier, start=node.get('start') if name == 'ol' else '')
        if identifier:
            if not text.strip():
                return outer('span', '', id=identifier, class_='source-anchor')
            wrapper = 'div' if node.find(list(BLOCKS | {'div', 'iframe', 'img'})) else 'span'
            return outer(wrapper, text, id=identifier)
        return text

    def section(self, sec, footer=False):
        css = set(sec.get('class', []))
        identifier = self.id(sec)
        heading = sec.find(list(HEADINGS))
        previous_context = getattr(self, 'section_context', title(self.doc))
        context = get_text(heading) if heading else previous_context
        if not footer:
            self.section_context = context
        column_root = sec.select_one('.mYVXT > .LS81yb')
        columns = [] if column_root is None else [
            col for col in column_root.find_all(recursive=False) if 'JNdkSc' in col.get('class', []) and is_meaningful(col)
        ]
        media_directory = not footer and self.name in MEDIA_DIRECTORIES and len(columns) > 1 and all(
            len(col.find_all('img')) == 1 and any(get_text(a) for a in col.select('a[href]'))
            for col in columns
        )
        text_directory = self.information_page and len(columns) > 1 and all(
            col.find(list(HEADINGS)) for col in columns
        ) and not sec.find(['img', 'iframe'])
        self.media_directory = media_directory or footer
        if media_directory:
            tiles = ''.join(media_tile(self.render(col, context)) for col in columns)
            content = outer('div', tiles, class_='media-directory')
        elif len(columns) > 1:
            classes = 'source-grid'
            if len(columns) == 2 and (any(col.find('img') for col in columns) or footer):
                first_media = columns[0].find('img') and not get_text(columns[0])
                last_media = columns[-1].find('img') and not get_text(columns[-1])
                if first_media and not last_media:
                    classes += ' media-first'
                elif last_media and not first_media:
                    classes += ' media-last'
            if has_only_link(sec):
                classes += ' link-grid'
            if text_directory:
                classes += ' text-directory'
            content = ''.join(outer('div', self.render(col, context), class_='source-column') for col in columns)
            content = outer('div', content, class_=classes)
        else:
            content = self.render(columns[0], context) if columns else ''.join(self.render(child, context) for child in sec.children)
        self.media_directory = False
        if not is_meaningful(sec):
            return outer('div', content, id=identifier, class_='source-empty')
        classes = ['source-section']
        if ('qeLZfd' in css or 'lQAHbd' in css) and not footer:
            classes.append('source-highlight')
        if self.name in {'Home.html', 'Home_backup.html', 'Annoncement.html', 'Who we are.html'} and heading and sec.find('img'):
            classes.append('feature-block')
        if has_only_link(sec):
            classes.append('link-section')
        if heading or sec.find('img') or sec.find('iframe') or sec.find('ul') or sec.find('ol'):
            classes.append('source-spaced')
        if self.name == 'Who we are.html' and not footer and heading:
            return profile_card(content, identifier)
        if self.name == 'What we do.html' and not footer:
            if heading and 'greetings from asia regional information center' in context.lower():
                classes.append('director-letter')
            if heading and 'publications' in context.lower():
                self.in_publications = True
            elif heading and ('work in progress' in context.lower() or 'major projects' in context.lower()):
                self.in_publications = False
            elif self.in_publications and not heading and not sec.find(['img', 'iframe', 'ul', 'ol']):
                classes.append('publication-entry')
                entry_frag = BeautifulSoup(content, 'html.parser')
                for child in entry_frag.find_all('div', recursive=False):
                    if get_text(child).startswith(('Abstract', '초록')):
                        child['class'] = [*child.get('class', []), 'publication-abstract']
                content = str(entry_frag)
        if self.information_page and not footer:
            if heading and context.lower() == 'how to use aric data service':
                classes.append('data-guide')
                content = format_data_steps(content)
            if self.name == 'Regional Statistics Bureau.html':
                classes.append('region-card')
                content = format_region_links(content)
            if sec.find('iframe') and heading and sec.select_one('.FKF6mc'):
                classes.append('dataset-panel')
            if heading and get_text(sec) == context and not sec.find(['img', 'iframe']):
                classes.append('info-heading')
            if len(columns) == 1 and sec.find('ul') and not sec.find(['img', 'iframe']) and self.name in {
                'Data Service.html', 'Data Literacy.html', 'Data Comparison.html',
            }:
                classes.append('info-panel')
        return outer('div', content, id=identifier, class_=' '.join(classes))

    def content(self, selected=None):
        source = [sec for sec in sections(self.doc) if not sec.find_parent('footer')]
        banner = next((sec for sec in source if 'LB7kq' in sec.get('class', [])), None)
        heading = banner and banner.find(list(HEADINGS))
        page_title = get_text(heading) if heading else title(self.doc)
        if self.name == 'Home.html':
            page_title = 'Asia Regional Information Center'
        banner_ids = ''
        heading_id = ''
        if banner is not None:
            for node in [banner, *banner.find_all(id=True)]:
                value = self.id(node)
                if node is heading:
                    heading_id = value
                else:
                    banner_ids += outer('span', '', id=value, class_='source-anchor') if value else ''
        body = []
        for position, sec in enumerate(source, 1):
            if sec is not banner and (selected is None or position in selected):
                self.section_number = position
                body.append(self.section(sec))
        if self.name == 'Data Service.html':
            landing_links = [
                ('Socio-economic Data.html', 'Socio-economic Data', 'Socioeconomic Index, World Bank, and UN SDGs'),
                ('Regional Statistics Bureau.html', 'Regional Statistics Bureau', 'National and regional statistics'),
                ('COVID-19 Data.html', 'COVID-19 Data', 'Datasets and metadata'),
            ]
            links = ''.join(
                f'<a class="shortcut" href="{esc(relative(self.route, self.routes[name]))}"><strong>{esc(label)}</strong><span>{esc(detail)}</span></a>'
                for name, label, detail in landing_links
            )
            body.insert(0, f'<nav class="data-shortcuts" aria-label="Browse datasets">{links}</nav>')
        if self.name == 'Who we are.html':
            body = [outer('div', '\n'.join(body), class_='profile-list')]
        self.section_number = 'footer'
        footer = '\n'.join(self.section(sec, footer=True) for sec in sections(self.doc) if sec.find_parent('footer'))
        return page_title, heading_id, banner_ids, '\n'.join(body), footer


def paths_from_audit(docs):
    data = json.loads((AUDIT / 'public-routes.json').read_text(encoding='utf-8'))
    confirmed = data['routes']
    routes = {}
    legacy = dict(STALE_ROUTES)
    for name in docs:
        known = confirmed.get(name, [])
        if known:
            route = min(known, key=len)
        else:
            route = UNKNOWN_ROUTES[name]
        routes[name] = route.removeprefix('/').rstrip('/') + '/' if route != '/' else ''
        legacy.update({path: name for path in known})
    return routes, legacy, data


def link_to(page, target, label, current=False, nav_index=None):
    return outer('a', esc(label), href=relative(page.route, target),
                 aria_current='page' if current else '',
                 data_nav_index=str(nav_index) if nav_index is not None else '')


CATEGORY_KICKERS = {
    'Who we are.html': 'About ARIC',
    'Data Service.html': 'Data Service',
    'Factsheet.html': 'Factsheets',
    'Research  Projects.html': 'Research & Projects',
    'Annoncement.html': 'News & Archive',
}


def theme_shell(page, heading, heading_id, banner_ids, body, footer, side, current_key, posts=None):
    local = lambda dest: esc(relative(page.route, dest))
    primary = ''.join(
        '<li>' + link_to(page, HOME_UPDATES if name == 'Annoncement.html' else page.routes[name],
                         ko if page.ko else label, current_key == name, nav_index=idx) + '</li>'
        for idx, (label, name, ko) in enumerate(NAV)
    )
    brand = '서울대학교 아시아연구소 아시아지역정보센터' if page.ko else 'SNU ARIC'
    nav_name = '주 메뉴' if page.ko else 'Main navigation'
    lang_link = f'<a class="language-link" href="{KOREAN}" lang="ko" hreflang="ko">한국어</a>'
    logo = local(ASSET_PREFIX + LOGO)
    index = posts is not None
    print_title = heading if index else heading + ' | SNU ARIC'
    share_metadata = ''.join(
        f'<meta {attribute}="{key}" content="{esc(content)}">\n'
        for attribute, key, content in home_share_metadata(page.lang)
    ) if index else ''
    share_image = f'<link rel="image_src" href="{HOME_SHARE_IMAGE}">\n' if index else ''
    noindex = '<meta name="robots" content="noindex">' if page.name in SOURCE_ONLY or page.name in UNKNOWN_ROUTES else ''
    classes = 'home' if index else 'inner'
    if page.information_page:
        classes += ' information-page'
    landmark = '본문 바로가기' if page.ko else 'Skip to content'
    mobile = '메뉴' if page.ko else 'Menu'
    back_to_top_label = '맨 위로' if page.ko else 'Back to top'
    kicker = '연구 및 프로젝트' if page.ko else CATEGORY_KICKERS.get(current_key, 'SNU ARIC')
    mobile_nav = f'<details class="mobile-menu"><summary><span class="menu-icon" aria-hidden="true"></span>{mobile}</summary><nav aria-label="{nav_name}"><ul>{primary}<li>{lang_link}</li></ul></nav></details>'
    main = posts if index else f'''<article class="post aric-post">
<header class="page-heading" data-kicker="{esc(kicker)}">
<div class="title">{banner_ids}<h1{id_if(heading_id)}>{esc(heading)}</h1></div>
</header>
<div class="source-content">
{body}
</div>
</article>'''
    fragment_script = f'<script defer src="{local("assets/js/home-fragments.js")}"></script>' if index else ''
    ui_script = f'<script defer src="{local("assets/js/aric-ui.js")}"></script>'
    return f'''<!doctype html>
<!-- Future Imperfect by HTML5 UP (html5up.net), adapted for SNU ARIC. CC BY 3.0. -->
<html lang="{page.lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{noindex}
<title>{esc(print_title)}</title>
{share_metadata}{share_image}<link rel="icon" href="{logo}" type="image/jpeg">
<script>try{{var d=sessionStorage.getItem('aric-nav-dir');if(d){{document.documentElement.dataset.navDir=d;}}}}catch(e){{}}</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Serif+KR:wght@500;700&family=Source+Serif+4:ital,opsz,wght@0,8..60,400..700;1,8..60,400..600&display=swap" media="print" onload="this.media='all'">
<link rel="stylesheet" href="{local('assets/css/future-imperfect.css')}">
<link rel="stylesheet" href="{local('assets/css/aric.css')}">
{fragment_script}
{ui_script}
</head>
<body class="{classes}">
<a class="skip-link" href="#main">{landmark}</a>
<header id="header">
<a class="header-brand" href="{local('')}">{brand}</a>
<nav class="links desktop-menu" aria-label="{nav_name}"><ul>{primary}</ul></nav>
<div class="desktop-language">{lang_link}</div>
{mobile_nav}
<div id="scroll-progress" aria-hidden="true"></div>
</header>
<div id="wrapper">
{side}
<main id="main" tabindex="-1">
{main}
</main>
<footer id="footer" class="aric-footer">
{footer}
<p class="design-credit">Design adapted from <a href="https://html5up.net/future-imperfect">Future Imperfect by HTML5 UP</a> · <a href="{local('LICENSE-HTML5-UP.txt')}">CC BY 3.0</a></p>
</footer>
</div>
<button id="back-to-top" type="button" aria-label="{esc(back_to_top_label)}" aria-hidden="true" tabindex="-1"><span aria-hidden="true">↑</span></button>
</body>
</html>
'''


def id_if(value):
    return f' id="{esc(value)}"' if value else ''


def section_for(name, route):
    if name == 'Home.html':
        return 'Home.html'
    if route.startswith('home/'):
        return 'Who we are.html'
    if route.startswith('data-service/'):
        return 'Data Service.html'
    if route.startswith('research-projects/factsheet/') or name == 'ASEAN  Korea in Figures.html':
        return 'Factsheet.html'
    if route.startswith('research-projects/'):
        return 'Research  Projects.html'
    if route.startswith('notice/'):
        return 'Annoncement.html'
    return ''


SIDEBAR = {
    'Home.html': ('Explore ARIC', ('Who we are.html', 'ASEAN  Korea in Figures.html', 'Socio-economic Data.html', 'Research  Projects.html', 'Annoncement.html')),
    'Who we are.html': ('About ARIC', ('Who we are.html', 'What we do.html')),
    'Data Service.html': ('Data Service', ('Data Service.html', 'Socio-economic Data.html', 'Socioeconomic Index.html', 'World Bank Indicator.html', 'UN SDGs.html', 'Regional Statistics Bureau.html', 'COVID-19 Data.html')),
    'Factsheet.html': ('Factsheets', ('Factsheet.html', 'ASEAN  Korea in Figures.html', 'Country Factsheet.html', 'Overview Factsheet.html', 'Government Sector.html', 'Healthcare Factsheet.html', 'Migration.html', 'Trade.html')),
    'Research  Projects.html': ('Research & Projects', ('Research  Projects.html', 'Country Report.html', 'Asean WB  IMF Dashboard.html', 'SDGs Progress 2021.html', 'QDEB Dashboard.html', 'Data Literacy.html')),
    'Annoncement.html': ('News', ('Annoncement.html', 'Notice.html', 'Events.html', 'ARIC in Research.html')),
}


def sidebar(page, docs, category):
    if category not in SIDEBAR:
        return ''
    label, links = SIDEBAR[category]
    entries = []
    for name in links:
        label_text = {'Annoncement.html': 'Announcements', 'Asean WB  IMF Dashboard.html': 'ASEAN WB & IMF Dashboard'}.get(name, title(docs[name]))
        entries.append(outer('li', link_to(page, page.routes[name], label_text, page.name == name)))
    breadcrumb = ''
    parents = [name for name, route in page.routes.items() if route and page.route != route and page.route.startswith(route)]
    if parents:
        parent = max(parents, key=lambda n: len(page.routes[n]))
        breadcrumb = outer('p', link_to(page, page.routes[parent], '← ' + title(docs[parent])), class_='parent-link')
    if category == 'Annoncement.html':
        entries.insert(0, outer('li', link_to(page, HOME_UPDATES, "What's New", page.route == HOME_UPDATES)))
    if category == 'Who we are.html':
        entries.append(outer('li', link_to(page, HOME_OVERVIEW, 'Data, research & partners', page.route == HOME_OVERVIEW)))
    return f'<aside id="sidebar"><nav aria-label="{esc(label)}"><h2>{esc(label)}</h2>{breadcrumb}<ul>{"".join(entries)}</ul></nav></aside>'


def home_content(page, heading, updates):
    lead, asean, seminar = updates
    lead_href, asean_href, seminar_href = (
        anchor_url('', HOME_UPDATES, fragment=update['id']) for update in updates
    )
    about_href = relative('', page.routes['Who we are.html'])
    data_href = relative('', page.routes['Data Service.html'])
    asean_factsheet_href = relative('', page.routes['ASEAN  Korea in Figures.html'])
    socio_economic_href = relative('', page.routes['Socio-economic Data.html'])
    seminar_title = get_text(seminar.find('li')).removeprefix('Title: ')
    return f'''<section class="home-hero" aria-labelledby="home-title">
<div class="home-hero-copy">
<div class="home-affiliation">
<img src="{relative('', ASSET_PREFIX + LOGO)}" width="245" height="249" alt="">
<span>Seoul National University Asia Center</span>
</div>
<h1 id="home-title">{esc(heading)}</h1>
<p class="home-korean-name" lang="ko">서울대학교 아시아연구소 아시아지역정보센터</p>
<p class="home-mission">We collect and analyze data on Asian countries and regions and make it available for comparative research.</p>
<div class="home-actions">
<a class="button primary-action" id="h.68973d73b165950c_0" href="{about_href}">About ARIC</a>
<a class="button" href="{data_href}">Explore data</a>
</div>
</div>
</section>
<section class="home-section" aria-labelledby="home-updates">
<div class="home-section-heading">
<h2 id="home-updates">Featured updates</h2>
<a href="{relative('', HOME_UPDATES)}">All updates</a>
</div>
<div class="home-card-grid">
<article class="home-update">
<a href="{asean_factsheet_href}">
<div class="home-update-image home-update-publication"><img src="{relative('', COVER)}" alt="" width="1066" height="1635" loading="lazy" decoding="async"></div>
<div class="home-update-copy"><p class="home-update-kind">Publication</p><h3>{esc(EDITION)}</h3></div>
</a>
</article>
<article class="home-update">
<a href="https://gdi.snu.ac.kr/CR/">
<div class="home-update-image home-update-country"><img src="assets/home/world-land.webp" alt="" width="1050" height="390" loading="lazy" decoding="async"></div>
<div class="home-update-copy"><p class="home-update-kind">Research</p><h3>GDI Country Studies</h3></div>
</a>
</article>
<article class="home-update">
<a href="{lead_href}">
<div class="home-update-image">{page.image(lead.find('img'))}</div>
<div class="home-update-copy"><p class="home-update-kind">Data analysis</p><h3>Understanding the Iran–Israel conflict through data</h3></div>
</a>
</article>
<article class="home-update">
<a href="{asean_href}">
<div class="home-update-image home-update-dashboard">{page.image(asean.find('img'))}</div>
<div class="home-update-copy"><p class="home-update-kind">Dashboard</p><h3>ASEAN Visualization Dashboard</h3></div>
</a>
</article>
<article class="home-update">
<a href="{anchor_url('', HOME_UPDATES, fragment=VALUES_SEMINAR_ID)}">
<div class="home-update-image home-update-values-seminar"><img src="{VALUES_SEMINAR_POSTER}" alt="" width="842" height="1191" loading="lazy" decoding="async" referrerpolicy="no-referrer"></div>
<div class="home-update-copy"><p class="home-update-kind">Seminar · Sep 4, 2026</p><h3>{esc(VALUES_SEMINAR_TITLE)}</h3></div>
</a>
</article>
<article class="home-update">
<a href="{seminar_href}">
<div class="home-update-image home-update-seminar">{page.image(seminar.find('img'))}</div>
<div class="home-update-copy">
<p class="home-update-kind">Seminar · Oct 16–Dec 4, 2025</p>
<h3>{esc(seminar_title)}</h3>
</div>
</a>
</article>
</div>
</section>
<section class="home-section" aria-labelledby="home-resources">
<div class="home-section-heading">
<h2 id="home-resources">Data &amp; resources</h2>
<a href="{relative('', HOME_OVERVIEW)}">Data, research &amp; partners</a>
</div>
<ul id="h.3f7030b351b9529c_1" class="home-card-grid home-resources">
<li id="h.3f7030b351b9529c_21"><a href="{asean_factsheet_href}">ASEAN Factsheet</a></li>
<li id="h.3f7030b351b9529c_6"><a href="{socio_economic_href}">Socio-economic Data</a></li>
<li id="h.4feaf6ded8f3a18_0"><a href="http://megaasiaportal.snuac.ac.kr/" target="_blank" rel="noopener">Mega Asia Portal</a></li>
</ul>
<p id="h.24dcfc90a3ab18ae_57" class="home-language"><a id="h.24dcfc90a3ab18ae_54" href="{KOREAN}" lang="ko" hreflang="ko">한국어 사이트</a></p>
</section>'''


def values_seminar_notice():
    return f'''<section class="source-section feature-block source-spaced" id="{VALUES_SEMINAR_ID}">
<div class="source-grid media-first">
<div class="source-column">
<a class="figure-link" href="{VALUES_SEMINAR_POSTER}">
<img src="{VALUES_SEMINAR_POSTER}" alt="Seminar poster and full program" width="842" height="1191" loading="lazy" decoding="async" referrerpolicy="no-referrer">
</a>
</div>
<div class="source-column">
<h2>{esc(VALUES_SEMINAR_TITLE)}</h2>
<ul>
<li><time datetime="2026-09-04T16:00:00+09:00">Friday, September 4, 2026</time> · 16:00–18:00 (KST)</li>
<li>Room 304, Seoul National University Asia Center</li>
</ul>
<p>Co-hosted by the Asia Regional Information Center and the Center for Regional Humanities at Seoul National University Asia Center.</p>
<h3>Seminar program</h3>
<ol>
<li>Regional case studies</li>
<li>Thematic studies</li>
<li>General discussion chaired by Dong-Kyun Im (Seoul National University)</li>
</ol>
<p><a href="{VALUES_SEMINAR_EVENT}">Official event details and review</a></p>
</div>
</div>
</section>'''


def write_home(docs, routes, legacy):
    doc = docs['Home.html']
    source = [sec for sec in sections(doc) if not sec.find_parent('footer')]
    for route, (_, positions) in HOME_SUBPAGES.items():
        for position in positions:
            sec = source[position - 1]
            HOME_FRAGMENTS.update({element['id']: route for element in [sec, *sec.select('[id^="h."]')]})

    page = Page('Home.html', doc, '', routes, legacy)
    heading, _, _, _, footer = page.content(selected={1, 2})
    home_posts = home_content(page, heading, source[3:6])
    html = theme_shell(page, heading, '', '', '', footer, '', 'Home.html', posts=home_posts)
    write_public('index.html', html)
    archive_ids = set()
    for route, (label, positions) in HOME_SUBPAGES.items():
        archive = Page('Home.html', doc, route, routes, legacy)
        _, _, _, body, archive_footer = archive.content(selected=positions)
        category = 'Annoncement.html' if route == HOME_UPDATES else 'Who we are.html'
        if route == HOME_UPDATES:
            entries = BeautifulSoup(body, 'html.parser')
            entries.find(id=source[5]['id']).insert_before(
                BeautifulSoup(values_seminar_notice(), 'html.parser').section
            )
            archive_links = entries.find('div', class_='source-section')
            archive_links['class'].append('archive-links')
            announcement = archive_links.find('a')
            announcement['class'] = ['button']
            announcement['aria-label'] = 'Announcements'
            hidden = entries.new_tag('span', attrs={'class': 'visually-hidden', 'aria-hidden': 'true'})
            hidden.string = get_text(announcement)
            announcement.clear()
            announcement.append(hidden)
            announcement.append('Announcements')
            events = entries.new_tag('a', href=relative(route, routes['Events.html']), attrs={'class': 'button'})
            events.string = 'Events'
            archive_links.append(events)
            body = outer('div', str(entries), class_='updates-flow')
        else:
            body = outer('div', body, class_='overview-flow')
        html = theme_shell(archive, label, '', '', body, archive_footer, sidebar(archive, docs, category), category)
        write_public(route + 'index.html', html)
        archive_ids.update(tag['id'] for tag in BeautifulSoup(body, 'html.parser').select('[id]'))
    for identifier in HOME_FRAGMENTS.keys() - archive_ids:
        del HOME_FRAGMENTS[identifier]
    fragment_routes = json.dumps(HOME_FRAGMENTS, ensure_ascii=False, indent=2)
    write_public('assets/js/home-fragments.js', f'''const archivePaths = {fragment_routes};
function openArchivedSection() {{
  const hash = location.hash.slice(1);
  if (Object.hasOwn(archivePaths, hash) && !document.getElementById(hash)) {{
    location.replace(new URL(archivePaths[hash] + location.search + location.hash, location.href));
  }}
}}
openArchivedSection();
addEventListener('hashchange', openArchivedSection);
''')


def write_reports(docs, routes, data):
    confirmed = data['routes']
    rows = []
    for name, route in sorted(routes.items(), key=lambda pair: pair[1]):
        old = confirmed.get(name, [''])
        for path in old:
            status = '동일 경로, 끝 슬래시 정규화' if path and (path == '/' + route.rstrip('/') or path == '/') else '확인된 별칭'
            if not path:
                status = '기존 공개 주소 미확인'
            rows.append([name, title(docs[name]), ORIGIN + quote(path, safe='/') if path else '', '/' + quote(route, safe='/'), status])
    for path, name in STALE_ROUTES.items():
        rows.append([name, title(docs[name]), ORIGIN + path, '/' + routes[name], '원본 링크에서 발견, 기존 주소 응답 없음. 배포 시 301 선택'])
    for identifier, route in HOME_FRAGMENTS.items():
        rows.append(['Home.html', HOME_SUBPAGES[route][0], ORIGIN + '/#' + identifier,
                     '/' + route + '#' + identifier, '홈 섹션 이동. 기존 프래그먼트 자동 연결'])
    write_csv('URL-MAPPING.csv', ['원본 파일', '원본 제목', '기존 URL', '새 경로', '상태'], rows)
    write_csv('MISSING-ITEMS.csv', ['원본 페이지', '새 경로', '원본 섹션', '항목', '상태', 'URL'], ISSUES)
    write_csv('EXTERNAL-REFERENCES.csv', ['원본 페이지', '새 경로', '원본 섹션', '유형', '항목', 'URL'], INVENTORY)
    manifest = {
        'pages': routes, 'public_aliases': confirmed, 'public_without_export': data['unmatched_public'],
        'assets': sorted(ASSETS), 'asset_uses': dict(ASSET_USES),
        'extra_pages': list(HOME_SUBPAGES), 'home_fragments': HOME_FRAGMENTS,
    }
    (AUDIT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    docs = export_docs()
    routes, legacy, data = paths_from_audit(docs)
    setup_assets()
    write_home(docs, routes, legacy)
    for name, doc in docs.items():
        if name == 'Home.html':
            continue
        route = routes[name]
        page = Page(name, doc, route, routes, legacy)
        category = section_for(name, route)
        heading, heading_id, banner_ids, body, footer = page.content()
        html = theme_shell(page, heading, heading_id, banner_ids, body, footer, sidebar(page, docs, category), category)
        write_public(route + 'index.html', html)
    write_public('home/index.html', '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<script>if (location.hash) location.replace('../' + location.search + location.hash);</script>
<meta http-equiv="refresh" content="0; url=../"><title>SNU ARIC</title><link rel="canonical" href="../">
</head><body><p><a href="../">Continue to the SNU ARIC homepage</a></p></body></html>
''')
    for path, name in STALE_ROUTES.items():
        route = path.strip('/') + '/'
        href = relative(route, routes[name])
        write_public(route + 'index.html', f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="0; url={esc(href)}"><title>{esc(title(docs[name]))} | SNU ARIC</title>
<link rel="canonical" href="{esc(href)}"></head><body><p><a href="{esc(href)}">{esc(title(docs[name]))}</a></p></body></html>
''')
    update_publication(PUBLIC)
    build_korean(PUBLIC)
    write_reports(docs, routes, data)
    print(f'{len(docs)} export pages, {len(ASSETS)} exported assets, {len(INVENTORY)} external references, {len(ISSUES)} recorded issues')


if __name__ == '__main__':
    main()

