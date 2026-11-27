#!/usr/bin/env bash
# Builds the terrain data from Copernicus GLO-30 elevation tiles (data/dem/*.tif):
#   bulgaria-dem.bin.gz           elevation grid for route profiles and altitude (map/pack-dem.py)
#   data/sources/contours.gpkg    50 m contour lines, read by Planetiler into bulgaria.pmtiles
#   bulgaria-hillshade.pmtiles    shaded relief raster tiles (zoom 6–12)
# Needs: gdal-bin, python3, pmtiles (go-pmtiles CLI).
set -euo pipefail

DEM_DIR=${1:-data/dem}
WORK=data/terrain
mkdir -p "$WORK" data/sources
TIF="-co COMPRESS=DEFLATE -co TILED=YES -co BIGTIFF=IF_SAFER"
# Bulgaria with a small margin (matches the vector map bounds)
WEST=22.30; SOUTH=41.20; EAST=28.70; NORTH=44.25

echo "== Mosaic"
gdalbuildvrt -q -overwrite "$WORK/dem.vrt" "$DEM_DIR"/*.tif

echo "== Elevation grid for the app (1/600°, about 140–185 m)"
gdalwarp -q -overwrite -r average -te $WEST $SOUTH $EAST $NORTH \
  -tr 0.0016666666666667 0.0016666666666667 -ot Int16 -dstnodata -32768 \
  -of ENVI "$WORK/dem.vrt" "$WORK/grid.bil"
python3 map/pack-dem.py "$WORK/grid.bil" bulgaria-dem.bin.gz

echo "== Contours (50 m, from a lightly smoothed DEM)"
gdalwarp -q -overwrite -r average -te $WEST $SOUTH $EAST $NORTH \
  -tr 0.0005 0.0005 $TIF "$WORK/dem.vrt" "$WORK/dem_smooth.tif"
rm -f "$WORK/contours_raw.gpkg" data/sources/contours.gpkg
gdal_contour -q -a ele -i 50 -f GPKG "$WORK/dem_smooth.tif" "$WORK/contours_raw.gpkg"
# idx = "yes" on every 250 m line (thicker, labelled, shown from zoom 11)
ogr2ogr -q -f GPKG data/sources/contours.gpkg "$WORK/contours_raw.gpkg" -nln contours -dialect SQLite \
  -sql "SELECT geom, CAST(ele AS INTEGER) AS ele, CASE WHEN CAST(ele AS INTEGER) % 250 = 0 THEN 'yes' ELSE 'no' END AS idx FROM contour WHERE ele > 0"

echo "== Hillshade (Web Mercator, zoom 12 resolution)"
gdalwarp -q -overwrite -t_srs EPSG:3857 -r bilinear -te_srs EPSG:4326 -te $WEST $SOUTH $EAST $NORTH \
  -tr 38.21851414 38.21851414 $TIF "$WORK/dem.vrt" "$WORK/dem3857.tif"
# Web Mercator stretches distances by 1/cos(lat) ≈ 1.36 here — compensate the vertical scale
gdaldem hillshade -q -multidirectional -z 1.36 -compute_edges $TIF "$WORK/dem3857.tif" "$WORK/hs.tif"
# Flat ground → white, shadows → grey, so the layer can be multiplied over the map
cat > "$WORK/ramp.txt" <<'EOF'
0   70 70 70
120 160 160 160
175 245 245 245
200 255 255 255
255 255 255 255
EOF
gdaldem color-relief -q $TIF "$WORK/hs.tif" "$WORK/ramp.txt" "$WORK/hs_rgb.tif"
rm -f "$WORK/hillshade.mbtiles"
gdal_translate -q -of MBTILES -co TILE_FORMAT=JPEG -co QUALITY=70 -co NAME="Релеф България" \
  "$WORK/hs_rgb.tif" "$WORK/hillshade.mbtiles"
gdaladdo -q -r average "$WORK/hillshade.mbtiles" 2 4 8 16 32 64
rm -f bulgaria-hillshade.pmtiles
pmtiles convert "$WORK/hillshade.mbtiles" bulgaria-hillshade.pmtiles

ls -lh bulgaria-dem.bin.gz data/sources/contours.gpkg bulgaria-hillshade.pmtiles
