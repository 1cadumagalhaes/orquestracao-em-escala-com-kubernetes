from __future__ import annotations

import calendar
import os
import re
import tempfile
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

import duckdb

BASE_URL = "https://arquivos.receitafederal.gov.br/public.php/dav/files/YggdBLfdninEJX9/"
MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
REFS = {"Cnaes.zip": 2, "Municipios.zip": 2, "Naturezas.zip": 2}
COMPANIES = {f"Empresas{i}.zip": 7 for i in range(10)}
ESTABS = {f"Estabelecimentos{i}.zip": 30 for i in range(10)}
KNOWN = {**REFS, **COMPANIES, **ESTABS}
SCHEMAS = {
    **{n: ["codigo", "descricao"] for n in REFS},
    **{
        n: [
            "cnpj_basico",
            "razao_social",
            "natureza_juridica_codigo",
            "qualificacao_responsavel",
            "capital_social",
            "porte_empresa_codigo",
            "ente_federativo",
        ]
        for n in COMPANIES
    },
    **{
        n: [
            "cnpj_basico",
            "cnpj_ordem",
            "cnpj_dv",
            "identificador_matriz_filial",
            "nome_fantasia",
            "situacao_cadastral",
            "data_situacao_cadastral",
            "motivo_situacao_cadastral",
            "nome_cidade_exterior",
            "pais",
            "data_inicio_atividade",
            "cnae_fiscal_principal",
            "cnae_fiscal_secundaria",
            "tipo_logradouro",
            "logradouro",
            "numero",
            "complemento",
            "bairro",
            "cep",
            "uf",
            "municipio_codigo",
            "ddd1",
            "telefone1",
            "ddd2",
            "telefone2",
            "ddd_fax",
            "fax",
            "correio_eletronico",
            "situacao_especial",
            "data_situacao_especial",
        ]
        for n in ESTABS
    },
}


def validate_month(month: str) -> str:
    """Reject anything that is not a calendar YYYY-MM before path/URL interpolation."""
    if not MONTH_RE.fullmatch(month):
        raise ValueError(f"Invalid month {month!r}; expected YYYY-MM")
    return month


def validate_name(name: str) -> str:
    """Reject archive names outside the 23 known sources before touching disk or network."""
    if name not in KNOWN:
        raise ValueError(f"Unknown source archive: {name!r}")
    return name


def month_end(month: str) -> str:
    year, month_number = (int(part) for part in validate_month(month).split("-"))
    return f"{year:04d}-{month_number:02d}-{calendar.monthrange(year, month_number)[1]:02d}"


def connect(root: Path) -> duckdb.DuckDBPyConnection:
    root.mkdir(parents=True, exist_ok=True)
    spill = root / "tmp"
    spill.mkdir(parents=True, exist_ok=True)
    db = duckdb.connect()
    db.execute("SET memory_limit='2GB'")
    db.execute(f"SET temp_directory={_q(str(spill))}")
    db.execute("SET threads=2")
    return db


def _q(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _count(db: duckdb.DuckDBPyConnection, table: str) -> int:
    row = db.execute(f"SELECT count(*) FROM {table}").fetchone()
    if row is None:
        raise RuntimeError(f"Row count unavailable for {table}")
    return int(row[0])


def _cached_names(root: Path, month: str) -> list[str]:
    folder = root / "raw" / validate_month(month)
    if not folder.is_dir():
        return []
    return sorted({p.name for p in folder.glob("*.zip") if p.name in KNOWN})


def discover(root: Path, month: str, offline: bool = False) -> list[str]:
    """Offline: selection from the raw cache. Online: PROPFIND inventory of known sources only.

    The two paths are deliberately distinct: a partially filled cache must never be mistaken
    for a complete online inventory, so an interrupted first download can be resumed.
    """
    validate_month(month)
    if offline:
        cached = _cached_names(root, month)
        if not cached:
            raise FileNotFoundError(f"Offline mode: no cached ZIPs for {root / 'raw' / month}")
        return cached
    request = urllib.request.Request(
        BASE_URL + month + "/",
        data=b"",
        method="PROPFIND",
        headers={"Depth": "1", "Content-Type": "application/xml"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        xml = ET.fromstring(response.read())
    names = sorted(
        {
            Path(urllib.parse.unquote(href)).name
            for href in (e.text for e in xml.iter() if e.tag.endswith("href"))
            if href and href.lower().endswith(".zip")
        }
        & set(KNOWN)
    )
    if not names:
        raise ValueError(f"No known source archives listed for {month}")
    return names


def fetch(root: Path, month: str, name: str, offline: bool = False) -> Path:
    validate_month(month)
    validate_name(name)
    target = root / "raw" / month / name
    if target.exists():
        return target
    if offline:
        raise FileNotFoundError(f"Offline mode: missing cached ZIP {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=target.parent, suffix=".download")
    try:
        # Enter the descriptor context first so the fd is closed even if the request fails.
        with os.fdopen(fd, "wb") as dst:
            request = urllib.request.Request(BASE_URL + month + "/" + urllib.parse.quote(name))
            with urllib.request.urlopen(request, timeout=180) as src:
                while chunk := src.read(1024 * 1024):
                    dst.write(chunk)
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return target


def _open_archive(zip_path: Path) -> tuple[zipfile.ZipFile, str]:
    try:
        archive = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile:
        raise ValueError(f"Invalid ZIP archive: {zip_path.name}") from None
    members = [m for m in archive.infolist() if not m.is_dir()]
    if (
        len(members) != 1
        or Path(members[0].filename).is_absolute()
        or ".." in Path(members[0].filename).parts
    ):
        archive.close()
        raise ValueError(f"ZIP must have exactly one safe file: {zip_path.name}")
    return archive, members[0].filename


def extract(root: Path, month: str, name: str, offline: bool = False) -> Path:
    validate_month(month)
    validate_name(name)
    path = root / "raw" / month / name
    if not path.exists():
        path = fetch(root, month, name, offline)
    archive, member = _open_archive(path)
    output = root / "extracted" / month / f"{name[:-4]}.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, stage_name = tempfile.mkstemp(dir=output.parent, suffix=".csv")
    os.close(fd)
    stage = Path(stage_name)
    try:
        info = archive.getinfo(member)
        crc = 0
        size = 0
        with archive.open(member) as source, stage.open("wb") as dest:
            while chunk := source.read(1024 * 1024):
                crc = zlib.crc32(chunk, crc)
                size += len(chunk)
                # DuckDB's built-in latin-1 reader rejects some real Receita archives, so the
                # transcode happens here. ISO-8859-1 is stateless: chunk boundaries are safe.
                dest.write(chunk.decode("latin-1").encode("utf-8"))
        if size != info.file_size or crc != info.CRC:
            raise ValueError(f"ZIP member failed size/CRC validation: {name}")
        os.replace(stage, output)
    except BaseException:
        stage.unlink(missing_ok=True)
        raise
    finally:
        archive.close()
    return output


def _stage_path(output: Path) -> Path:
    """Clear a stage file left behind by an interrupted run before writing a new one."""
    stage = output.with_suffix(".stage.parquet")
    stage.unlink(missing_ok=True)
    return stage


def _commit(db: duckdb.DuckDBPyConnection, sql: str, params: list[str], output: Path) -> None:
    """Append the destination clause for a stage file, then swap it in atomically."""
    stage = _stage_path(output)
    try:
        db.execute(f"{sql} TO {_q(str(stage))} (FORMAT PARQUET)", params)
        os.replace(stage, output)
    except BaseException:
        stage.unlink(missing_ok=True)
        raise


def process_file(
    root: Path, month: str, name: str, offline: bool = False
) -> dict[str, int | float | str]:
    """Mapped-task primitive: safely extract one archive and materialize its typed Parquet."""
    validate_month(month)
    validate_name(name)
    start = time.monotonic()
    csv_path = extract(root, month, name, offline)
    output = root / "silver" / month / f"{name[:-4]}.parquet"
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = _stage_path(output)
    db = connect(root)
    try:
        schema = SCHEMAS[name]
        column_types = {column: "VARCHAR" for column in schema}
        # Keep only fields needed for the analytics; notably omit names and contact details.
        selected = {
            "Empresas": ["cnpj_basico", "natureza_juridica_codigo", "porte_empresa_codigo"],
            "Estabelecimentos": [
                "cnpj_basico",
                "cnpj_ordem",
                "cnpj_dv",
                "identificador_matriz_filial",
                "situacao_cadastral",
                "data_inicio_atividade",
                "cnae_fiscal_principal",
                "uf",
                "municipio_codigo",
            ],
        }
        projection = selected.get(name.removesuffix(".zip").rstrip("0123456789"), schema)
        if name in REFS:
            projection = schema
        # Identifiers and codes stay VARCHAR (leading zeros preserved); only the opening date
        # becomes DATE. Empty dates map to NULL; any non-empty invalid date fails loudly.
        fields = ", ".join(
            "CASE WHEN \"data_inicio_atividade\" = '' THEN NULL "
            "ELSE strptime(\"data_inicio_atividade\", '%Y%m%d')::DATE END "
            'AS "data_inicio_atividade"'
            if field == "data_inicio_atividade"
            else f'"{field}"'
            for field in projection
        )
        csv_source = (
            f"read_csv({_q(str(csv_path))}, delim=';', header=false, auto_detect=false, "
            "encoding='utf-8', all_varchar=true, quote='\"', escape='\"', "
            f"columns={column_types})"
        )
        try:
            db.execute(
                f"COPY (SELECT {fields} FROM {csv_source}) TO {_q(str(stage))} (FORMAT PARQUET)"
            )
        except duckdb.Error as exc:
            match = re.search(r"Line: (\d+)", str(exc))
            line = match.group(1) if match else "unknown"
            # Never forward the DuckDB message: it can quote source rows with PII.
            raise ValueError(f"Invalid CSV in {name} at line {line}; source row omitted") from None
        rows = _count(db, f"read_parquet({_q(str(stage))})")
    except BaseException:
        stage.unlink(missing_ok=True)
        raise
    finally:
        db.close()
    os.replace(stage, output)
    return {
        "file": name,
        "rows": rows,
        "seconds": round(time.monotonic() - start, 3),
        "bytes": output.stat().st_size,
    }


def silver(
    root: Path, month: str, names: list[str] | None = None, offline: bool = False
) -> list[dict[str, int | float | str]]:
    validate_month(month)
    if names is None:
        try:
            found = discover(root, month, offline)
        except FileNotFoundError:
            found = []
        missing = set(KNOWN) - set(found)
        if missing:
            raise ValueError(f"Incomplete full source set; missing: {', '.join(sorted(missing))}")
        selected = found
    else:
        selected = sorted({validate_name(name) for name in names})
        if not selected:
            raise ValueError("No source archives selected")
    return [process_file(root, month, n, offline) for n in selected]


def _parquet(root: Path, month: str, pattern: str) -> str:
    return _q(str(root / "silver" / month / pattern))


def _require_inputs(root: Path, month: str) -> None:
    folder = root / "silver" / month
    if not any(folder.glob("Estabelecimentos*.parquet")):
        raise FileNotFoundError(f"Missing silver Estabelecimentos*.parquet under {folder}")
    if not any(folder.glob("Empresas*.parquet")):
        raise FileNotFoundError(f"Missing silver Empresas*.parquet under {folder}")
    missing = [name for name in REFS if not (folder / f"{name[:-4]}.parquet").exists()]
    if missing:
        raise FileNotFoundError(f"Missing silver reference tables: {', '.join(missing)}")


# One company row per cnpj_basico. Real snapshots carry rare duplicated company keys, and a
# plain join would multiply establishment rows (and could silently pick a wrong attribute).
# Consensus rule: a label survives only when every non-null value for the key agrees
# (min = max); otherwise it becomes NULL and the company is flagged as conflicting. Nothing
# is invented and no duplicate row is dropped by arbitrary order.
EMPRESA_DEDUP = """(
  SELECT cnpj_basico,
    CASE WHEN min(natureza_juridica_codigo) IS NOT DISTINCT FROM max(natureza_juridica_codigo)
      THEN min(natureza_juridica_codigo) END AS natureza_juridica_codigo,
    CASE WHEN min(porte_empresa_codigo) IS NOT DISTINCT FROM max(porte_empresa_codigo)
      THEN min(porte_empresa_codigo) END AS porte_empresa_codigo,
    (min(natureza_juridica_codigo) IS DISTINCT FROM max(natureza_juridica_codigo)
      OR min(porte_empresa_codigo) IS DISTINCT FROM max(porte_empresa_codigo))
      AS empresa_conflito
  FROM read_parquet({source}, union_by_name=true, hive_partitioning=false)
  GROUP BY cnpj_basico
)"""


def gold(root: Path, month: str) -> dict[str, int | float | str]:
    """Build one row per establishment (grain = full CNPJ), joined to company and labels.

    Company rows are collapsed to one per cnpj_basico with the consensus rule above, so the
    establishment grain is preserved even when the source snapshot duplicates a company key.
    Works on whatever silver files exist for the month; a full run needs all 23 sources.
    """
    validate_month(month)
    _require_inputs(root, month)
    est = _parquet(root, month, "Estabelecimentos*.parquet")
    comp = _parquet(root, month, "Empresas*.parquet")
    parquet = "union_by_name=true, hive_partitioning=false"
    refs = {x: _parquet(root, month, f"{x}.parquet") for x in ("Cnaes", "Municipios", "Naturezas")}
    out = root / "gold" / f"month={month}" / "establishments.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    db = connect(root)
    try:
        source_rows = _count(db, f"read_parquet({est}, {parquet})")
        stage = _stage_path(out)
        try:
            db.execute(
                f"""COPY (
              SELECT e.cnpj_basico, e.cnpj_ordem, e.cnpj_dv, e.identificador_matriz_filial,
                e.situacao_cadastral, e.data_inicio_atividade,
                e.uf, e.municipio_codigo, e.cnae_fiscal_principal,
                c.natureza_juridica_codigo, c.porte_empresa_codigo,
                coalesce(c.empresa_conflito, false) AS empresa_conflito,
                (c.cnpj_basico IS NOT NULL) AS empresa_vinculada,
                cn.descricao AS cnae_descricao, mu.descricao AS municipio_nome,
                na.descricao AS natureza_juridica_descricao,
                '{month}'::VARCHAR AS month
              FROM read_parquet({est}, {parquet}) e
              LEFT JOIN {EMPRESA_DEDUP.format(source=comp)} c USING (cnpj_basico)
              LEFT JOIN read_parquet({refs["Cnaes"]}, {parquet}) cn
                ON e.cnae_fiscal_principal=cn.codigo
              LEFT JOIN read_parquet({refs["Municipios"]}, {parquet}) mu
                ON e.municipio_codigo=mu.codigo
              LEFT JOIN read_parquet({refs["Naturezas"]}, {parquet}) na
                ON c.natureza_juridica_codigo=na.codigo
            )"""
                + f" TO {_q(str(stage))} (FORMAT PARQUET)",
                [],
            )
            # One pass over the staged gold file: total, unmatched and conflicting-company rows.
            counted = db.execute(
                f"SELECT count(*), count(*) FILTER (WHERE NOT empresa_vinculada), "
                f"count(*) FILTER (WHERE empresa_conflito) "
                f"FROM read_parquet({_q(str(stage))}, hive_partitioning=false)"
            ).fetchone()
            if counted is None:
                raise RuntimeError(f"Counts unavailable for {stage}")
            rows, unmatched, conflicts = (int(value) for value in counted)
            if rows != source_rows:
                raise ValueError(
                    f"Gold join changed row count: {rows} rows from {source_rows} establishments"
                )
            os.replace(stage, out)
        except BaseException:
            stage.unlink(missing_ok=True)
            raise
    finally:
        db.close()
    return {
        "file": str(out),
        "rows": rows,
        "unmatched": unmatched,
        "conflicts": conflicts,
        "seconds": round(time.monotonic() - start, 3),
        "bytes": out.stat().st_size,
    }


def mart(root: Path, month: str) -> dict[str, int | float | str]:
    validate_month(month)
    source = root / "gold" / f"month={month}" / "establishments.parquet"
    if not source.exists():
        raise FileNotFoundError(f"Missing gold table {source}")
    end = month_end(month)
    out = root / "mart" / f"month={month}" / "establishments.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    db = connect(root)
    try:
        # Completed years as of the last day of the competence, from the typed DATE column.
        idade_anos = (
            f"date_diff('year', data_inicio_atividade, DATE '{end}') "
            f"- CASE WHEN strftime(DATE '{end}', '%m%d') "
            "< strftime(data_inicio_atividade, '%m%d') THEN 1 ELSE 0 END"
        )
        sql = f"""COPY (SELECT month, uf,
          CASE WHEN uf = 'EX' THEN 'Exterior'
            WHEN uf IN ('SP','RJ','ES','MG') THEN 'Sudeste' WHEN uf IN ('PR','SC','RS') THEN 'Sul'
            WHEN uf IN ('DF','GO','MT','MS') THEN 'Centro-Oeste'
            WHEN uf IN ('AC','AP','AM','PA','RO','RR','TO') THEN 'Norte'
            WHEN uf IN ('AL','BA','CE','MA','PB','PE','PI','RN','SE') THEN 'Nordeste'
            ELSE 'Desconhecida' END AS regiao,
          cnae_fiscal_principal, porte_empresa_codigo, natureza_juridica_codigo,
          identificador_matriz_filial,
          CASE WHEN idade_anos IS NULL THEN 'desconhecida'
            WHEN idade_anos < 1 THEN '<1 ano'
            WHEN idade_anos < 5 THEN '1-4 anos' ELSE '5+ anos' END AS idade_bucket,
          count(*) AS estabelecimentos, count(*) FILTER (WHERE situacao_cadastral='02') AS ativos,
          count(DISTINCT cnpj_basico) AS empresas_distintas
          FROM (SELECT *, {idade_anos} AS idade_anos
            FROM read_parquet(?, hive_partitioning=false)) base
          GROUP BY ALL)"""
        _commit(db, sql, [str(source)], out)
        rows = _count(db, f"read_parquet({_q(str(out))}, hive_partitioning=false)")
    finally:
        db.close()
    return {
        "file": str(out),
        "rows": rows,
        "seconds": round(time.monotonic() - start, 3),
        "bytes": out.stat().st_size,
    }


def run(
    root: Path, month: str, names: list[str] | None = None, offline: bool = False
) -> dict[str, int | float | str]:
    silver(root, month, names, offline)
    gold(root, month)
    return mart(root, month)
