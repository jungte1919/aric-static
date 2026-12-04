"""Extract selected comparison tables from the 2026 ASEAN–Korea yearbook."""

import argparse
import csv
import json
from pathlib import Path
import re
from subprocess import check_output

PUBLIC = Path(__file__).resolve().parents[1] / 'public'
PDF = PUBLIC / 'assets/publications/asean-korea-in-figures-2026.pdf'
VDEM = Path(__file__).with_name('vdem-v16-asean.csv')
VDEM_URL = 'https://doi.org/10.23696/vdemds26'
VDEM_SERIES = {'v2x_polyarchy': 'electoral_democracy', 'v2x_libdem': 'liberal_democracy'}
COUNTRIES = {
    'Brunei': ('BRN', '브루나이'),
    'Cambodia': ('KHM', '캄보디아'),
    'Indonesia': ('IDN', '인도네시아'),
    'Lao PDR': ('LAO', '라오스'),
    'Malaysia': ('MYS', '말레이시아'),
    'Myanmar': ('MMR', '미얀마'),
    'Philippines': ('PHL', '필리핀'),
    'Singapore': ('SGP', '싱가포르'),
    'Thailand': ('THA', '태국'),
    'Timor-Leste': ('TLS', '동티모르'),
    'Viet Nam': ('VNM', '베트남'),
}
WDI = 'World Development Indicators (World Bank)'
METRICS = {
    'population': ('Population', '인구', 'million people', '백만 명', 'A-3', '006–007', WDI),
    'population_growth': ('Population growth', '인구 증가율', '%', '%', 'A-3', '006–007', WDI),
    'urban_population': ('Urban population share', '도시 인구 비율', '%', '%', 'A-2', '004–005', WDI),
    'gdp': ('GDP at current prices', '명목 GDP', 'US$ billion', '십억 달러', 'B-1', '032–033', 'IMF World Economic Outlook, April 2026; World Bank WDI'),
    'gdp_per_capita': ('GDP per capita at current prices', '1인당 명목 GDP', 'US$', '달러', 'B-1', '032–033', 'IMF World Economic Outlook, April 2026; World Bank WDI'),
    'life_expectancy': ('Life expectancy at birth', '출생 시 기대수명', 'years', '세', 'A-6', '014–015', WDI),
    'fertility': ('Total fertility rate', '합계출산율', 'births per woman', '여성 1명당 출생아 수', 'A-7', '016–017', WDI),
    'maternal_mortality': ('Maternal mortality ratio', '모성 사망비', 'deaths per 100,000 live births', '출생아 10만 명당 사망자', 'A-7', '016–017', WDI),
    'adolescent_fertility': ('Adolescent fertility rate', '청소년 출산율', 'births per 1,000 girls aged 15–19', '15~19세 여성 1,000명당 출생아 수', 'A-7', '016–017', WDI),
    'migrants': ('International migrant stock', '국제이주민 수', 'people', '명', 'E-14', '190–191', WDI),
    'migrant_share': ('International migrants as a share of population', '인구 대비 국제이주민 비율', '%', '%', 'E-14', '190–191', WDI),
    'students': ('Students residing in Korea', '한국에 체류 중인 유학생', 'people', '명', 'E-13', '188–189', 'Korea Immigration Service, Ministry of Justice'),
    'trade': ('Total trade with Korea', '한국과의 교역액', 'US$ million', '백만 달러', 'C-13', '110–111', 'Korea Customs Service'),
    'exports': ("Korea's exports to partner", '한국의 대(對)상대국 수출액', 'US$ million', '백만 달러', 'C-13', '110–111', 'Korea Customs Service'),
    'imports': ("Korea's imports from partner", '한국의 대(對)상대국 수입액', 'US$ million', '백만 달러', 'C-13', '110–111', 'Korea Customs Service'),
    'electoral_democracy': ('Electoral Democracy Index', '선거민주주의 지수', 'Index (0–1)', '지수(0~1)',
                            'v2x_polyarchy', '', 'Varieties of Democracy (V-Dem) Project', 'vdem'),
    'liberal_democracy': ('Liberal Democracy Index', '자유민주주의 지수', 'Index (0–1)', '지수(0~1)',
                          'v2x_libdem', '', 'Varieties of Democracy (V-Dem) Project', 'vdem'),
}
NUMBER = r'-?[\d,]+(?:\.\d+)?|-'


def country_rows(page, columns):
    for name, (code, _) in COUNTRIES.items():
        match = re.search(r'^\s*' + re.escape(name) + r' +(.+)$', page, re.M)
        if match is None:
            raise ValueError(f'Missing {name} on {page.splitlines()[0]}')
        values = [value for value in match[1].split() if re.fullmatch(NUMBER, value)]
        if len(values) != columns:
            raise ValueError(f'Expected {columns} columns for {name}, got {values}')
        yield code, values


def trade_rows(page):
    kinds = {'Trade': 'trade', 'Export': 'exports', 'Import': 'imports'}
    table = list(re.finditer(r'^\s*(Trade|Export|Import|Balance) +[가-힣]+ +(.+)$', page, re.M))
    if len(table) != 4 * (len(COUNTRIES) + 1):
        raise ValueError(f'Unexpected number of trade rows: {len(table)}')
    for index, (name, (code, _)) in enumerate(COUNTRIES.items(), 1):
        start = index * 4
        group = table[start:start + 4]
        country_label = re.escape(name) + r'\s*$'
        if not re.search(country_label, page[group[1].end():group[2].start()], re.M):
            raise ValueError(f'Trade block order changed for {name}')
        for row in group[:3]:
            values = re.findall(NUMBER, row[2])
            if len(values) != 10:
                raise ValueError(f'Unexpected trade columns for {name}: {values}')
            yield code, kinds[row[1]], values


def extract(pdf=PDF):
    pages = check_output(['pdftotext', '-layout', str(pdf), '-'], text=True).split('\f')
    by_table = {page.lstrip().split('.')[0]: page for page in pages if re.match('[A-E]-[0-9]+\\.', page.lstrip())}
    records = []

    def add(code, metric, period, raw, status='reported'):
        if raw == '-':
            return
        if not re.fullmatch(r'-?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?', raw):
            raise ValueError(f'Invalid value for {code} {metric} {period}: {raw}')
        value = raw.replace(',', '')
        records.append((code, metric, str(period), float(value) if '.' in value else int(value), status))

    for code, values in country_rows(by_table['A-3'], 12):
        for index, year in enumerate(range(2020, 2026)):
            add(code, 'population', year, values[2 * index])
            add(code, 'population_growth', year, values[2 * index + 1])
    for code, values in country_rows(by_table['A-2'], 8):
        for year, index in ((2005, 6), (2025, 7)):
            add(code, 'urban_population', year, values[index])
    for code, values in country_rows(by_table['A-6'], 15):
        for index, year in enumerate(range(2020, 2025)):
            add(code, 'life_expectancy', year, values[3 * index + 2])
    for code, values in country_rows(by_table['A-7'], 11):
        for raw, year in zip(values[:9], (1980, 1990, 2000, 2010, 2020, 2021, 2022, 2023, 2024), strict=True):
            add(code, 'fertility', year, raw)
        add(code, 'maternal_mortality', 2023, values[9])
        add(code, 'adolescent_fertility', 2024, values[10])
    for code, values in country_rows(by_table['B-1'], 21):
        for index, year in enumerate((2000, 2005, 2010, 2015, 2020, 2022, 2023, 2024, 2025, 2026)):
            status = 'estimate' if year == 2026 else 'reported'
            add(code, 'gdp', year, values[index], status)
            add(code, 'gdp_per_capita', year, values[index + 11], status)
    for code, values in country_rows(by_table['E-14'], 7):
        for raw, year in zip(values[:-1], (2000, 2005, 2010, 2015, 2020, 2024), strict=True):
            add(code, 'migrants', year, raw)
        add(code, 'migrant_share', 2024, values[-1])
    for code, values in country_rows(by_table['E-13'], 7):
        for raw, year in zip(values[:-1], range(2020, 2026), strict=True):
            add(code, 'students', year, raw)
    for code, metric, values in trade_rows(by_table['C-13']):
        for raw, period in zip(values, (2000, 2010, 2015, 2020, 2021, 2022, 2023, 2024, 2025, '2026-H1'), strict=True):
            add(code, metric, period, raw, 'partial' if period == '2026-H1' else 'reported')
    if len({row[:3] for row in records}) != len(records):
        raise ValueError('Duplicate country, indicator and period')
    return records


def refresh_vdem(source):
    import pyreadr

    dataset = pyreadr.read_r(str(source))['vdem']
    codes = {code for code, _ in COUNTRIES.values()}
    selected = dataset.loc[
        dataset.country_text_id.isin(codes) & dataset.year.between(2020, 2025),
        ['country_text_id', 'year', *VDEM_SERIES],
    ].sort_values(['country_text_id', 'year'])
    if selected.shape[0] != 60 or set(selected.year) != set(range(2020, 2026)):
        raise ValueError('Unexpected country or year coverage in V-Dem v16')
    selected = selected.rename(columns={'country_text_id': 'country_iso3'})
    selected['year'] = selected['year'].astype(int)
    selected.to_csv(VDEM, index=False, lineterminator='\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vdem-rdata', type=Path, help='Refresh the checked-in ASEAN subset from V-Dem v16 RData')
    args = parser.parse_args()
    if args.vdem_rdata:
        refresh_vdem(args.vdem_rdata)
    records = extract()
    with VDEM.open(encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            for source, metric in VDEM_SERIES.items():
                if row[source]:
                    value = float(row[source])
                    if not 0 <= value <= 1:
                        raise ValueError(f'V-Dem index out of range: {row}')
                    records.append((row['country_iso3'], metric, row['year'], value, 'reported'))
    directory = PUBLIC / 'assets/data'
    directory.mkdir(exist_ok=True)
    countries = {code: [name, ko] for name, (code, ko) in COUNTRIES.items()}
    csv_path = directory / 'asean-factsheet-2026.csv'
    with csv_path.open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.writer(stream)
        writer.writerow(['country_iso3', 'country', 'country_ko', 'indicator_id', 'indicator', 'indicator_ko',
                         'period', 'value', 'unit', 'status', 'edition', 'source_table', 'printed_pages', 'source', 'source_reference'])
        for code, metric, period, value, status in records:
            en, ko, unit, _, table, pages, source, *origin = METRICS[metric]
            edition = 'V-Dem v16' if origin else '2026 ASEAN & Korea in Figures'
            reference = VDEM_URL if origin else '../publications/' + PDF.name
            writer.writerow([code, *countries[code], metric, en, ko, period, value, unit, status,
                             edition, table, pages, source, reference])
    catalog = {}
    for metric, (en, ko, unit, unit_ko, table, pages, source, *origin) in METRICS.items():
        if origin:
            attribution = ['V-Dem Country-Year Dataset v16', 'V-Dem 국가·연도 데이터셋 v16']
            reference = VDEM_URL
        else:
            attribution = [f'2026 ASEAN & Korea in Figures, table {table} ({pages}) · {source}',
                           f'2026 한-아세안 통계집, 표 {table} ({pages}) · {source}']
            reference = None
        catalog[metric] = {'label': [en, ko], 'unit': [unit, unit_ko], 'source': attribution, 'url': reference}
    dataset = {'countries': countries, 'metrics': catalog, 'records': records}
    (directory / 'asean-factsheet-2026.js').write_text(
        'window.aricFactsheetData = ' + json.dumps(dataset, ensure_ascii=False, separators=(',', ':')) + ';\n',
        encoding='utf-8',
    )
    print(f'{len(records)} observations across {len(countries)} countries and {len(METRICS)} indicators')


if __name__ == '__main__':
    main()
