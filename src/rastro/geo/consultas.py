"""Análise SQL embutida, sem carregar extensões; grupos explicitamente permitidos."""

from pathlib import Path

import duckdb

from .diagnostico import verificar_diagnostico

CAMPOS = {"comparacao", "topologia", "h3_r6"}


def consultar(pasta, campo):
    if campo not in CAMPOS:
        raise ValueError("Agrupamento geo não permitido")
    meta = verificar_diagnostico(pasta)
    arquivo = str((Path(pasta) / "focos.parquet").resolve())
    if any(c in arquivo for c in "*?[]"):
        raise ValueError("Caminho de consulta não pode conter padrões glob")
    with duckdb.connect(
        config={
            "threads": 2,
            "memory_limit": "256MB",
            "autoinstall_known_extensions": False,
            "autoload_known_extensions": False,
        }
    ) as con:
        rows = con.execute(
            f'SELECT "{campo}", count(*) FROM read_parquet(?) GROUP BY 1 ORDER BY 1',
            [arquivo],
        ).fetchall()
    if sum(n for _, n in rows) != meta["dados"]["total"]:
        raise ValueError("Agregação SQL não conserva os focos")
    return {
        "diagnostico_sha256": meta["sha256"],
        "por": campo,
        "grupos": [{"chave": k, "total": n} for k, n in rows],
    }
