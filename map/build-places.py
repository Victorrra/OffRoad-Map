#!/usr/bin/env python3
"""
Builds bulgaria-places.json.gz — an offline search index of settlements, peaks, huts and
other useful destinations, read by the search panel in index.html.

Usage: python3 map/build-places.py data/sources/bulgaria.osm.pbf bulgaria-places.json.gz

Format: gzip-compressed JSON
  {"v": 1, "kinds": [...], "p": [[name, kindIndex, lat, lon, population], ...]}
"""
import gzip
import json
import sys

import osmium

# order = search priority (bigger places first when names tie)
KINDS = ['city', 'town', 'village', 'hamlet', 'locality', 'peak', 'pass', 'hut', 'spring',
         'lake', 'dam', 'viewpoint', 'camp', 'fuel', 'monastery', 'waterfall', 'cave']


def kind_of(tags):
    place = tags.get('place')
    if place in ('city', 'town', 'village', 'hamlet', 'locality'):
        return place
    if place in ('isolated_dwelling', 'farm'):
        return 'locality'
    n = tags.get('natural')
    if n == 'peak':
        return 'peak'
    if n == 'saddle' or tags.get('mountain_pass') == 'yes':
        return 'pass'
    if n == 'spring':
        return 'spring'
    if n == 'cave_entrance':
        return 'cave'
    if n == 'water' and tags.get('water') in ('lake', 'reservoir', None):
        return 'lake' if tags.get('water') != 'reservoir' else 'dam'
    if tags.get('waterway') == 'waterfall':
        return 'waterfall'
    if tags.get('waterway') == 'dam':
        return 'dam'
    t = tags.get('tourism')
    if t in ('alpine_hut', 'wilderness_hut'):
        return 'hut'
    if t == 'viewpoint':
        return 'viewpoint'
    if t == 'camp_site':
        return 'camp'
    if tags.get('amenity') == 'shelter':
        return 'hut'
    if tags.get('amenity') == 'fuel':
        return 'fuel'
    if tags.get('amenity') == 'monastery' or (tags.get('building') == 'monastery'):
        return 'monastery'
    return None


class Places(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.out = {}

    def add(self, tags, lat, lon):
        name = tags.get('name')
        if not name:
            return
        k = kind_of(tags)
        if k is None:
            return
        if k == 'fuel':
            brand = tags.get('brand')
            if brand and brand.lower() not in name.lower():
                name = brand + ' ' + name
        try:
            pop = int(str(tags.get('population', '0')).replace(' ', '').split(';')[0] or 0)
        except ValueError:
            pop = 0
        key = (name, k, round(lat, 2), round(lon, 2))       # drop duplicates (node + area)
        if key not in self.out:
            self.out[key] = [name, KINDS.index(k), round(lat, 5), round(lon, 5), pop]

    def node(self, n):
        if n.tags and n.location.valid():
            self.add(n.tags, n.location.lat, n.location.lon)

    def area(self, a):
        # lakes, monasteries, places mapped as areas: use the bounding-box centre
        if not a.tags.get('name'):
            return
        try:
            box = osmium.osm.Box()
            for ring in a.outer_rings():
                for nd in ring:
                    box.extend(nd.location)
            if box.valid():
                c = box.bottom_left, box.top_right
                self.add(a.tags, (c[0].lat + c[1].lat) / 2, (c[0].lon + c[1].lon) / 2)
        except Exception:
            pass


def main(src, out):
    h = Places()
    h.apply_file(src, locations=True, idx='flex_mem')
    places = sorted(h.out.values(), key=lambda p: (p[1], -p[4], p[0]))
    data = {'v': 1, 'kinds': KINDS, 'p': places}
    with gzip.open(out, 'wt', encoding='utf-8', compresslevel=9) as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    counts = {}
    for p in places:
        counts[KINDS[p[1]]] = counts.get(KINDS[p[1]], 0) + 1
    print(f'{len(places):,} places:', ', '.join(f'{k} {v}' for k, v in counts.items()))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
