#!/usr/bin/env python3
"""
Packs an ENVI Int16 elevation grid (from gdalwarp) into bulgaria-dem.bin.gz for the app.

Usage: python3 map/pack-dem.py dem-grid.bil bulgaria-dem.bin.gz

Format (little endian, then gzip-compressed), read by index.html:
  "ORDM", u32 version=1, u32 cols, u32 rows,
  f64 west (lon of the left edge), f64 north (lat of the top edge), f64 step (degrees per cell),
  i16[rows*cols] elevations in metres, row by row from the top, each row delta-encoded
  (first value absolute, then differences to the previous cell) — compresses much better.
"""
import gzip
import re
import struct
import sys
from array import array


def read_header(hdr_path):
    text = open(hdr_path).read()
    def num(key):
        return int(re.search(key + r'\s*=\s*(\d+)', text).group(1))
    cols, rows = num('samples'), num('lines')
    mi = re.search(r'map info\s*=\s*\{([^}]*)\}', text).group(1).split(',')
    # map info = {Geographic Lat/Lon, 1, 1, west, north, xstep, ystep, ...}
    west, north, xstep, ystep = float(mi[3]), float(mi[4]), float(mi[5]), float(mi[6])
    if abs(xstep - ystep) > 1e-12:
        sys.exit('expected square cells')
    byte_order = int(re.search(r'byte order\s*=\s*(\d)', text).group(1))
    return cols, rows, west, north, xstep, byte_order


def main(src, out):
    hdr = src.rsplit('.', 1)[0] + '.hdr'
    cols, rows, west, north, step, byte_order = read_header(hdr)
    data = array('h')
    with open(src, 'rb') as f:
        data.fromfile(f, cols * rows)
    if (byte_order == 1) != (sys.byteorder == 'big'):
        data.byteswap()
    # sea / no-data → 0 m
    for i, v in enumerate(data):
        if v < -1000:
            data[i] = 0
    delta = array('h', bytes(2 * cols * rows))
    for r in range(rows):
        base = r * cols
        prev = 0
        for c in range(cols):
            v = data[base + c]
            d = v - prev
            delta[base + c] = ((d + 32768) % 65536) - 32768   # wrap like int16
            prev = v
    if sys.byteorder != 'little':
        delta.byteswap()
    header = b'ORDM' + struct.pack('<III', 1, cols, rows) + struct.pack('<ddd', west, north, step)
    with gzip.open(out, 'wb', compresslevel=9) as f:
        f.write(header)
        f.write(delta.tobytes())
    lo, hi = min(data), max(data)
    print(f'grid {cols} x {rows}, step {step:.6f}°, elevation {lo}..{hi} m')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
