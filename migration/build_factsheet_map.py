"""Prepare a compact offline basemap from Natural Earth map units."""

import argparse
import json
from pathlib import Path
from urllib.request import urlopen

from shapely import make_valid
from shapely.geometry import box, shape

from build_asia_factsheet_data import COUNTRIES

SOURCE = ('https://raw.githubusercontent.com/nvkelso/natural-earth-vector/'
          'v5.1.2/geojson/ne_50m_admin_0_map_units.geojson')
OUTPUT = Path(__file__).resolve().parents[1] / 'public/assets/data/asia-basemap.js'
CLIP = box(16, -18, 157, 67)
MARKER_POSITIONS = {'IDN': (110.4, -6.7), 'MYS': (102.2, 4.2), 'PSE': (35.2, 31.8)}


def polygon_parts(geometry):
    if geometry.is_empty:
        return
    if geometry.geom_type == 'Polygon':
        yield geometry
    elif geometry.geom_type in {'MultiPolygon', 'GeometryCollection'}:
        for part in geometry.geoms:
            yield from polygon_parts(part)


def compact_ring(ring):
    return [round(value, 2) for point in ring.coords for value in point[:2]]


def build(features):
    shapes = []
    markers = {}
    for feature in features:
        properties = feature['properties']
        iso = properties['ISO_A3_EH']
        geometry = make_valid(shape(feature['geometry'])).intersection(CLIP).simplify(0.065, preserve_topology=True)
        polygons = [
            [compact_ring(part.exterior), *(compact_ring(ring) for ring in part.interiors)]
            for part in polygon_parts(geometry) if part.area >= (0.001 if iso in COUNTRIES else 0.025)
        ]
        if polygons:
            shapes.append([iso if iso in COUNTRIES else '', polygons])
        if iso in COUNTRIES:
            lon, lat = MARKER_POSITIONS.get(iso, (properties['LABEL_X'], properties['LABEL_Y']))
            markers[iso] = [round(lon, 2), round(lat, 2)]
    if markers.keys() != COUNTRIES.keys():
        raise ValueError(f'Missing marker positions: {COUNTRIES.keys() - markers.keys()}')
    return {'shapes': shapes, 'markers': markers}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--geojson', type=Path)
    args = parser.parse_args()
    if args.geojson:
        raw = args.geojson.read_bytes()
    else:
        with urlopen(SOURCE, timeout=40) as response:
            raw = response.read()
    dataset = build(json.loads(raw)['features'])
    OUTPUT.write_text('window.aricAsiaBasemap = ' + json.dumps(dataset, separators=(',', ':')) + ';\n', encoding='utf-8')
    print(f'{len(dataset["shapes"])} map units, {len(dataset["markers"])} country and area markers')


if __name__ == '__main__':
    main()
