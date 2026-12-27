"""Exporta a malha verificada e simplificada para o experimento MapLibre."""
import argparse
import json
from pathlib import Path

import numpy as np
import pyproj
import shapely as s

from rastro.geo.malha import verificar_malha
from rastro.geo.publicacao import TOLERANCIA_M, _simplificar_municipios
from rastro.territorio import carregar_referencia


def exportar(malha: Path, saida: Path) -> None:
    meta = verificar_malha(malha)
    ref = carregar_referencia().municipios
    codigos, _, geometrias, _ = _simplificar_municipios(malha, ref)
    proj = pyproj.Transformer.from_crs(5880, 4326, always_xy=True)
    wgs = s.transform(geometrias, lambda x, y: proj.transform(x, y, errcheck=True),
                      interleaved=False)
    if not np.all(s.is_valid(wgs)) or np.any(s.is_empty(wgs)):
        raise ValueError("Geometria WGS84 inválida")
    features = [
        {"type": "Feature", "id": c, "properties": {"municipio_id": c, "nome": ref[c]},
         "geometry": json.loads(s.to_geojson(s.orient_polygons(g)))}
        for c, g in zip(codigos, wgs, strict=True)
    ]
    bruto = json.dumps(
        {"type": "FeatureCollection", "malha_sha256": meta["sha256"],
         "tolerancia_m": TOLERANCIA_M, "features": features},
        ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")
    with saida.open("xb") as arquivo:
        arquivo.write(bruto)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("malha", type=Path)
    parser.add_argument("saida", type=Path)
    args = parser.parse_args()
    exportar(args.malha, args.saida)
