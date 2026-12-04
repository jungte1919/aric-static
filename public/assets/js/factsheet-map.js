(() => {
  const basemap = window.aricAsiaBasemap;
  if (!basemap) return;

  const BOUNDS = {
    all: [23, -13, 152, 58],
    east: [70, 16, 150, 56],
    southeast: [89, -13, 144, 29],
    south: [42, -2, 99, 39],
    central: [44, 34, 91, 57],
    west: [23, 11, 62, 46],
  };
  const TOTALS = new Set([
    'population', 'gdp', 'migrants', 'students', 'trade', 'exports', 'imports',
    'merchandise_exports', 'merchandise_imports',
  ]);
  const POINT_AREAS = new Set(['BHR', 'BRN', 'HKG', 'MAC', 'MDV', 'PSE', 'QAT', 'SGP']);
  const COLORS = {
    water: '#eaf4f8', context: '#f6f4ed', unknown: '#c7ced2', border: '#869da7',
    circle: 'rgba(8, 105, 146, .68)', circleEdge: '#075472', selected: '#142e4d',
  };
  const SEQUENTIAL = ['#e0f2f2', '#acdcd9', '#70bab8', '#257d86', '#155064'];
  const DIVERGING = ['#a94825', '#e6a184', '#f3eee7', '#79bbb3', '#196655'];

  function projection(canvas, region) {
    const [west, south, east, north] = BOUNDS[region] || BOUNDS.all;
    const scale = Math.min((canvas.width - 48) / (east - west), (canvas.height - 42) / (north - south));
    const centerLon = (west + east) / 2;
    const centerLat = (south + north) / 2;
    return (lon, lat) => [
      canvas.width / 2 + (lon - centerLon) * scale,
      canvas.height / 2 - (lat - centerLat) * scale,
    ];
  }

  function pathFor(polygons, project) {
    const shape = new Path2D();
    for (const polygon of polygons) {
      for (const ring of polygon) {
        shape.moveTo(...project(ring[0], ring[1]));
        for (let i = 2; i < ring.length; i += 2) shape.lineTo(...project(ring[i], ring[i + 1]));
        shape.closePath();
      }
    }
    return shape;
  }

  function scaleFor(metric, values) {
    const low = Math.min(...values);
    const high = Math.max(...values);
    if (TOTALS.has(metric)) {
      return {
        kind: 'circle', bounds: [high * .1, high * .4, high],
        radius: value => high > 0 ? 27 * Math.sqrt(value / high) : 0,
      };
    }
    const diverges = metric === 'population_growth' && low < 0 && high > 0;
    const extent = Math.max(-low, high);
    const min = diverges ? -extent : low;
    const max = diverges ? extent : high;
    const colors = diverges ? DIVERGING : SEQUENTIAL;
    const color = value => {
      if (min === max) return colors[2];
      const index = Math.min(colors.length - 1, Math.floor((value - min) / (max - min) * colors.length));
      return colors[Math.max(0, index)];
    };
    return {kind: 'shade', bounds: diverges ? [min, 0, max] : [min, max], colors, color};
  }

  function legendFor(node, scale, format, unit, ko) {
    const label = document.createElement('strong');
    label.textContent = (scale.kind === 'circle' ? (ko ? '원 크기' : 'Circle size') : (ko ? '색 농도' : 'Shading')) + ' · ' + unit;
    const key = document.createElement('div');
    key.className = 'factsheet-map-key';
    if (scale.kind === 'circle') {
      for (const value of new Set(scale.bounds)) {
        const item = document.createElement('span');
        const symbol = document.createElement('i');
        symbol.className = 'factsheet-map-key-circle';
        symbol.style.width = symbol.style.height = Math.max(3, 2 * scale.radius(value) * .43) + 'px';
        item.append(symbol, format(value));
        key.append(item);
      }
    } else {
      const gradient = document.createElement('span');
      gradient.className = 'factsheet-map-key-gradient';
      gradient.style.background = 'linear-gradient(to right, ' + scale.colors.join(', ') + ')';
      const labels = document.createElement('span');
      labels.className = 'factsheet-map-key-values';
      labels.append(...scale.bounds.map(value => {
        const valueLabel = document.createElement('span');
        valueLabel.textContent = format(value);
        return valueLabel;
      }));
      key.append(gradient, labels);
    }
    const missing = document.createElement('span');
    missing.className = 'factsheet-map-key-missing';
    missing.textContent = ko ? '자료 없음' : 'No data';
    node.replaceChildren(label, key, missing);
  }

  window.renderAricFactsheetMap = (node, options) => {
    const {metric, rows, referenceValues, countries, allowed, region, caption, unit, format, formatCompact, ko} = options;
    const canvas = node.querySelector('canvas');
    const ctx = canvas.getContext('2d');
    if (!ctx || !rows.length) return false;
    canvas.setAttribute('aria-label', caption);
    node.querySelector('[data-map-caption]').textContent = caption;
    const project = projection(canvas, region);
    const scale = scaleFor(metric, referenceValues);
    const values = new Map(rows.map(([iso, , , value]) => [iso, value]));
    const paths = [];
    ctx.fillStyle = COLORS.water;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    for (const [iso, polygons] of basemap.shapes) {
      const shape = pathFor(polygons, project);
      const active = allowed.has(iso);
      const value = values.get(iso);
      ctx.fillStyle = !active ? COLORS.context : value === undefined ? COLORS.unknown
        : scale.kind === 'shade' ? scale.color(value) : '#dde9eb';
      ctx.fill(shape, 'evenodd');
      ctx.strokeStyle = active ? COLORS.border : '#bdc6c8';
      ctx.lineWidth = active ? .95 : .65;
      ctx.stroke(shape);
      if (active) paths.push({iso, shape});
    }
    const markers = [];
    const order = [...allowed].sort((a, b) => (values.get(b) ?? -1) - (values.get(a) ?? -1));
    for (const iso of order) {
      const location = basemap.markers[iso];
      if (!location || (scale.kind === 'shade' && !POINT_AREAS.has(iso) && allowed.size !== 1)) continue;
      const [x, y] = project(...location);
      const value = values.get(iso);
      const noData = value === undefined;
      const circle = scale.kind === 'circle';
      const r = circle && !noData ? Math.max(2, scale.radius(value)) : 4.5;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fillStyle = noData ? COLORS.unknown : circle ? COLORS.circle : scale.color(value);
      ctx.fill();
      ctx.strokeStyle = circle && !noData ? COLORS.circleEdge : COLORS.selected;
      ctx.lineWidth = 1.2;
      ctx.stroke();
      markers.push({iso, x, y, r});
    }
    legendFor(node.querySelector('[data-map-legend]'), scale, scale.kind === 'circle' ? formatCompact : format, unit, ko);

    const detail = node.querySelector('[data-map-detail]');
    const tooltip = node.querySelector('[data-map-tooltip]');
    const tooltipName = tooltip.querySelector('strong');
    const tooltipValue = tooltip.querySelector('span');
    const guidance = ko ? '지도에서 국가·지역을 선택하면 값을 볼 수 있습니다.' : 'Select a country or area on the map to see its value.';
    let locked = {iso: allowed.size === 1 ? [...allowed][0] : ''};
    function show({iso, point}) {
      const value = values.get(iso);
      const labels = countries[iso];
      const displayValue = value === undefined ? (ko ? '자료 없음' : 'No data') : format(value) + ' ' + unit;
      const text = labels ? labels[ko ? 1 : 0] + ' · ' + displayValue : guidance;
      if (detail.textContent !== text) detail.textContent = text;
      tooltip.hidden = !labels || !point;
      if (tooltip.hidden) return;

      tooltipName.textContent = labels[ko ? 1 : 0];
      tooltipValue.textContent = displayValue;
      const {clientWidth: width, clientHeight: height} = canvas.parentElement;
      const [x, y] = point;
      const px = x * width / canvas.width;
      const py = y * height / canvas.height;
      const left = Math.min(px + 12, width - tooltip.offsetWidth - 6);
      const above = py - tooltip.offsetHeight - 9;
      const top = above >= 6 ? above : Math.min(py + 12, height - tooltip.offsetHeight - 6);
      tooltip.style.left = Math.max(6, left) + 'px';
      tooltip.style.top = Math.max(6, top) + 'px';
    }
    function hit(event) {
      const rect = canvas.getBoundingClientRect();
      const x = (event.clientX - rect.left) * canvas.width / rect.width;
      const y = (event.clientY - rect.top) * canvas.height / rect.height;
      const point = [x, y];
      for (let i = markers.length - 1; i >= 0; i--) {
        const marker = markers[i];
        if (Math.hypot(x - marker.x, y - marker.y) <= Math.max(marker.r, 9)) return {iso: marker.iso, point};
      }
      const iso = paths.find(({shape}) => ctx.isPointInPath(shape, x, y, 'evenodd'))?.iso || '';
      return {iso, point};
    }
    canvas.onpointermove = event => {
      if (event.pointerType === 'touch') return;
      const result = hit(event);
      canvas.style.cursor = result.iso ? 'pointer' : '';
      show(result.iso ? result : locked);
    };
    canvas.onpointerleave = () => show(locked);
    canvas.onclick = event => {
      locked = hit(event);
      canvas.focus({preventScroll: true});
      show(locked);
    };
    canvas.onkeydown = event => {
      if (event.key !== 'Escape') return;
      locked = {iso: ''};
      show(locked);
    };
    show(locked);
    return true;
  };
})();
