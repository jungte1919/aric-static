"""Build the regional factsheet dataset from pinned WDI, UN DESA, and V-Dem releases."""

import argparse
import csv
import io
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1] / 'public/assets/data'
WDI_ORIGIN = 'https://data.worldbank.org/indicator/'
WDI_REPOSITORY = 'open-numbers/ddf--open_numbers--world_development_indicators'
WDI_REVISION = '1bd7fac42b3d5012353607bf2464a485557fd049'
UN_REPOSITORY = 'datasets/international-migrant-stock'
UN_REVISION = 'c57c93c7312aafb91d0cbc4e591eb97fbb4f8864'
UN_ORIGIN = 'https://www.un.org/development/desa/pd/content/international-migrant-stock'
VDEM_ORIGIN = 'https://doi.org/10.23696/vdemds26'
VDEM_REPOSITORY = 'vdeminstitute/vdemdata'
VDEM_REVISION = 'V16'
CSV_FIELDS = ['country_iso3', 'country', 'country_ko', 'region', 'indicator_id', 'indicator',
              'indicator_ko', 'period', 'value', 'unit', 'status', 'source', 'series_code',
              'source_url', 'snapshot', 'source_snapshot_url']

REGIONS = {
    'east': ['Eastern Asia', '동아시아'],
    'southeast': ['South-Eastern Asia', '동남아시아'],
    'south': ['Southern Asia', '남아시아'],
    'central': ['Central Asia', '중앙아시아'],
    'west': ['Western Asia', '서아시아'],
}
# UN M49 Asian country and area codes. Display names come from the site glossary.
COUNTRIES = {
    'CHN': ('China', '중국', 'east', 156),
    'HKG': ('Hong Kong SAR, China', '홍콩', 'east', 344),
    'MAC': ('Macao SAR, China', '마카오', 'east', 446),
    'JPN': ('Japan', '일본', 'east', 392),
    'MNG': ('Mongolia', '몽골', 'east', 496),
    'PRK': ('North Korea', '북한', 'east', 408),
    'KOR': ('South Korea', '대한민국', 'east', 410),
    'BRN': ('Brunei', '브루나이', 'southeast', 96),
    'KHM': ('Cambodia', '캄보디아', 'southeast', 116),
    'IDN': ('Indonesia', '인도네시아', 'southeast', 360),
    'LAO': ('Laos', '라오스', 'southeast', 418),
    'MYS': ('Malaysia', '말레이시아', 'southeast', 458),
    'MMR': ('Myanmar', '미얀마', 'southeast', 104),
    'PHL': ('Philippines', '필리핀', 'southeast', 608),
    'SGP': ('Singapore', '싱가포르', 'southeast', 702),
    'THA': ('Thailand', '태국', 'southeast', 764),
    'TLS': ('Timor-Leste', '동티모르', 'southeast', 626),
    'VNM': ('Viet Nam', '베트남', 'southeast', 704),
    'AFG': ('Afghanistan', '아프가니스탄', 'south', 4),
    'BGD': ('Bangladesh', '방글라데시', 'south', 50),
    'BTN': ('Bhutan', '부탄', 'south', 64),
    'IND': ('India', '인도', 'south', 356),
    'IRN': ('Iran', '이란', 'south', 364),
    'MDV': ('Maldives', '몰디브', 'south', 462),
    'NPL': ('Nepal', '네팔', 'south', 524),
    'PAK': ('Pakistan', '파키스탄', 'south', 586),
    'LKA': ('Sri Lanka', '스리랑카', 'south', 144),
    'KAZ': ('Kazakhstan', '카자흐스탄', 'central', 398),
    'KGZ': ('Kyrgyzstan', '키르기스스탄', 'central', 417),
    'TJK': ('Tajikistan', '타지키스탄', 'central', 762),
    'TKM': ('Turkmenistan', '투르크메니스탄', 'central', 795),
    'UZB': ('Uzbekistan', '우즈베키스탄', 'central', 860),
    'ARM': ('Armenia', '아르메니아', 'west', 51),
    'AZE': ('Azerbaijan', '아제르바이잔', 'west', 31),
    'BHR': ('Bahrain', '바레인', 'west', 48),
    'CYP': ('Cyprus', '키프로스', 'west', 196),
    'GEO': ('Georgia', '조지아', 'west', 268),
    'IRQ': ('Iraq', '이라크', 'west', 368),
    'ISR': ('Israel', '이스라엘', 'west', 376),
    'JOR': ('Jordan', '요르단', 'west', 400),
    'KWT': ('Kuwait', '쿠웨이트', 'west', 414),
    'LBN': ('Lebanon', '레바논', 'west', 422),
    'OMN': ('Oman', '오만', 'west', 512),
    'PSE': ('State of Palestine', '팔레스타인', 'west', 275),
    'QAT': ('Qatar', '카타르', 'west', 634),
    'SAU': ('Saudi Arabia', '사우디아라비아', 'west', 682),
    'SYR': ('Syria', '시리아', 'west', 760),
    'TUR': ('Türkiye', '튀르키예', 'west', 792),
    'ARE': ('United Arab Emirates', '아랍에미리트', 'west', 784),
    'YEM': ('Yemen', '예멘', 'west', 887),
}

WDI = {
    'population': ('SP.POP.TOTL', 'Population', '인구', 'people', '명', 1),
    'population_growth': ('SP.POP.GROW', 'Population growth', '인구 증가율', '%', '%', 1),
    'urban_population': ('SP.URB.TOTL.IN.ZS', 'Urban population share', '도시 인구 비율', '%', '%', 1),
    'gdp': ('NY.GDP.MKTP.CD', 'GDP at current prices', '명목 GDP', 'US$ billion', '십억 달러', 1e9),
    'gdp_per_capita': ('NY.GDP.PCAP.CD', 'GDP per capita at current prices', '1인당 명목 GDP', 'US$', '달러', 1),
    'life_expectancy': ('SP.DYN.LE00.IN', 'Life expectancy at birth', '출생 시 기대수명', 'years', '세', 1),
    'fertility': ('SP.DYN.TFRT.IN', 'Total fertility rate', '합계출산율', 'births per woman', '여성 1인당 출생아 수', 1),
    'maternal_mortality': ('SH.STA.MMRT', 'Maternal mortality ratio', '모성 사망비', 'deaths per 100,000 live births', '출생아 10만 명당 사망자', 1),
    'adolescent_fertility': ('SP.ADO.TFRT', 'Adolescent fertility rate', '청소년 출산율', 'births per 1,000 women aged 15–19', '15~19세 여성 1,000명당 출생아 수', 1),
    'merchandise_exports': ('TX.VAL.MRCH.CD.WT', 'Merchandise exports to the world', '전 세계 대상 상품 수출액', 'US$ million', '백만 달러', 1e6),
    'merchandise_imports': ('TM.VAL.MRCH.CD.WT', 'Merchandise imports from the world', '전 세계 대상 상품 수입액', 'US$ million', '백만 달러', 1e6),
}
UN = {
    'migrants': ('migrants', 'International migrant stock by destination', '도착지 기준 국제이주민 수', 'people', '명'),
    'migrant_share': ('migrants_pct_population', 'International migrants as a share of population', '인구 대비 국제이주민 비율', '%', '%'),
}
VDEM = {
    'electoral_democracy': ('v2x_polyarchy', 'Electoral Democracy Index', '선거민주주의 지수', 'Index (0–1)', '지수(0~1)'),
    'liberal_democracy': ('v2x_libdem', 'Liberal Democracy Index', '자유민주주의 지수', 'Index (0–1)', '지수(0~1)'),
}


def from_github(repository, revision, path):
    return f'https://raw.githubusercontent.com/{repository}/{revision}/{path}'


def download(url):
    with urlopen(url, timeout=40) as response:
        return response.read()


def number(raw, divisor=1):
    value = float(raw) / divisor
    if not math.isfinite(value):
        raise ValueError(f'Non-finite datapoint: {raw}')
    return int(value) if value.is_integer() else round(value, 8)


def latest_commit(repository):
    entry, = json.loads(download(f'https://api.github.com/repos/{repository}/commits?per_page=1'))
    return entry['sha'], entry['commit']['committer']['date'][:10]


def wdi_data(item, revision, vintage):
    metric, (code, en, ko, unit, unit_ko, divisor) = item
    field = code.lower().replace('.', '_')
    path = f'datapoints/ddf--datapoints--{field}--by--geo--time.csv'
    mirror = from_github(WDI_REPOSITORY, revision, path)
    rows = csv.DictReader(io.StringIO(download(mirror).decode('utf-8-sig')))
    records = [
        (row['geo'].upper(), metric, row['time'], number(row[field], divisor), 'reported')
        for row in rows if row['geo'].upper() in COUNTRIES and row['time'] >= '2020' and row[field]
    ]
    return metric, {
        'label': [en, ko], 'unit': [unit, unit_ko], 'series': code,
        'source': ['World Bank WDI', '세계은행 세계개발지표'], 'url': WDI_ORIGIN + code, 'mirror': mirror,
        'vintage': 'WDI mirror, ' + vintage,
    }, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vdem-rdata', type=Path, help='Use a locally available V-Dem v16 RData file')
    parser.add_argument('--latest', action='store_true', help='Resolve and record the latest source releases')
    parser.add_argument('--output', type=Path, default=ROOT)
    args = parser.parse_args()
    if args.latest and args.vdem_rdata:
        parser.error('--latest requires the published V-Dem release')
    wdi_revision, wdi_date = WDI_REVISION, '2026-10-18'
    un_revision, vdem_revision = UN_REVISION, VDEM_REVISION
    vdem_origin = VDEM_ORIGIN
    if args.latest:
        wdi_revision, wdi_date = latest_commit(WDI_REPOSITORY)
        un_revision, _ = latest_commit(UN_REPOSITORY)
        release = json.loads(download(f'https://api.github.com/repos/{VDEM_REPOSITORY}/releases/latest'))
        vdem_revision, vdem_origin = release['tag_name'], release['html_url']
    with ThreadPoolExecutor(max_workers=8) as pool:
        sources = list(pool.map(lambda item: wdi_data(item, wdi_revision, wdi_date), WDI.items()))
    un_mirror = from_github(UN_REPOSITORY, un_revision, 'data/by-destination.csv')
    un_data = list(csv.DictReader(io.StringIO(download(un_mirror).decode('utf-8-sig'))))
    by_m49 = {metadata[3]: iso for iso, metadata in COUNTRIES.items()}
    for metric, (field, en, ko, unit, unit_ko) in UN.items():
        selected = [
            (by_m49[int(row['location_code'])], metric, row['year'], number(row[field]), 'estimate')
            for row in un_data if row['year'] >= '2020' and int(row['location_code']) in by_m49 and row[field]
        ]
        latest_year = max(row[2] for row in selected)
        sources.append((metric, {
            'label': [en, ko], 'unit': [unit, unit_ko], 'series': field,
            'source': [f'UN DESA International Migrant Stock {latest_year}', f'유엔 경제사회국 국제이주민 통계 {latest_year}'],
            'url': UN_ORIGIN, 'mirror': un_mirror, 'vintage': latest_year + ' estimates',
        }, selected))

    import pyreadr
    from tempfile import TemporaryDirectory

    vdem_url = from_github(VDEM_REPOSITORY, vdem_revision, 'data/vdem.RData')
    with TemporaryDirectory() as temp:
        data_file = args.vdem_rdata or Path(temp) / 'vdem.RData'
        if not args.vdem_rdata:
            data_file.write_bytes(download(vdem_url))
        vdem = pyreadr.read_r(str(data_file))['vdem']
    columns = [source[0] for source in VDEM.values()]
    selected = vdem.loc[vdem.country_text_id.isin(COUNTRIES) & (vdem.year >= 2020),
                        ['country_text_id', 'year', *columns]]
    for metric, (field, en, ko, unit, unit_ko) in VDEM.items():
        rows = [
            (iso, metric, str(int(year)), number(value), 'estimate')
            for iso, year, value in selected[['country_text_id', 'year', field]].dropna().itertuples(index=False, name=None)
        ]
        if any(not 0 <= row[3] <= 1 for row in rows):
            raise ValueError('V-Dem index outside documented range')
        sources.append((metric, {
            'label': [en, ko], 'unit': [unit, unit_ko], 'series': field,
            'source': [f'V-Dem Country-Year Dataset {vdem_revision.lower()}', f'V-Dem 국가·연도 데이터셋 {vdem_revision.lower()}'],
            'url': vdem_origin, 'mirror': vdem_url, 'vintage': vdem_revision.lower(),
        }, rows))

    catalog = {key: metadata for key, metadata, _ in sources}
    records = sorted(row for key, _, rows in sources for row in rows)
    if len({row[:3] for row in records}) != len(records) or any(not rows for _, _, rows in sources):
        raise ValueError('Missing or duplicate country, indicator and period')
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / 'asia-factsheet.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(CSV_FIELDS)
        for iso, metric, period, value, status in records:
            en, ko, region, _ = COUNTRIES[iso]
            meta = catalog[metric]
            writer.writerow([iso, en, ko, REGIONS[region][0], metric, *meta['label'], period, value,
                             meta['unit'][0], status, meta['source'][0], meta['series'], meta['url'], meta['vintage'], meta['mirror']])
    dataset = {
        'countries': {iso: [en, ko, region] for iso, (en, ko, region, _) in COUNTRIES.items()},
        'regions': REGIONS, 'metrics': catalog, 'records': records,
    }
    (args.output / 'asia-factsheet.js').write_text(
        'window.aricFactsheetData = ' + json.dumps(dataset, ensure_ascii=False, separators=(',', ':')) + ';\n',
        encoding='utf-8',
    )
    for metric, _, rows in sources:
        latest = max(row[2] for row in rows)
        print(metric, latest, sum(row[2] == latest for row in rows))
    print(f'{len(records)} observations across {len({r[0] for r in records})} countries and areas and {len(catalog)} indicators')


if __name__ == '__main__':
    main()
