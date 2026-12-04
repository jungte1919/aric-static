"""Apply the current ASEAN & Korea in Figures edition to the migrated pages."""

from pathlib import Path
import posixpath

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1] / 'public'
PROJECTS = 'research-projects'
EDITION = '2026 ASEAN & Korea in Figures'
COVER = 'assets/publications/asean-korea-in-figures-2026-cover.webp'
PDF = 'assets/publications/asean-korea-in-figures-2026.pdf'
YEARBOOK_ROUTE = 'data-service/socio-economic-data/asean-statistical-yearbook'
YEARBOOK_LABEL = 'Explore the 2026 ASEAN–Korea statistical yearbook'
SUMMARY = (
    'The 2026 edition is the first to cover all 11 ASEAN member states, including Timor-Leste. '
    'It covers more than 100 indicators, with additions in employment, health, the environment and ICT.'
)


def update_publication(site_root=ROOT):
    project_directory = site_root / PROJECTS
    listing_path = project_directory / 'index.html'
    publication_path = project_directory / 'asean-korea-in-figures' / 'index.html'
    for asset in (COVER, PDF):
        if not (site_root / asset).is_file():
            raise FileNotFoundError(site_root / asset)

    listing = BeautifulSoup(listing_path.read_text(encoding='utf-8'), 'html.parser')
    link = listing.select_one('.tile-title[href="asean-korea-in-figures/"]')
    link.string = EDITION
    tile_image = link.find_parent('article').img
    tile_image['src'] = posixpath.relpath(COVER, PROJECTS)
    tile_image['width'], tile_image['height'] = 1066, 1635
    listing_path.write_text(str(listing), encoding='utf-8')

    publication = BeautifulSoup(publication_path.read_text(encoding='utf-8'), 'html.parser')
    current = publication.select_one('#sidebar a[aria-current="page"]')
    current.string = EDITION
    publication.h1.string = EDITION
    publication.title.string = f'{EDITION} | SNU ARIC'
    publication.find(id='h.772l57ql2yib_l').string = 'About the 2026 edition'
    section = publication.find(id='h.494115e1d2b65cd1_0')
    cover_link, cover_image = section.a, section.img
    folder = publication_path.parent.relative_to(site_root).as_posix()
    cover_link['href'] = cover_image['src'] = posixpath.relpath(COVER, folder)
    cover_image['alt'] = f'{EDITION} cover'
    cover_image['width'], cover_image['height'] = 1066, 1635
    summary = publication.find(id='h.1992edd9cd943cb6_31')
    summary.clear()
    paragraph = publication.new_tag('p')
    paragraph.string = SUMMARY
    summary.append(paragraph)
    publication.find(id='h.scq5dbdvu3lh_l').string = 'Download'
    download = publication.find(id='h.362d0252f1eaf633_0').a
    download['href'] = posixpath.relpath(PDF, folder)
    download['type'] = 'application/pdf'
    download['download'] = Path(PDF).name
    download.attrs.pop('target', None)
    download.attrs.pop('rel', None)
    download.p.string = f'{EDITION} (PDF)'
    retired = publication.find(id='h.362d0252f1eaf633_7')
    retired.clear()
    if (site_root / YEARBOOK_ROUTE / 'index.html').is_file():
        retired.attrs.pop('hidden', None)
        href = posixpath.relpath(YEARBOOK_ROUTE, folder) + '/'
        link = publication.new_tag('a', href=href, attrs={'class': 'button source-button'})
        link.string = YEARBOOK_LABEL
        retired.append(link)
    else:
        retired['hidden'] = ''
    publication_path.write_text(str(publication), encoding='utf-8')

    if (site_root / YEARBOOK_ROUTE / 'index.html').is_file():
        data_path = site_root / 'data-service/socio-economic-data/index.html'
        data = BeautifulSoup(data_path.read_text(encoding='utf-8'), 'html.parser')
        shortcuts = data.select_one('#yearbook-data-link')
        if shortcuts is None:
            shortcuts = data.new_tag('div', id='yearbook-data-link', attrs={'class': 'source-section'})
            data.select_one('main .source-content').insert(0, shortcuts)
        shortcuts.clear()
        link = data.new_tag('a', href='asean-statistical-yearbook/', attrs={'class': 'button source-button'})
        link.string = YEARBOOK_LABEL
        shortcuts.append(link)
        data_path.write_text(str(data), encoding='utf-8')


if __name__ == '__main__':
    update_publication()
