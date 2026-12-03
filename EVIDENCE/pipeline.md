# Etapa 1 — Pipeline CNPJ no desktop (linux/amd64)

## Inventário da Receita — VERIFICADO (2026-11)

Escolha: competência mais recente publicada no diretório WebDAV na execução de 2026-12-02 (hora local). Foram selecionados os dez ZIPs de empresas, dez de estabelecimentos e as tabelas de domínio usadas pelo pipeline. A soma abaixo é de `getcontentlength` **publicados**, não de CSVs lidos.

```bash
curl -fsS --max-time 15 -X PROPFIND -H 'Depth: 1' \
  'https://arquivos.receitafederal.gov.br/public.php/dav/files/YggdBLfdninEJX9/'
curl -fsS --max-time 15 -X PROPFIND -H 'Depth: 1' \
  'https://arquivos.receitafederal.gov.br/public.php/dav/files/YggdBLfdninEJX9/2026-11/'
```

Saída do primeiro XML, campos `DAV:href` (dois meses finais; também há `cnpj.tar.gz` na raiz):

```text
/public.php/dav/files/YggdBLfdninEJX9/2026-10/
/public.php/dav/files/YggdBLfdninEJX9/2026-11/
```

Saída do segundo XML, campos `DAV:href` e `DAV:getcontentlength` filtrados para as 23 entradas:

```text
Cnaes.zip 22078
Empresas0.zip 580989288
Empresas1.zip 77906042
Empresas2.zip 79128361
Empresas3.zip 85101965
Empresas4.zip 90215342
Empresas5.zip 97296322
Empresas6.zip 94174592
Empresas7.zip 98646283
Empresas8.zip 98698336
Empresas9.zip 94274393
Estabelecimentos0.zip 2321438760
Estabelecimentos1.zip 342021474
Estabelecimentos2.zip 336210956
Estabelecimentos3.zip 369176602
Estabelecimentos4.zip 340015213
Estabelecimentos5.zip 337828592
Estabelecimentos6.zip 368035905
Estabelecimentos7.zip 337438307
Estabelecimentos8.zip 351173799
Estabelecimentos9.zip 357878259
Municipios.zip 43443
Naturezas.zip 1585
files=23 bytes=6857715897
exit=0
```

## Primeiro checkpoint de leitura — VERIFICADO, parcial

O probe independente lê CSVs inteiros dos ZIPs, valida o número de campos em cada registro e deixa `zipfile` verificar o CRC ao chegar no fim. Não imprime nenhum dado de uma linha. A memória abaixo é do **processo Python no desktop**, não de um pod; não serve como medição de pico do DAG.

```bash
uv run --no-project --offline --python 3.12 python - .local/receita/raw/2026-11/{Empresas1,Empresas2,Cnaes,Municipios,Naturezas}.zip <<'PY'
import csv
import io
import sys
import time
import zipfile
from pathlib import Path

for filename in sys.argv[1:]:
    path = Path(filename)
    start = time.monotonic()
    with zipfile.ZipFile(path) as archive:
        members = [member for member in archive.infolist() if not member.is_dir()]
        if len(members) != 1:
            raise ValueError(f"{path.name}: expected one CSV")
        member = members[0]
        with archive.open(member) as raw, io.TextIOWrapper(raw, encoding="latin-1", newline="") as source:
            reader = csv.reader(source, delimiter=";", strict=True)
            width = 30 if path.name.startswith("Estabelecimentos") else 7 if path.name.startswith("Empresas") else 2
            rows = 0
            for rows, row in enumerate(reader, 1):
                if len(row) != width:
                    raise ValueError(f"{path.name}: row {rows} contains {len(row)} fields, expected {width}")
    print(f"{path.name}: {rows} registros, {width} colunas, zip={path.stat().st_size} B, csv={member.file_size} B, CRC=OK, tempo={time.monotonic()-start:.3f}s", flush=True)
import resource
print(f"peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}")
PY
```

```text
Empresas1.zip: 4494860 registros, 7 colunas, zip=77906042 B, csv=325910903 B, CRC=OK, tempo=5.129s
Empresas2.zip: 4494860 registros, 7 colunas, zip=79128361 B, csv=344239541 B, CRC=OK, tempo=5.638s
Cnaes.zip: 1359 registros, 2 colunas, zip=22078 B, csv=88215 B, CRC=OK, tempo=0.002s
Municipios.zip: 5572 registros, 2 colunas, zip=43443 B, csv=120435 B, CRC=OK, tempo=0.003s
Naturezas.zip: 92 registros, 2 colunas, zip=1585 B, csv=4215 B, CRC=OK, tempo=0.000s
peak_rss_kib=34052
exit=0
```

O mesmo comando, trocando a lista de ZIPs por `.local/receita/raw/2026-11/Estabelecimentos2.zip`:

```text
Estabelecimentos2.zip: 4753435 registros, 30 colunas, zip=336210956 B, csv=1092255445 B, CRC=OK, tempo=17.882s
peak_rss_kib=34168
exit=0
```

Total parcial: **8.989.720 registros de empresas** (2 de 10 ZIPs) e **4.753.435 registros de estabelecimentos** (1 de 10 ZIPs); são entidades e denominadores diferentes. As 7.023 linhas de referências são contadas separadamente. Não é a contagem do mês nem uma prova de silver, gold ou mart.

Conferência independente do mesmo ZIP de estabelecimentos: `situacao_cadastral=02`, ligação de CNAE primário à referência e ocorrência de UF estrangeira. O mart deve distinguir `EX` das 27 UFs brasileiras.

```bash
uv run --no-project --offline --python 3.12 python - .local/receita/raw/2026-11 <<'PY'
import collections, csv, datetime, io, re, sys, zipfile
from pathlib import Path
root = Path(sys.argv[1]); known = set()
with zipfile.ZipFile(root / 'Cnaes.zip') as z:
    with io.TextIOWrapper(z.open(z.namelist()[0]), encoding='latin-1', newline='') as text:
        known = {code for code, _ in csv.reader(text, delimiter=';', strict=True)}
stats = collections.Counter(); ufs = collections.Counter()
with zipfile.ZipFile(root / 'Estabelecimentos2.zip') as z:
    with io.TextIOWrapper(z.open(z.namelist()[0]), encoding='latin-1', newline='') as text:
        for row in csv.reader(text, delimiter=';', strict=True):
            stats['rows'] += 1
            stats['active_status_02'] += row[5] == '02'
            stats['primary_cnae_missing_reference'] += row[11] not in known
            ufs[row[19]] += 1
            try:
                date = datetime.date(int(row[10][:4]), int(row[10][4:6]), int(row[10][6:8]))
            except ValueError:
                stats['date_missing_or_invalid'] += 1
            else:
                stats['date_after_month'] += date > datetime.date(2026, 11, 30)
print(dict(sorted(stats.items())))
print('uf_codes=',len(ufs), 'exterior_rows=',ufs['EX'], 'empty_uf_rows=',ufs[''])
PY
```

```text
{'active_status_02': 2040104, 'date_after_month': 0, 'primary_cnae_missing_reference': 0, 'rows': 4753435}
uf_codes= 28 exterior_rows= 10783 empty_uf_rows= 0
exit=0
```

## Parser DuckDB com dado real — VERIFICADO

Com esquema explícito e `auto_detect=false`, o DuckDB usou escape vazio e falhou no primeiro campo com aspas dobradas do ZIP. Trecho selecionado da saída (a linha de dados foi omitida):

```text
_duckdb.InvalidInputException: Invalid Input Error: CSV Error on Line: 5063
Value with unterminated quote found.
  escape = (empty) (Auto-Detected)
exit=1
```

Com `quote='"', escape='"'`, parser estrito e sem descartar linhas:

```bash
set -o pipefail
unzip -p .local/receita/raw/2026-11/Estabelecimentos2.zip | uv run --no-project --offline --python 3.12 --with duckdb==1.4.4 python /dev/fd/3 3<<'PY'
import duckdb, resource, time
start = time.monotonic()
db = duckdb.connect()
db.execute('SET threads=2')
cols = '{' + ','.join(f"'c{i}':'VARCHAR'" for i in range(30)) + '}'
try:
    result = db.execute(f"""
SELECT count(*), count(*) FILTER (WHERE c5='02'), count(*) FILTER (WHERE c19='EX')
FROM read_csv('/dev/stdin', delim=';', header=false, auto_detect=false, encoding='latin-1', quote='"', escape='"', columns={cols})
""").fetchone()
except duckdb.Error as err:
    print(type(err).__name__ + ": " + str(err).splitlines()[0])
    raise SystemExit(1) from None
print(f"duckdb={duckdb.__version__} rows_active_exterior={result} elapsed_s={time.monotonic()-start:.3f} rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}")
PY
```

```text
duckdb=1.4.4 rows_active_exterior=(4753435, 2040104, 10783) elapsed_s=6.743 rss_kib=221352
exit=0
```

A tupla confirma os três contadores do probe independente; os tempos são de leitura, não do pipeline de ponta a ponta.

### Transcodificação de entrada — VERIFICADO

Com leitura nativa `encoding='latin-1'`, o mesmo scan parou em outro arquivo:

```text
Estabelecimentos8.zip InvalidInputException: Invalid Input Error: File is not latin-1 encoded
exit=1
```

O leitor Python do primeiro checkpoint leu o ZIP inteiro, confirmou CRC e 30 campos nas 4.753.435 linhas. A transcodificação ISO-8859-1 → UTF-8 antes de DuckDB preservou a contagem e não pulou linhas:

```bash
set -o pipefail
unzip -p .local/receita/raw/2026-11/Estabelecimentos8.zip | iconv -f ISO-8859-1 -t UTF-8 | uv run --no-project --offline --python 3.12 --with duckdb==1.4.4 python /dev/fd/3 3<<'PY'
import duckdb, resource, time
start = time.monotonic()
db = duckdb.connect()
db.execute('SET threads=2')
cols = '{' + ','.join(f"'c{i}':'VARCHAR'" for i in range(30)) + '}'
try:
    result = db.execute(f"""
SELECT count(*), count(*) FILTER (WHERE c5='02'), count(*) FILTER (WHERE c19='EX')
FROM read_csv('/dev/stdin', delim=';', header=false, auto_detect=false, encoding='utf-8', quote='"', escape='"', columns={cols})
""").fetchone()
except duckdb.Error as err:
    print(type(err).__name__ + ": " + str(err).splitlines()[0])
    raise SystemExit(1) from None
print(f"duckdb={duckdb.__version__} rows_active_exterior={result} elapsed_s={time.monotonic()-start:.3f} rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}")
PY
```

```text
duckdb=1.4.4 rows_active_exterior=(4753435, 2251827, 7716) elapsed_s=7.076 rss_kib=223304
exit=0
```

## Todas as empresas da competência — VERIFICADO na leitura de origem

O scan de conferência já passou por todos os dez ZIPs `Empresas[0-9]` com o mesmo leitor estrito. O log local fica em `.local/receita/logs/baseline-2026-11-v2.log`.

```text
$ awk '/^Empresas[0-9].zip rows=/ {sub(/^rows=/,"",$2);n++;s+=$2} END{print "company_zips="n,"companies="s}' .local/receita/logs/baseline-2026-11-v2.log
company_zips=10 companies=71068586
exit=0
```

## Leitura completa da competência — VERIFICADO, raw

Scan independente na ordem registrada: `unzip -p` íntegro, `iconv -f ISO-8859-1 -t UTF-8`, DuckDB 1.4.4 com colunas explícitas. Os 226,791 s incluem espera pela promoção do último ZIP; não são tempo de transformação. RSS é do leitor DuckDB no desktop. Os tempos por ZIP excluem a espera.

```bash
uv run --no-project --offline --python 3.12 --with duckdb==1.4.4 python - .local/receita/raw/2026-11 <<'PY'
import duckdb, resource, subprocess, sys, time
from pathlib import Path
root = Path(sys.argv[1]); started = time.monotonic()
refs = ['Cnaes.zip', 'Municipios.zip', 'Naturezas.zip']
expected = [(f'{prefix}{i}.zip', width) for prefix, width in [('Empresas', 7), ('Estabelecimentos', 30)] for i in range(10)] + [(r, 2) for r in refs]
expected.sort(key=lambda item: item[0] == 'Estabelecimentos0.zip')
db = duckdb.connect()

db.execute('SET threads=2')
stats = []
for filename, width in expected:
    path = root / filename
    if filename == 'Estabelecimentos0.zip':
        deadline = time.monotonic() + 300
        while not path.is_file() and time.monotonic() < deadline:
            time.sleep(3)  # aguarda promoção atômica do download local, não o Airflow
    if not path.is_file():
        print(f'{filename} PENDENTE', flush=True)
        continue
    before = time.monotonic()
    with subprocess.Popen(['unzip', '-p', str(path)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as unzip:
        assert unzip.stdout is not None
        with subprocess.Popen(['iconv', '-f', 'ISO-8859-1', '-t', 'UTF-8'], stdin=unzip.stdout, stdout=subprocess.PIPE) as iconv:
            unzip.stdout.close()
            assert iconv.stdout is not None
            cols = '{' + ','.join(f"'c{i}':'VARCHAR'" for i in range(width)) + '}'
            check = "count(*) FILTER (WHERE c5='02'), count(*) FILTER (WHERE c19='EX')" if width == 30 else '0, 0'
            try:
                row = db.execute(f"""
                    SELECT count(*), {check} FROM read_csv('/proc/self/fd/{iconv.stdout.fileno()}',
                    delim=';', header=false, auto_detect=false, encoding='utf-8', quote='"', escape='"', columns={cols})
                """).fetchone()
            except duckdb.Error as err:
                print(f'{filename} {type(err).__name__}: {str(err).splitlines()[0]}', flush=True)
                sys.exit(1)
            if iconv.wait() != 0 or unzip.wait() != 0 or not row:
                raise RuntimeError(f'{filename}: unzip/count falhou')
    stats.append((width, *row))
    print(f'{filename} rows={row[0]} active={row[1]} exterior={row[2]} compressed_bytes={path.stat().st_size} elapsed_s={time.monotonic()-before:.3f}', flush=True)
print(f'files={len(stats)}/{len(expected)} companies={sum(s[1] for s in stats if s[0]==7)} establishments={sum(s[1] for s in stats if s[0]==30)} active={sum(s[2] for s in stats)} exterior={sum(s[3] for s in stats)} elapsed_s={time.monotonic()-started:.3f} peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}', flush=True)
sys.exit(0 if len(stats) == len(expected) else 3)
PY
```

```text
Empresas0.zip rows=30614846 active=0 exterior=0 compressed_bytes=580989288 elapsed_s=12.900
Empresas1.zip rows=4494860 active=0 exterior=0 compressed_bytes=77906042 elapsed_s=1.738
Empresas2.zip rows=4494860 active=0 exterior=0 compressed_bytes=79128361 elapsed_s=1.809
Empresas3.zip rows=4494860 active=0 exterior=0 compressed_bytes=85101965 elapsed_s=1.949
Empresas4.zip rows=4494860 active=0 exterior=0 compressed_bytes=90215342 elapsed_s=2.015
Empresas5.zip rows=4494860 active=0 exterior=0 compressed_bytes=97296322 elapsed_s=1.977
Empresas6.zip rows=4494860 active=0 exterior=0 compressed_bytes=94174592 elapsed_s=1.918
Empresas7.zip rows=4494860 active=0 exterior=0 compressed_bytes=98646283 elapsed_s=1.947
Empresas8.zip rows=4494860 active=0 exterior=0 compressed_bytes=98698336 elapsed_s=1.961
Empresas9.zip rows=4494860 active=0 exterior=0 compressed_bytes=94274393 elapsed_s=1.910
Estabelecimentos1.zip rows=4753435 active=1168139 exterior=14559 compressed_bytes=342021474 elapsed_s=6.831
Estabelecimentos2.zip rows=4753435 active=2040104 exterior=10783 compressed_bytes=336210956 elapsed_s=6.681
Estabelecimentos3.zip rows=4753435 active=1991024 exterior=8775 compressed_bytes=369176602 elapsed_s=7.144
Estabelecimentos4.zip rows=4753435 active=1483368 exterior=14511 compressed_bytes=340015213 elapsed_s=6.832
Estabelecimentos5.zip rows=4753435 active=2108136 exterior=8211 compressed_bytes=337828592 elapsed_s=6.740
Estabelecimentos6.zip rows=4753435 active=1709534 exterior=11273 compressed_bytes=368035905 elapsed_s=7.180
Estabelecimentos7.zip rows=4753435 active=1698315 exterior=14302 compressed_bytes=337438307 elapsed_s=6.944
Estabelecimentos8.zip rows=4753435 active=2251827 exterior=7716 compressed_bytes=351173799 elapsed_s=7.030
Estabelecimentos9.zip rows=4753435 active=1448402 exterior=12200 compressed_bytes=357878259 elapsed_s=7.090
Cnaes.zip rows=1359 active=0 exterior=0 compressed_bytes=22078 elapsed_s=0.002
Municipios.zip rows=5572 active=0 exterior=0 compressed_bytes=43443 elapsed_s=0.003
Naturezas.zip rows=92 active=0 exterior=0 compressed_bytes=1585 elapsed_s=0.001
Estabelecimentos0.zip rows=31592502 active=12755529 exterior=71587 compressed_bytes=2321438760 elapsed_s=47.176
files=23/23 companies=71068586 establishments=74373417 active=28654378 exterior=173917 elapsed_s=226.791 peak_rss_kib=225984
exit=0
6857715897	.local/receita/raw/2026-11
```

## Testes da biblioteca — VERIFICADO, sem DAG CNPJ

```bash
uv run --locked pytest -q
printf 'pytest_exit=%d\n' "$?"
uv run --locked ruff check .
printf 'ruff_exit=%d\n' "$?"
uv run --locked ruff format --check .
printf 'ruff_format_exit=%d\n' "$?"
uv run --locked ty check src tests
printf 'ty_pipeline_exit=%d\n' "$?"
uv lock --check
printf 'lock_exit=%d\n' "$?"
```

```text
.........                                                                [100%]
9 passed in 0.42s
pytest_exit=0
All checks passed!
ruff_exit=0
19 files already formatted
ruff_format_exit=0
All checks passed!
ty_pipeline_exit=0
Resolved 10 packages in 0.57ms
lock_exit=0
```

## Download WebDAV pela CLI — VERIFICADO com referência real

```text
$ uv run --locked cnpj-intel --root .local/receita/webdav-smoke --month 2026-11 silver --file Naturezas.zip
Naturezas.zip: rows=92 seconds=0.429 bytes=2682
1585 .local/receita/webdav-smoke/raw/2026-11/Naturezas.zip
exit=0
```

O comando executou o download e gravou silver em um diretório inicialmente sem cache, separado do mês integral.

## Primeira materialização real — silver VERIFICADO; gold abortou sem publicar

No desktop, limite de cgroup de 12 GiB, sem swap para o processo. Silver executou a CLI por ZIP antes de chamar gold. O limite de 2 GB do DuckDB não é o pico de memória do cgroup (inclui cache de páginas e processos do serviço).

```text
33 matches in 1 files:

begin=2026-12-02T22:52:10-03:00
Cnaes.zip: rows=1359 seconds=0.014 bytes=37147
Empresas0.zip: rows=30614846 seconds=23.47 bytes=152851690
Empresas1.zip: rows=4494860 seconds=3.254 bytes=23264009
Empresas2.zip: rows=4494860 seconds=3.492 bytes=23001978
Empresas3.zip: rows=4494860 seconds=3.504 bytes=22611831
Empresas4.zip: rows=4494860 seconds=3.642 bytes=22334197
Empresas5.zip: rows=4494860 seconds=3.77 bytes=22344181
Empresas6.zip: rows=4494860 seconds=3.642 bytes=22182620
Empresas7.zip: rows=4494860 seconds=3.608 bytes=22308116
Empresas8.zip: rows=4494860 seconds=3.646 bytes=22166568
Empresas9.zip: rows=4494860 seconds=3.65 bytes=21967697
Estabelecimentos0.zip: rows=31592502 seconds=82.361 bytes=367896247
Estabelecimentos1.zip: rows=4753435 seconds=12.323 bytes=57851824
Estabelecimentos2.zip: rows=4753435 seconds=11.885 bytes=56230522
Estabelecimentos3.zip: rows=4753435 seconds=12.381 bytes=53552509
Estabelecimentos4.zip: rows=4753435 seconds=12.564 bytes=57594552
Estabelecimentos5.zip: rows=4753435 seconds=12.182 bytes=55016473
Estabelecimentos6.zip: rows=4753435 seconds=12.488 bytes=54871642
Estabelecimentos7.zip: rows=4753435 seconds=11.94 bytes=57490661
Estabelecimentos8.zip: rows=4753435 seconds=12.496 bytes=53568859
Estabelecimentos9.zip: rows=4753435 seconds=12.513 bytes=56522592
Municipios.zip: rows=5572 seconds=0.021 bytes=78929
Naturezas.zip: rows=92 seconds=0.013 bytes=2682
ValueError: Gold join changed row count: 74373468 rows from 74373417 establis...
  +8 more in .local/receita/logs/pipeline-2026-11-v3.log [see remaining: tail -n +26 ~/.local/share/rtk/tee/1796263256_grep_0_i_0db2fc.log]
```

Na saída de silver: 23 arquivos, 71.068.586 registros de empresas, 74.373.417 de estabelecimentos, 7.023 referências. Soma do tempo logado por arquivo: 248,859 s; 1.225.747.526 bytes de Parquet. O guard de cardinalidade evitou publicar o gold incorreto.

### Diagnóstico — VERIFICADO

```bash
uv run --locked python - <<'PY'
from pathlib import Path
from cnpj_intel.pipeline import connect
root = Path('.local/receita')
with connect(root) as db:
    for name in ('Cnaes','Municipios','Naturezas'):
        data = f"read_parquet('.local/receita/silver/2026-11/{name}.parquet')"
        print(name, db.execute(f'SELECT count(*), count(DISTINCT codigo), count(DISTINCT (codigo, descricao)) FROM {data}').fetchone(), flush=True)
    print('company stats: duplicate keys, rows on those keys, keys with conflicting attributes', flush=True)
    print(db.execute("""
      SELECT count(*), sum(n), count(*) FILTER (WHERE minp IS DISTINCT FROM maxp OR minn IS DISTINCT FROM maxn)
      FROM (
        SELECT count(*) n, min(porte_empresa_codigo) minp, max(porte_empresa_codigo) maxp,
               min(natureza_juridica_codigo) minn, max(natureza_juridica_codigo) maxn
        FROM read_parquet('.local/receita/silver/2026-11/Empresas?.parquet')
        GROUP BY cnpj_basico HAVING count(*)>1
      )
    """).fetchone(), flush=True)
PY
```

```text
Cnaes (1359, 1359, 1359)
Municipios (5572, 5572, 5572)
Naturezas (92, 92, 92)
company stats: duplicate keys, rows on those keys, keys with conflicting attributes
(1, 2, 1)
exit=0
```

```bash
uv run --locked python - <<'PY'
from pathlib import Path
from cnpj_intel.pipeline import connect
with connect(Path('.local/receita')) as db:
    print(db.execute("""
      WITH duplicate_company AS (
        SELECT cnpj_basico, count(*) AS copies,
               min(porte_empresa_codigo) <> max(porte_empresa_codigo) AS ambiguous_size,
               min(natureza_juridica_codigo) <> max(natureza_juridica_codigo) AS ambiguous_nature
        FROM read_parquet('.local/receita/silver/2026-11/Empresas?.parquet')
        GROUP BY cnpj_basico HAVING count(*)>1
      )
      SELECT count(*) AS establishments_on_duplicate_company,
             sum(copies-1) AS extra_gold_rows,
             count(*) FILTER (WHERE ambiguous_size) AS ambiguous_size_rows,
             count(*) FILTER (WHERE ambiguous_nature) AS ambiguous_nature_rows
      FROM read_parquet('.local/receita/silver/2026-11/Estabelecimentos?.parquet')
      JOIN duplicate_company USING (cnpj_basico)
    """).fetchone())
PY
```

```text
(51, 51, 0, 51)
exit=0
```

Uma chave de empresa ocorre duas vezes, com natureza jurídica divergente. Seus 51 estabelecimentos explicam exatamente as 51 linhas excedentes. As três tabelas de referência têm chaves únicas. Nenhuma chave individual foi impressa.

## Novembro de 2026, raw → silver → gold → mart — VERIFICADO no desktop

Reaproveitamos a silver dos 23 ZIPs após corrigir somente o join do gold. A correção não inventa a natureza: preserva atributos concordantes e registra os 51 estabelecimentos afetados com `empresa_conflito=true` e a natureza ambígua nula. O guard continuou ativo.

Trecho completo do log de recuperação; os comandos rodaram no mesmo cgroup de 12 GiB sem swap. O pico em bytes é do **cgroup no desktop**, não de um pod. Tamanhos são de arquivos/diretórios ao terminar; não incluem o máximo transitório de spill.

```text
begin=2026-12-02T23:02:04-03:00
$ uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline gold
gold: file=.local/receita/gold/month=2026-11/establishments.parquet rows=74373417 seconds=208.24 unmatched=0 conflicts=51
$ uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline mart
mart: file=.local/receita/mart/month=2026-11/establishments.parquet rows=551947 seconds=26.203
finished=2026-12-02T23:05:58-03:00
exit=0
6857715897	.local/receita/raw
22924678773	.local/receita/extracted
1225747526	.local/receita/silver
1313773498	.local/receita/gold
3836156	.local/receita/mart
cgroup_peak_bytes=9074499584
oom 0
oom_kill 0
```

Para reproduzir sem o wrapper da medição, com o cache populado:

```bash
uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline silver
uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline gold
uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline mart
```

Validação independente do Parquet: reconcilia raw, silver, gold e a soma das métricas aditivas do mart, além de demonstrar cortes geográficos, de CNAE e de perfil. A idade usa a abertura do estabelecimento no fim da competência. Não se soma a métrica de empresas distintas entre grupos.

```bash
uv run --locked python - <<'PY'
from pathlib import Path
import duckdb

root = Path('.local/receita')
month = '2026-11'
with duckdb.connect() as db:
    db.execute('SET threads=2')
    def parquet(layer, glob):
        folder = month if layer == 'silver' else f'month={month}'
        return f"read_parquet('{root / layer / folder / glob}', hive_partitioning=false)"
    companies = parquet('silver', 'Empresas?.parquet')
    establishments = parquet('silver', 'Estabelecimentos?.parquet')
    gold = parquet('gold', 'establishments.parquet')
    mart = parquet('mart', 'establishments.parquet')
    def show(label, query):
        result = db.execute(query).fetchall()
        print(label, result)
        return result
    company, = show('silver companies', f'SELECT count(*) FROM {companies}')
    establishment, = show('silver establishments', f'SELECT count(*) FROM {establishments}')
    show('silver schema', f"SELECT typeof(cnpj_basico), typeof(data_inicio_atividade) FROM {establishments} LIMIT 1")
    gold_row, = show('gold rows, active, exterior, unmatched company, no CNAE label, no nature label, conflict', f"""
        SELECT count(*), count(*) FILTER (WHERE situacao_cadastral='02'), count(*) FILTER (WHERE uf='EX'),
               count(*) FILTER (WHERE NOT empresa_vinculada), count(*) FILTER (WHERE cnae_descricao IS NULL),
               count(*) FILTER (WHERE natureza_juridica_descricao IS NULL), count(*) FILTER (WHERE empresa_conflito)
        FROM {gold}
    """)
    totals, = show('mart groups, establishments, active, exterior, physical month type', f"""
        SELECT count(*), sum(estabelecimentos), sum(ativos),
               sum(estabelecimentos) FILTER (WHERE regiao='Exterior'), typeof(min(month))
        FROM {mart}
    """)
    assert company == (71_068_586,)
    assert establishment == (74_373_417,)
    assert gold_row[:3] == (74_373_417, 28_654_378, 173_917)
    assert gold_row[-1] == 51
    assert totals[1:] == (74_373_417, 28_654_378, 173_917, 'VARCHAR')
    show('mart region', f'SELECT regiao, sum(ativos) AS ativos FROM {mart} GROUP BY ALL ORDER BY ativos DESC')
    show('mart top UF', f'SELECT uf, sum(ativos) AS ativos FROM {mart} GROUP BY ALL ORDER BY ativos DESC LIMIT 3')
    show('mart top primary CNAE', f'SELECT cnae_fiscal_principal, sum(ativos) AS ativos FROM {mart} GROUP BY ALL ORDER BY ativos DESC LIMIT 3')
    show('mart profile', f'''SELECT porte_empresa_codigo, idade_bucket, natureza_juridica_codigo,
                                   identificador_matriz_filial, sum(ativos) AS ativos
                            FROM {mart} GROUP BY ALL ORDER BY ativos DESC LIMIT 3''')
PY
```

```text
silver companies [(71068586,)]
silver establishments [(74373417,)]
silver schema [('VARCHAR', 'DATE')]
gold rows, active, exterior, unmatched company, no CNAE label, no nature label, conflict [(74373417, 28654378, 173917, 0, 0, 51, 51)]
mart groups, establishments, active, exterior, physical month type [(551947, 74373417, 28654378, 173917, 'VARCHAR')]
mart region [('Sudeste', 14771860), ('Sul', 5381204), ('Nordeste', 4539747), ('Centro-Oeste', 2533837), ('Norte', 1346627), ('Exterior', 81103)]
mart top UF [('SP', 8832151), ('MG', 2974449), ('RJ', 2339292)]
mart top primary CNAE [('4781400', 1020178), ('9602501', 954042), ('7319002', 848318)]
mart profile [('01', '1-4 anos', '2135', '1', 6971313), ('01', '5+ anos', '2135', '1', 6101739), ('01', '<1 ano', '2135', '1', 3627806)]
exit=0
```

### Regressões após a correção do join — VERIFICADO

```text
$ uv run --locked pytest -q
...........                                                              [100%]
11 passed in 0.51s
$ uv run --locked ruff check .
All checks passed!
$ uv run --locked ty check src tests
All checks passed!
$ uv run --locked ruff format --check .
21 files already formatted
$ uv lock --check
Resolved 10 packages in 3ms
exit=0 (todos; executados sob set -e, ou status explícito)
```

**NÃO VERIFICADO nesta etapa:** DAG CNPJ do kind e pico por pod. A execução acima não usou Airflow. Tampouco houve um segundo processamento integral do mês; a regressão de idempotência usou a fixture local.



