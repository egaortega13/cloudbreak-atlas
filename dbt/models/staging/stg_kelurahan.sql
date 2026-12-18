-- Kelurahan polygons with the 0.1° rain cell of their centroid.
select
    code as kelurahan_code,
    name,
    kabkota,
    geometry,
    round(floor(centroid_lon * 10) / 10 + 0.05, 2) as cell_lon,
    round(floor(centroid_lat * 10) / 10 + 0.05, 2) as cell_lat
from read_parquet('{{ var("lake_root") }}/static/kelurahan.parquet')
