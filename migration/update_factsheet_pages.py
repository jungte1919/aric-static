"""Add comparable data and authoritative source links to the migrated pages."""

from pathlib import Path
from urllib.parse import quote
import posixpath

from bs4 import BeautifulSoup

from update_asean_publication import YEARBOOK_LABEL, YEARBOOK_ROUTE

FACTS = 'research-projects/factsheet'
PROJECTS = 'research-projects'
ASEAN = f'{PROJECTS}/asean-korea-in-figures'
ASEAN_DASHBOARD = f'{PROJECTS}/asean-wb-imf-dashboard'
ASEAN_ONLY = {ASEAN, ASEAN_DASHBOARD}
OVERVIEW = 'population population_growth urban_population gdp gdp_per_capita'
HEALTH = 'life_expectancy fertility maternal_mortality adolescent_fertility'
MIGRATION = 'migrants migrant_share'
TRADE = 'merchandise_exports merchandise_imports'
GOVERNANCE = 'electoral_democracy liberal_democracy'
COUNTRIES = dict(zip(
    ('cambodia', 'indonesia', 'laos', 'malaysia', 'myanmar', 'philippines', 'thailand', 'vietnam'),
    ('KHM', 'IDN', 'LAO', 'MYS', 'MMR', 'PHL', 'THA', 'VNM'), strict=True,
))
GROUPS = {
    FACTS: f'{OVERVIEW} {HEALTH} {MIGRATION} {TRADE} {GOVERNANCE}',
    f'{FACTS}/country-factsheet': f'{OVERVIEW} {HEALTH} {GOVERNANCE}',
    f'{FACTS}/overview-factsheet': OVERVIEW,
    f'{FACTS}/healthcare-factsheet': HEALTH,
    f'{FACTS}/government-sector': GOVERNANCE,
    f'{FACTS}/migration': MIGRATION,
    f'{FACTS}/trade': TRADE,
    f'{PROJECTS}/country-report': f'{OVERVIEW} {TRADE}',
    f'{PROJECTS}/country-report/overview': OVERVIEW,
    f'{PROJECTS}/diverse-asia': OVERVIEW,
    f'{PROJECTS}/diverse-asia/population': 'population population_growth urban_population',
    f'{PROJECTS}/diverse-asia/economy-of-asia': f'gdp gdp_per_capita {TRADE}',
    f'{PROJECTS}/diverse-asia/politics-of-asia': GOVERNANCE,
    ASEAN_DASHBOARD: OVERVIEW,
    ASEAN: f'{OVERVIEW} {HEALTH} {MIGRATION} students trade exports imports',
    'data-service/socio-economic-data': f'{OVERVIEW} {HEALTH} {GOVERNANCE}',
    'data-service/socio-economic-data/world-bank-indicator': 'population population_growth urban_population ' + HEALTH,
    'data-service/socio-economic-data/socioeconomic-index': GOVERNANCE,
}
SOURCE_CARDS = {
    'wgi': ('World Bank WGI 2026 release (through 2025)', '세계은행 WGI 2026년판(2025년까지)',
            'https://datacatalog.worldbank.org/search/dataset/0038026/worldwide-governance-indicators'),
    'vdem': ('V-Dem Dataset v16', 'V-Dem 데이터셋 v16',
             'https://www.v-dem.net/data/the-v-dem-dataset/'),
    'uhc': ('WHO and World Bank UHC Global Monitoring Report 2025', 'WHO·세계은행 2025 보편적 건강보장 모니터링 보고서',
            'https://www.who.int/teams/health-financing-and-economics/global-monitoring-report/2025'),
    'sdg': ('UN Global SDG Indicators Database', '유엔 글로벌 지속가능발전목표 지표 데이터베이스',
            'https://unstats.un.org/sdgs/indicators/en/'),
    'covid': ('WHO COVID-19 dashboard', 'WHO 코로나19 현황판', 'https://data.who.int/dashboards/covid19/'),
}


def scope_for(route):
    for prefix, metrics in ((f'{FACTS}/overview-factsheet/', OVERVIEW),
                            (f'{FACTS}/healthcare-factsheet/health_', HEALTH)):
        if route.startswith(prefix) and (country := COUNTRIES.get(route.removeprefix(prefix))):
            return metrics, country
    if route == f'{FACTS}/government-sector/government_indonesia':
        return GOVERNANCE, 'IDN'
    return GROUPS.get(route, ''), ''


def sources_for(route):
    if route.startswith(f'{FACTS}/government-sector') or route in {
        f'{PROJECTS}/diverse-asia/politics-of-asia', 'data-service/socio-economic-data/socioeconomic-index',
        'data-service/socio-economic-data/socioeconomic-index/pca-of-wgi',
    }:
        return ('wgi', 'vdem')
    if route.startswith(f'{FACTS}/healthcare-factsheet'):
        return ('uhc',)
    if route.startswith(f'{PROJECTS}/sdgs-progress-2021') or route == 'data-service/socio-economic-data/un-sdgs':
        return ('sdg',)
    if route.startswith(f'{PROJECTS}/covid-19-data') or route == 'data-service/covid-19-data':
        return ('covid',)
    return ()


def markup(folder, is_korean, metrics, country, sources, asean_only, show_map, link_yearbook):
    def local(path):
        relative = quote(posixpath.relpath(path, folder), safe='/')
        return relative + ('/' if path.endswith('/') else '')

    def text(en, ko):
        return ko if is_korean else en

    dashboard = ''
    if metrics:
        title = text('ASEAN indicator comparison', '아세안 지표 비교') if asean_only else text(
            'Asia indicator comparison', '아시아 지표 비교')
        intro = text('Compare observations for ASEAN member states. Each indicator shows its source, unit and observation period.',
                     '아세안 회원국의 지표를 비교할 수 있습니다. 지표마다 출처, 단위, 관측 시점을 표시합니다.') if asean_only else text(
            'Compare Asian countries and areas using the UN M49 regional grouping. Coverage varies by indicator and year.',
            '유엔 M49 지역 분류에 따라 아시아 국가·지역을 비교합니다. 자료가 있는 범위는 지표와 기준연도에 따라 달라집니다.')
        indicator = text('Indicator', '지표')
        period = text('Period', '기준 시점')
        csv = local(f'assets/data/{"asean-factsheet-2026" if asean_only else "asia-factsheet"}.csv')
        source = (
            f'<a href="{local(ASEAN + "/")}">{text("2026 ASEAN &amp; Korea in Figures", "2026 한-아세안 통계집")}</a>'
            if asean_only else f'<a href="https://unstats.un.org/unsd/methodology/m49/">{text("UN M49 regional grouping", "유엔 M49 지역 분류")}</a>'
        )
        if link_yearbook:
            source = f'<a href="{local(YEARBOOK_ROUTE + "/")}">{text(YEARBOOK_LABEL, "2026 한-아세안 통계집 웹사이트")}</a>'
        region = (
            f'<label>{text("Region", "지역")}<select data-region>'
            f'<option value="">{text("All Asia", "아시아 전체")}</option></select></label>'
            f'<label>{text("Country or area", "국가·지역")}<select data-country-picker>'
            f'<option value="">{text("All", "전체")}</option></select></label>'
            if not asean_only and not country else ''
        )
        result = '<div class="factsheet-result" aria-live="polite"></div>'
        if show_map:
            map_region = ' data-map-region="southeast"' if asean_only else ''
            result = f'''
<div class="factsheet-map" data-factsheet-map{map_region} hidden>
<p class="factsheet-map-caption" data-map-caption></p>
<div class="factsheet-map-stage">
<canvas width="1200" height="680" role="img" tabindex="-1">{text('Use the filters and data table to read the map values.', '지도 값은 필터와 데이터 표로 확인할 수 있습니다.')}</canvas>
<div class="factsheet-map-tooltip" data-map-tooltip hidden aria-hidden="true"><strong></strong><span></span></div>
</div>
<div class="factsheet-map-legend" data-map-legend></div>
<p class="factsheet-map-detail" data-map-detail aria-live="polite"></p>
<p class="factsheet-source factsheet-map-credit">{text('Map boundaries', '지도 경계')}: <a href="https://www.naturalearthdata.com/downloads/50m-cultural-vectors/">Natural Earth</a></p>
</div>
<div data-map-source></div>
<details class="factsheet-table-toggle"><summary>{text('View data table', '데이터 표 보기')}</summary>
<div class="factsheet-result" aria-live="polite"></div>
</details>'''
        dashboard = f'''
<section class="source-section factsheet-refresh" id="factsheet-data-2026" aria-labelledby="factsheet-data-title"
  data-metrics="{metrics}" data-country="{country}">
<h2 id="factsheet-data-title">{title}</h2>
<p>{intro}</p>
<div class="factsheet-refresh-links">
<a href="{csv}" download>{text('Download data CSV', '데이터 CSV 다운로드')}</a>
{source}
</div>
<div class="factsheet-controls" hidden>
{region}
<label>{indicator}<select data-indicator></select></label>
<label>{period}<select data-period></select></label>
</div>
{result}
</section>'''
    links = ''
    if sources:
        title = text('Current official sources', '최신 공식 자료')
        summaries = {
            'wgi': ('The 2026 WGI release recalculated historical estimates. Compare series within the same release.',
                    'WGI 2026년판은 과거 추정치를 재산정했습니다. 시계열은 같은 판의 수치끼리 비교하세요.'),
            'uhc': ('The 2025 report uses revised indicators for service coverage and financial protection.',
                    '2025년 보고서는 서비스 보장과 재정 보호에 개정 지표를 사용합니다.'),
            'sdg': ('The material below shows the original study period. Current series are available in the UN database.',
                    '아래 자료는 원래 연구의 기준 시점을 보여줍니다. 최신 시계열은 유엔 데이터베이스에서 확인할 수 있습니다.'),
            'covid': ('The material below documents its stated reporting period. See WHO for current reporting.',
                      '아래 자료는 표시된 기간의 기록입니다. 현재 보고 자료는 WHO 현황판에서 확인할 수 있습니다.'),
        }
        note = next((text(*summaries[key]) for key in sources if key in summaries), '')
        anchors = ''.join(f'<li><a href="{SOURCE_CARDS[key][2]}">{text(*SOURCE_CARDS[key][:2])}</a></li>' for key in sources)
        links = f'<section class="source-section factsheet-refresh" id="factsheet-official-sources"><h2>{title}</h2><p>{note}</p><ul>{anchors}</ul></section>'
    return dashboard + links


def update_factsheet_pages(site_root):
    for name in ('asia-factsheet.js', 'asean-factsheet-2026.js', 'asia-basemap.js'):
        if not (site_root / 'assets/data' / name).is_file():
            return 0
    has_yearbook = (site_root / YEARBOOK_ROUTE / 'index.html').is_file()
    pages = 0
    for file in sorted(site_root.rglob('index.html')):
        folder = file.parent.relative_to(site_root).as_posix()
        is_korean = folder.startswith('ko/')
        route = folder.removeprefix('ko/')
        asean_only = route in ASEAN_ONLY
        show_map = route == ASEAN or not asean_only
        metrics, country = scope_for(route)
        sources = sources_for(route)
        if not (metrics or sources):
            continue
        page = BeautifulSoup(file.read_text(encoding='utf-8'), 'html.parser')
        content = page.select_one('main .source-content')
        if content is None:
            continue
        for node in page.select('#factsheet-data-2026, #factsheet-official-sources, [data-factsheet-resource]'):
            node.decompose()
        if route == f'{FACTS}/country-factsheet':
            older = page.find(id='h.581309872fbf3b4e_0').p
            older.string = ('기존 Looker Studio 보고서 기준: 2023년 12월' if is_korean
                            else 'Existing Looker Studio report · Last updated: December, 2023')
        if route == f'{FACTS}/government-sector':
            title = '정부 부문' if is_korean else 'Government Sector'
            page.h1.string = title
            page.title.string = f'{title} | SNU ARIC'
            image_link = page.find(id='h.5a5a13002dc0dfdc_17').a
            image_link['href'] = 'government_indonesia/'
        if route == f'{FACTS}/government-sector/government_indonesia':
            back = content.find('a', href='../../')
            if back:
                back['href'] = '../'
        html = markup(folder, is_korean, metrics, country, sources, asean_only, show_map,
                      link_yearbook=has_yearbook and route == ASEAN)
        additions = BeautifulSoup(html, 'html.parser')
        for section in reversed(additions.find_all('section')):
            content.insert(0, section)
        dataset = 'asean-factsheet-2026' if asean_only else 'asia-factsheet'
        resources = [('link', 'assets/css/factsheet-data.css', 'href')]
        if metrics:
            resources.append(('script', f'assets/data/{dataset}.js', 'src'))
            if show_map:
                resources.extend([
                    ('script', 'assets/data/asia-basemap.js', 'src'),
                    ('script', 'assets/js/factsheet-map.js', 'src'),
                ])
            resources.append(('script', 'assets/js/factsheet-data.js', 'src'))
        for tag_name, file_name, attr in resources:
            tag = page.new_tag(tag_name, attrs={'data-factsheet-resource': '', attr: quote(posixpath.relpath(file_name, folder), safe='/')})
            tag['rel' if tag_name == 'link' else 'defer'] = 'stylesheet' if tag_name == 'link' else ''
            page.head.append(tag)
        html = '\n'.join(line.rstrip() for line in str(page).splitlines()) + '\n'
        file.write_text(html, encoding='utf-8')
        pages += 1
    return pages
