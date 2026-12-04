(() => {
  const panel = document.querySelector('#factsheet-data-2026');
  const data = window.aricFactsheetData;
  if (!panel || !data) return;

  const ko = document.documentElement.lang === 'ko';
  const language = ko ? 1 : 0;
  const locale = ko ? 'ko-KR' : 'en';
  const indicator = panel.querySelector('[data-indicator]');
  const period = panel.querySelector('[data-period]');
  const region = panel.querySelector('[data-region]');
  const country = panel.querySelector('[data-country-picker]');
  const result = panel.querySelector('.factsheet-result');
  const map = panel.querySelector('[data-factsheet-map]');
  const mapSource = panel.querySelector('[data-map-source]');
  const tableToggle = panel.querySelector('.factsheet-table-toggle');
  const numbers = new Intl.NumberFormat(locale, { maximumFractionDigits: 3 });
  const compactNumbers = new Intl.NumberFormat(locale, { notation: 'compact', maximumFractionDigits: 1 });
  const periodLabel = value => value === '2026-H1' ? (ko ? '2026년 상반기' : 'First half of 2026') : value;
  const estimateLabel = ko ? '추정치' : 'estimate';

  function element(tag, text, className = '') {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  for (const id of panel.dataset.metrics.split(' ')) {
    if (data.metrics[id]) indicator.add(new Option(data.metrics[id].label[language], id));
  }
  if (!indicator.options.length) return;

  if (region) {
    for (const [key, name] of Object.entries(data.regions)) region.add(new Option(name[language], key));
  }

  function regionCountries() {
    return Object.entries(data.countries).filter(([, entry]) => !region?.value || entry[2] === region.value);
  }

  function selectedCountries() {
    const fixedCountry = panel.dataset.country || country?.value;
    return fixedCountry ? [[fixedCountry, data.countries[fixedCountry]]] : regionCountries();
  }

  function selection() {
    const ids = new Set(selectedCountries().map(([id]) => id));
    return data.records.filter(row => row[1] === indicator.value && ids.has(row[0]));
  }

  function resetCountryOptions() {
    if (!country) return;
    const previous = country.value;
    const options = regionCountries().map(([iso, labels]) => new Option(labels[language], iso))
      .sort((a, b) => a.text.localeCompare(b.text, locale));
    country.replaceChildren(new Option(ko ? '전체' : 'All', ''), ...options);
    if (options.some(option => option.value === previous)) country.value = previous;
  }

  function render() {
    const meta = data.metrics[indicator.value];
    const rows = selection().filter(row => row[2] === period.value).sort((a, b) => b[3] - a[3]);
    const source = element('p', ko ? '출처: ' : 'Source: ', 'factsheet-source');
    if (meta.url) {
      const link = element('a', meta.source[language]);
      link.href = meta.url;
      source.append(link);
      if (meta.series) source.append(' · ' + meta.series);
    } else {
      source.append(meta.source[language]);
    }
    if (!rows.length) {
      const notice = element('p', ko ? '선택한 국가·지역의 자료가 없습니다.' : 'No data for the selected countries or areas.');
      if (map) {
        map.hidden = true;
        result.replaceChildren(notice);
        mapSource.replaceChildren(notice.cloneNode(true), source);
      } else {
        result.replaceChildren(notice, source);
      }
      return;
    }

    const table = document.createElement('table');
    const qualifier = rows[0][4] === 'estimate' ? ' · ' + estimateLabel : '';
    const caption = meta.label[language] + ' · ' + periodLabel(period.value) + qualifier;
    if (map) {
      const referenceValues = data.records.filter(row => row[1] === indicator.value && row[2] === period.value).map(row => row[3]);
      const countries = selectedCountries();
      const regionKey = map.dataset.mapRegion || region?.value || (countries.length === 1 ? countries[0][1][2] : '');
      const rendered = window.renderAricFactsheetMap?.(map, {
        metric: indicator.value, rows, referenceValues, countries: data.countries,
        allowed: new Set(countries.map(([iso]) => iso)), region: regionKey, caption,
        unit: meta.unit[language], format: value => numbers.format(value),
        formatCompact: value => compactNumbers.format(value), ko,
      });
      map.hidden = !rendered;
      if (!rendered) tableToggle.open = true;
      mapSource.replaceChildren(source);
    }
    table.createCaption().textContent = caption;
    const header = table.createTHead().insertRow();
    for (const label of [ko ? '국가·지역' : 'Country or area', meta.unit[language]]) {
      const cell = element('th', label);
      cell.scope = 'col';
      header.append(cell);
    }
    const max = rows[0][3];
    const drawBars = rows.length > 1 && max > 0 && rows.every(row => row[3] >= 0);
    const body = table.createTBody();
    for (const [iso, , , value] of rows) {
      const row = body.insertRow();
      const label = element('th', data.countries[iso][language]);
      label.scope = 'row';
      row.append(label);
      const cell = row.insertCell();
      cell.textContent = numbers.format(value);
      if (drawBars) {
        const bar = element('span', '', 'factsheet-bar');
        bar.setAttribute('aria-hidden', 'true');
        bar.style.setProperty('--bar-size', (100 * value / max) + '%');
        cell.append(bar);
      }
    }
    let tableContent = table;
    if (rows.length > 15) {
      const wrapper = element('div', '', 'factsheet-table-scroll');
      wrapper.tabIndex = 0;
      wrapper.setAttribute('role', 'region');
      wrapper.setAttribute('aria-label', caption);
      wrapper.append(table);
      tableContent = wrapper;
    }
    result.replaceChildren(tableContent);
    if (!map) result.append(source);
    const covered = new Set(rows.map(row => row[0]));
    const missing = selectedCountries().filter(([iso]) => !covered.has(iso)).map(([, labels]) => labels[language]);
    if (missing.length) {
      result.append(element('p', (ko ? '자료 없음: ' : 'No data in this source: ') + missing.join(', '), 'factsheet-source'));
    }
  }

  function selectPeriods(preferred = '') {
    const rows = selection();
    const available = [...new Set(rows.map(row => row[2]))].sort().reverse();
    period.replaceChildren(...available.map(value => {
      const estimate = rows.some(row => row[2] === value && row[4] === 'estimate');
      return new Option(periodLabel(value) + (estimate ? ' (' + estimateLabel + ')' : ''), value);
    }));
    period.disabled = !available.length;
    period.value = available.includes(preferred) ? preferred
      : [...available].find(value => rows.some(row => row[2] === value && row[4] === 'reported')) || available[0] || '';
    render();
  }

  indicator.addEventListener('change', () => selectPeriods());
  period.addEventListener('change', render);
  region?.addEventListener('change', () => {
    resetCountryOptions();
    selectPeriods(period.value);
  });
  country?.addEventListener('change', () => selectPeriods(period.value));
  panel.querySelector('.factsheet-controls').hidden = false;
  resetCountryOptions();
  selectPeriods();
})();
