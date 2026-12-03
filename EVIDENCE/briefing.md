# Etapa C — Números verificados para o briefing

Prova de **novembro de 2026, mês integral no desktop**, com DuckDB 1.4.4: [pipeline.md](pipeline.md). Os picos abaixo não são do kind. O [run CNPJ em Airflow 3.4.0](airflow-cnpj.md) usou o recorte real com 384 estabelecimentos e DuckDB 2.0.0.

| Etapa | Registros lidos → escritos | Parede | Pico observado |
|---|---|---:|---|
| Raw, scan estrito | 71.068.586 registros de empresas + 74.373.417 de estabelecimentos + 7.023 referências; 23 ZIPs, sem regravar linhas | 226,791 s (inclui espera pelo último ZIP) | 225.984 KiB RSS do leitor |
| Silver | Mesmos registros → 23 Parquets | 248,859 s (soma do tempo por ZIP; parede única não isolada) | Não isolado; 9.374.093.312 bytes no cgroup de silver + primeira tentativa de gold |
| Gold corrigido | 74.373.417 estabelecimentos + 71.068.586 registros de empresas + referências → **74.373.417 linhas** | 208,240 s | Não isolado; 9.074.499.584 bytes no cgroup compartilhado com mart |
| Mart | 74.373.417 linhas → 551.947 grupos, soma conservada em 74.373.417 estabelecimentos | 26,203 s | Mesmo cgroup compartilhado; sem pico separado |

**Causa:** uma chave de empresa aparecia duas vezes com natureza jurídica divergente. O join ingênuo produzia 74.373.468 linhas, 51 excedentes. O gold resolve a dimensão por chave, mantém os atributos concordantes e deixa a natureza ambígua nula. Os 51 estabelecimentos permanecem e têm conflito marcado; zero ficaram sem empresa.

```text
$ uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline gold
gold: file=.local/receita/gold/month=2026-11/establishments.parquet rows=74373417 seconds=208.24 unmatched=0 conflicts=51
$ uv run --locked cnpj-intel --root .local/receita --month 2026-11 --offline mart
mart: file=.local/receita/mart/month=2026-11/establishments.parquet rows=551947 seconds=26.203
exit=0
cgroup_peak_bytes=9074499584
oom_kill 0
```
