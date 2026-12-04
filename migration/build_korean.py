"""Generate Korean pages from the static site's English-route pages and shared assets."""

from pathlib import Path, PurePosixPath
import posixpath
import re
from urllib.parse import quote, unquote, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Comment, NavigableString

from update_factsheet_pages import update_factsheet_pages
from update_asean_publication import YEARBOOK_ROUTE

ROOT = Path(__file__).resolve().parents[1] / 'public'
GLOSSARY = Path(__file__).with_name('ko.tsv')
LEGACY_KOREAN = 'https://sites.google.com/view/snuarickor/home'
ARIC_URL = 'https://aric-static.vercel.app/'
HOME_SHARE_IMAGE = ARIC_URL + 'assets/home/aric-share-card-v2.jpg'


def home_share_metadata(lang):
    if lang == 'ko':
        title = '서울대학교 아시아연구소 아시아지역정보센터'
        description = '아시아 각국과 지역의 데이터, 국가 팩트시트, 비교 연구 자료를 제공합니다.'
        image_alt = '서울대학교 아시아연구소 아시아지역정보센터의 영문·국문 이름과 아시아 지도'
        url = ARIC_URL + 'ko/'
        locale = 'ko_KR'
    else:
        title = 'Asia Regional Information Center'
        description = 'Explore Asian country data, factsheets, and comparative research from the Seoul National University Asia Center.'
        image_alt = 'Asia Regional Information Center in English and Korean, alongside a map of Asia'
        url = ARIC_URL
        locale = 'en_US'

    return [
        ('name', 'description', description),
        ('property', 'og:type', 'website'),
        ('property', 'og:title', title),
        ('property', 'og:description', description),
        ('property', 'og:url', url),
        ('property', 'og:locale', locale),
        ('property', 'og:image', HOME_SHARE_IMAGE),
        ('property', 'og:image:secure_url', HOME_SHARE_IMAGE),
        ('property', 'og:image:type', 'image/jpeg'),
        ('property', 'og:image:width', '1200'),
        ('property', 'og:image:height', '630'),
        ('property', 'og:image:alt', image_alt),
        ('name', 'twitter:card', 'summary_large_image'),
        ('name', 'twitter:title', title),
        ('name', 'twitter:description', description),
        ('name', 'twitter:image', HOME_SHARE_IMAGE),
        ('name', 'twitter:image:alt', image_alt),
    ]


def normalized(text):
    return ' '.join(text.split()).casefold()


def relative_route(source_folder, target_folder):
    path = posixpath.relpath(target_folder.as_posix(), source_folder.as_posix())
    return quote(path, safe='/') + '/'


def localize_url(value, folder, site_root):
    parts = urlsplit(value)
    if parts.scheme or parts.netloc or not parts.path:
        return value
    base = '.' if parts.path.startswith('/') else folder.as_posix()
    target = PurePosixPath(posixpath.normpath(posixpath.join(base, unquote(parts.path.lstrip('/')))))
    if target in {PurePosixPath(YEARBOOK_ROUTE), PurePosixPath(YEARBOOK_ROUTE) / 'index.html'}:
        return urlunsplit(parts._replace(path=relative_route(PurePosixPath('ko') / folder, PurePosixPath(YEARBOOK_ROUTE))))
    if (site_root / target / 'index.html').is_file():
        return urlunsplit(parts._replace(path=relative_route(folder, target)))
    if target.name == 'index.html' and (site_root / target).is_file():
        return urlunsplit(parts._replace(path=relative_route(folder, target.parent)))
    path = posixpath.relpath(target.as_posix(), (PurePosixPath('ko') / folder).as_posix())
    return urlunsplit(parts._replace(path=quote(path, safe='/')))


def translate(text, glossary):
    key = normalized(text)
    if key in glossary:
        return glossary[key]
    if key.startswith(('← ', '- ')):
        result = translate(key[2:], glossary)
        return f'{text.strip()[:2]}{result}' if result else None
    if key.endswith(' | snu aric') and key[:-11] in glossary:
        return glossary[key[:-11]] + ' | 서울대학교 아시아연구소 아시아지역정보센터'
    if key.startswith('sdgs progress in '):
        country = glossary.get(key.removeprefix('sdgs progress in '))
        if country:
            return f'{country} 지속가능발전목표 이행 현황'
    match = re.fullmatch(r'sdg\s*(\d{1,2})\s*:\s*.+', key)
    if match and (label := glossary.get(f'sdg {match[1]}')):
        return f'SDG {match[1]}: {label}'
    match = re.fullmatch(r'([abc]\. )?(definition|un definition|goal|abstract|download|metadata|preview|update)\s*([:(].*)?', text.strip(), re.I)
    if match:
        return (match[1] or '') + glossary[match[2].casefold()] + (match[3] or '')
    for prefix, ko in (
        ('Title: ', '주제: '), ('Presenter: ', '발표자: '), ('Date: ', '일시: '),
        ('Venue: ', '장소: '), ('Organized by ', '주최: '), ('Click Here — ', '자세히 보기 — '),
    ):
        if text.startswith(prefix):
            detail = text.removeprefix(prefix)
            return ko + (translate(detail, glossary) or detail)
    return None


def mark_original_prose(page, glossary):
    main = page.main
    if not main:
        return
    untranslated = [
        block for block in main.select('.source-content p, .source-content blockquote')
        if not re.search('[가-힣]', block.get_text())
        and re.search('[A-Za-z]', block.get_text())
        and len(block.get_text(' ', strip=True).split()) >= 12
        and not translate(block.get_text(' ', strip=True), glossary)
    ]
    if not untranslated:
        return
    for block in untranslated:
        if not block.find_parent(attrs={'lang': 'en'}):
            block['lang'] = 'en'
    note = page.new_tag('p', attrs={'class': 'locale-note'})
    note.string = '이 페이지에는 영어 원문 자료가 포함되어 있습니다.'
    main.select_one('.source-content').insert(0, note)


def translate_content(page, glossary):
    for tag in page.select('[aria-label], [data-kicker], img[alt], iframe[title]'):
        for attr in ('aria-label', 'data-kicker', 'alt', 'title'):
            value = tag.get(attr)
            if value and (result := translate(value, glossary)):
                tag[attr] = result

    # Some export headings style an initial letter separately from the rest of the word.
    for heading in page.select('h2, h3, h4'):
        if heading.contents and all(child.name in {'strong', 'em'} for child in heading.contents) and (
            result := translate(heading.get_text(' ', strip=True), glossary)
        ):
            heading.clear()
            heading.append(result)

    for node in page.find_all(string=True):
        if not isinstance(node, NavigableString) or isinstance(node, Comment):
            continue
        if node.parent.name in {'script', 'style', '[document]'} or node.find_parent(attrs={'lang': 'en'}):
            continue
        value = str(node)
        if result := translate(value.strip(), glossary):
            left = value[:len(value) - len(value.lstrip())]
            right = value[len(value.rstrip()):]
            node.replace_with(left + result + right)
    if page.title and page.h1:
        title = page.h1.get_text(' ', strip=True)
        if 'home' not in page.body.get('class', []):
            title += ' | 서울대학교 아시아연구소 아시아지역정보센터'
        page.title.string = title


def set_alternate(page, language, href):
    tag = page.select_one(f'link[rel="alternate"][hreflang="{language}"]')
    if tag is None:
        tag = page.new_tag('link', rel='alternate', hreflang=language)
        page.head.append(tag)
    tag['href'] = href


def language_picker(page, href, lang, label):
    for link in page.select(f'a.language-link, a[hreflang="ko"], a[href="{LEGACY_KOREAN}"]'):
        link['href'] = href
        link['lang'] = link['hreflang'] = lang
        link.attrs.pop('target', None)
        link.attrs.pop('rel', None)
        link.string = label


def build_korean(site_root=ROOT):
    glossary = {}
    for line in GLOSSARY.read_text(encoding='utf-8').splitlines():
        if line:
            key, value = line.split('\t', 1)
            glossary[normalized(key)] = value
    glossary['update'] = '업데이트'

    sources = sorted(
        file for file in site_root.rglob('index.html')
        if file.relative_to(site_root).parts[0] not in {'ko', 'assets'}
        and file.parent.relative_to(site_root).as_posix() != YEARBOOK_ROUTE
    )
    for source in sources:
        folder = PurePosixPath(source.parent.relative_to(site_root).as_posix())
        original = source.read_text(encoding='utf-8')
        korean = BeautifulSoup(original, 'html.parser')
        korean.html['lang'] = 'ko'
        for alternate in korean.select('link[rel="alternate"][hreflang="ko"]'):
            alternate.decompose()
        for tag in korean.select('a[href], link[href], img[src], script[src], iframe[src], audio[src], video[src], source[src], video[poster]'):
            for attr in ('href', 'src', 'poster'):
                if tag.has_attr(attr):
                    tag[attr] = localize_url(tag[attr], folder, site_root)
        for image in korean.select('[srcset]'):
            candidates = [candidate.strip().split() for candidate in image['srcset'].split(',')]
            image['srcset'] = ', '.join(' '.join([localize_url(candidate[0], folder, site_root), *candidate[1:]]) for candidate in candidates if candidate)
        translate_content(korean, glossary)
        mark_original_prose(korean, glossary)

        if 'home' in korean.body.get('class', []):
            name = korean.select_one('.home-korean-name')
            name['class'] = ['home-english-name']
            name['lang'] = 'en'
            name.string = 'Asia Regional Information Center'
            for attribute, key, content in home_share_metadata('ko'):
                tag = korean.head.find('meta', attrs={attribute: key})
                if tag is None:
                    tag = korean.new_tag('meta', attrs={attribute: key})
                    korean.head.append(tag)
                tag['content'] = content
        to_english = relative_route(PurePosixPath('ko') / folder, folder)
        to_korean = relative_route(folder, PurePosixPath('ko') / folder)
        language_picker(korean, to_english, 'en', 'English')
        set_alternate(korean, 'en', to_english)

        target = site_root / 'ko' / folder / 'index.html'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(korean), encoding='utf-8')
        # Preserve the existing HTML serialization at the English URLs.
        english = original.replace(f'href="{LEGACY_KOREAN}"', f'href="{to_korean}"')
        alternate = re.compile(r'<link\b(?=[^>]*\brel="alternate")(?=[^>]*\bhreflang="ko")[^>]*>\n?')
        english = alternate.sub('', english).replace(
            '</head>', f'<link rel="alternate" hreflang="ko" href="{to_korean}">\n</head>'
        )
        if english != original:
            source.write_text(english, encoding='utf-8')

    update_factsheet_pages(site_root)
    return len(sources)


if __name__ == '__main__':
    print(f'{build_korean()} Korean routes generated')
