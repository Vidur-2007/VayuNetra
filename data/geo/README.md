# data/geo (Part A)

Built by `services/api/scripts/build_geo.py`; committed so the API never needs the network for geography.

| File | Source | Licence |
|---|---|---|
| `wards.geojson` | GHMC ward boundaries: OpenStreetMap `boundary=administrative`, `admin_level=10` relations, via [datameet/Municipal_Spatial_Data](https://github.com/datameet/Municipal_Spatial_Data/tree/master/Hyderabad) | ODbL 1.0, © OpenStreetMap contributors |
| `features/roads_major.geojson` | OSM `highway=motorway\|trunk\|primary` | ODbL 1.0 |
| `features/industrial.geojson` | OSM `landuse=industrial` (names removed) | ODbL 1.0 |
| `features/construction.geojson` | OSM `landuse=construction`, `building=construction` (names removed) | ODbL 1.0 |
| `features/school.geojson` | OSM `amenity=school` | ODbL 1.0 |
| `features/hospital.geojson` | OSM `amenity=hospital`, `healthcare=hospital` | ODbL 1.0 |

Notes:
- Ward ids are `W` + the GHMC ward number (`W091` = Ward 91 Khairatabad). 144 of 150 wards are mapped in OSM; wards 3, 4, 11, 13, 31 and 113 are missing from the source.
- `centroid` is `[lng, lat]` (area-weighted centroid of the polygon).
- No ward population is published with these boundaries, so `Ward.population` is not served. Hotspot exposure uses an
  equal-share estimate (GHMC Census 2011 total 6,809,970 ÷ 150 wards), labelled `population_est`.
- Industrial and construction features carry no names: VayuNetra never names a facility as a pollution source.
