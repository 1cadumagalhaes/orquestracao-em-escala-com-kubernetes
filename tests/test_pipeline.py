import zipfile
from pathlib import Path

import duckdb
import pytest

from cnpj_intel import pipeline
from cnpj_intel.pipeline import extract, fetch, gold, mart, process_file, silver

MONTH = "2026-11"
ESTAB_COLUMNS = [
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
assert len(ESTAB_COLUMNS) == 30


def establishment(**overrides: str) -> str:
    values = {
        "cnpj_basico": "01234567",
        "cnpj_ordem": "0001",
        "cnpj_dv": "09",
        "identificador_matriz_filial": "1",
        "nome_fantasia": "ACME",
        "situacao_cadastral": "02",
        "data_situacao_cadastral": "20200101",
        "motivo_situacao_cadastral": "00",
        "nome_cidade_exterior": "",
        "pais": "",
        "data_inicio_atividade": "20200101",
        "cnae_fiscal_principal": "6201501",
        "cnae_fiscal_secundaria": "",
        "tipo_logradouro": "RUA",
        "logradouro": "A",
        "numero": "1",
        "complemento": "",
        "bairro": "CENTRO",
        "cep": "01000",
        "uf": "SP",
        "municipio_codigo": "7107",
        "ddd1": "",
        "telefone1": "",
        "ddd2": "",
        "telefone2": "",
        "ddd_fax": "",
        "fax": "",
        "correio_eletronico": "",
        "situacao_especial": "",
        "data_situacao_especial": "",
    }
    values.update(overrides)
    return ";".join(values[column] for column in ESTAB_COLUMNS)


def make_zip(root: Path, month: str, name: str, lines: list[str]) -> None:
    folder = root / "raw" / month
    folder.mkdir(parents=True, exist_ok=True)
    # The Receita CSV ends every record with a newline; the fixture must too.
    payload = "\n".join(lines) + "\n"
    with zipfile.ZipFile(folder / name, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("dados.csv", payload.encode("latin-1"))


def fixture(
    root: Path, estabs: list[str] | None = None, companies: list[str] | None = None
) -> None:
    make_zip(
        root,
        MONTH,
        "Empresas1.zip",
        companies or ['01234567;"ACME ""AÇÃO; LTDA""";2062;49;1000;03;'],
    )
    make_zip(
        root,
        MONTH,
        "Estabelecimentos1.zip",
        estabs
        or [
            establishment(),
            establishment(cnpj_ordem="0002", cnpj_dv="10", identificador_matriz_filial="2"),
        ],
    )
    make_zip(root, MONTH, "Cnaes.zip", ["6201501;Desenvolvimento de software"])
    make_zip(root, MONTH, "Municipios.zip", ["7107;São Paulo"])
    make_zip(root, MONTH, "Naturezas.zip", ["2062;Sociedade empresária limitada"])


NAMES = ["Empresas1.zip", "Estabelecimentos1.zip", "Cnaes.zip", "Municipios.zip", "Naturezas.zip"]


def test_extract_transcodes_to_utf8_and_zip_safety(tmp_path: Path) -> None:
    fixture(tmp_path)
    csv = extract(tmp_path, MONTH, "Empresas1.zip")
    # The staged CSV is UTF-8; DuckDB only ever sees UTF-8 (its latin-1 reader rejects some
    # real archives). Decoding as UTF-8 would fail if the transcode were missing.
    assert "AÇÃO" in csv.read_text(encoding="utf-8")
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("../evil", "x")
    (tmp_path / "raw" / MONTH / "bad.zip").write_bytes(bad.read_bytes())
    with pytest.raises(ValueError):
        extract(tmp_path, MONTH, "bad.zip")


def test_two_run_pipeline_is_deterministic_and_keeps_identifiers(tmp_path: Path) -> None:
    fixture(tmp_path)
    fingerprints = []
    for _ in range(2):
        results = silver(tmp_path, MONTH, NAMES)
        assert len(results) == 5
        assert sum(int(result["rows"]) for result in results) == 2 + 1 + 1 + 1 + 1
        gold_result = gold(tmp_path, MONTH)
        assert gold_result["rows"] == 2
        assert gold_result["unmatched"] == 0
        mart_result = mart(tmp_path, MONTH)
        assert mart_result["rows"] == 2  # grain includes matriz/filial
        db = duckdb.connect()
        try:
            fingerprints.append(
                db.execute(
                    "SELECT * EXCLUDE (month) FROM read_parquet(?, hive_partitioning=false) "
                    "ORDER BY cnpj_ordem",
                    [str(tmp_path / "gold/month=2026-11/establishments.parquet")],
                ).fetchall()
            )
            types = {
                name: kind
                for name, kind, *_ in db.execute(
                    "DESCRIBE SELECT * FROM read_parquet(?)",
                    [str(tmp_path / "gold/month=2026-11/establishments.parquet")],
                ).fetchall()
            }
        finally:
            db.close()
        assert types["data_inicio_atividade"] == "DATE"
        assert types["cnpj_basico"] == "VARCHAR"
    assert fingerprints[0] == fingerprints[1]
    assert [row[0:3] for row in fingerprints[0]] == [
        ("01234567", "0001", "09"),
        ("01234567", "0002", "10"),
    ]


def test_full_silver_rejects_missing_files(tmp_path: Path) -> None:
    (tmp_path / "raw" / MONTH).mkdir(parents=True)
    with pytest.raises(ValueError, match="Incomplete full source set"):
        silver(tmp_path, MONTH, offline=True)


def test_invalid_csv_reports_line_without_source_pii(tmp_path: Path) -> None:
    fixture(tmp_path, estabs=["01234567;0001;PIIVAZAMENTO"])
    with pytest.raises(ValueError) as error:
        process_file(tmp_path, MONTH, "Estabelecimentos1.zip")
    message = str(error.value)
    assert "line 1" in message
    assert "PIIVAZAMENTO" not in message
    assert "VAZAMENTO" not in message
    assert "dados.csv" not in message


def test_gold_marks_unmatched_company_and_preserves_rows(tmp_path: Path) -> None:
    fixture(
        tmp_path,
        estabs=[
            establishment(),
            establishment(cnpj_basico="99999999", cnpj_ordem="0002", cnpj_dv="10"),
        ],
    )
    silver(tmp_path, MONTH, NAMES)
    assert gold(tmp_path, MONTH)["unmatched"] == 1
    db = duckdb.connect()
    try:
        rows = db.execute(
            "SELECT cnpj_basico, empresa_vinculada FROM read_parquet(?) ORDER BY cnpj_basico",
            [str(tmp_path / "gold/month=2026-11/establishments.parquet")],
        ).fetchall()
    finally:
        db.close()
    assert rows == [("01234567", True), ("99999999", False)]


def test_gold_collapses_identical_duplicate_company_rows(tmp_path: Path) -> None:
    duplicate = '01234567;"ACME ""AÇÃO; LTDA""";2062;49;1000;03;'
    fixture(tmp_path, companies=[duplicate, duplicate], estabs=[establishment()])
    silver(tmp_path, MONTH, NAMES)
    result = gold(tmp_path, MONTH)
    # Two company rows on the same key must not duplicate the establishment row.
    assert result["rows"] == 1
    assert result["conflicts"] == 0
    db = duckdb.connect()
    try:
        rows = db.execute(
            "SELECT cnpj_basico, natureza_juridica_codigo, porte_empresa_codigo, "
            "empresa_conflito, empresa_vinculada FROM read_parquet(?)",
            [str(tmp_path / "gold/month=2026-11/establishments.parquet")],
        ).fetchall()
    finally:
        db.close()
    # Identical duplicates agree, so the consensus keeps the real values.
    assert rows == [("01234567", "2062", "03", False, True)]
    assert mart(tmp_path, MONTH)["rows"] == 1


def test_gold_nulls_only_ambiguous_company_attributes(tmp_path: Path) -> None:
    fixture(
        tmp_path,
        companies=[
            '01234567;"ACME ""AÇÃO; LTDA""";2062;49;1000;03;',
            # Same key, same natureza, conflicting porte.
            '01234567;"ACME ""AÇÃO; LTDA""";2062;49;1000;01;',
        ],
        estabs=[establishment()],
    )
    silver(tmp_path, MONTH, NAMES)
    result = gold(tmp_path, MONTH)
    assert result["rows"] == 1
    assert result["unmatched"] == 0
    assert result["conflicts"] == 1
    db = duckdb.connect()
    try:
        rows = db.execute(
            "SELECT cnpj_basico, natureza_juridica_codigo, porte_empresa_codigo, "
            "natureza_juridica_descricao, empresa_conflito, empresa_vinculada "
            "FROM read_parquet(?)",
            [str(tmp_path / "gold/month=2026-11/establishments.parquet")],
        ).fetchall()
    finally:
        db.close()
    # Agreeing attribute survives; the ambiguous one is NULL, never an arbitrary pick.
    assert rows == [("01234567", "2062", None, "Sociedade empresária limitada", True, True)]
    assert mart(tmp_path, MONTH)["rows"] == 1


def test_mart_classifies_exterior_and_completed_years(tmp_path: Path) -> None:
    fixture(
        tmp_path,
        estabs=[
            establishment(uf="EX", data_inicio_atividade="20211201"),
            establishment(cnpj_ordem="0002", uf="ZZ", data_inicio_atividade="20211130"),
            establishment(cnpj_ordem="0003", uf="SP", data_inicio_atividade="20200101"),
        ],
    )
    silver(tmp_path, MONTH, NAMES)
    gold(tmp_path, MONTH)
    mart(tmp_path, MONTH)
    db = duckdb.connect()
    try:
        rows = db.execute(
            "SELECT uf, regiao, idade_bucket FROM read_parquet(?) ORDER BY uf",
            [str(tmp_path / "mart/month=2026-11/establishments.parquet")],
        ).fetchall()
    finally:
        db.close()
    assert rows == [
        ("EX", "Exterior", "1-4 anos"),
        ("SP", "Sudeste", "5+ anos"),
        ("ZZ", "Desconhecida", "5+ anos"),
    ]


def test_month_and_archive_names_are_validated(tmp_path: Path) -> None:
    for bad_month in ("2026-13", "2026-00", "../2026-11", "202611", ""):
        with pytest.raises(ValueError):
            pipeline.discover(tmp_path, bad_month, offline=True)
    with pytest.raises(ValueError):
        fetch(tmp_path, MONTH, "../Estabelecimentos1.zip", offline=True)
    with pytest.raises(ValueError):
        extract(tmp_path, MONTH, "Desconhecido.zip", offline=True)
    with pytest.raises(ValueError):
        silver(tmp_path, MONTH, ["Estabelecimentos1.zip/../../x"])


def test_online_inventory_differs_from_offline_cache(tmp_path: Path, monkeypatch) -> None:
    xml = b"""<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">
    <d:response><d:href>/public.php/dav/files/X/2026-11/</d:href></d:response>
    <d:response><d:href>/public.php/dav/files/X/2026-11/Empresas1.zip</d:href></d:response>
    <d:response><d:href>/public.php/dav/files/X/2026-11/Estabelecimentos1.zip</d:href></d:response>
    <d:response><d:href>/public.php/dav/files/X/2026-11/Extra.zip</d:href></d:response>
    </d:multistatus>"""

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return xml

    monkeypatch.setattr(pipeline.urllib.request, "urlopen", lambda *a, **k: Response())
    inventory = pipeline.discover(tmp_path, MONTH)
    assert inventory == ["Empresas1.zip", "Estabelecimentos1.zip"]

    cached = tmp_path / "raw" / MONTH
    cached.mkdir(parents=True)
    (cached / "Empresas1.zip").write_bytes(b"partial")
    (cached / "Desconhecido.zip").write_bytes(b"x")
    assert pipeline.discover(tmp_path, MONTH, offline=True) == ["Empresas1.zip"]
    # A partial cache never masks the online inventory, so a failed download can resume.
    assert pipeline.discover(tmp_path, MONTH) == ["Empresas1.zip", "Estabelecimentos1.zip"]


def test_stale_stage_file_is_replaced_not_mixed(tmp_path: Path) -> None:
    fixture(tmp_path)
    stage = tmp_path / "silver" / MONTH / "Estabelecimentos1.stage.parquet"
    stage.parent.mkdir(parents=True)
    stage.write_bytes(b"stale")
    result = process_file(tmp_path, MONTH, "Estabelecimentos1.zip")
    assert result["rows"] == 2
    assert not stage.exists()
