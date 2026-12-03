# Errata de escala-3.4.0.md

Correções factuais sobre o artefato `EVIDENCE/escala-3.4.0.md` (sha256 `47a07e25…d8e509`, aceito em `stage_01a23981-6a6e-766b-a517-f3f7550f414b`). O artefato aceito não foi reescrito; esta errata é a leitura correta dos números.

## 1. Dois relógios diferentes nas tabelas de tempo

A tabela por task usou `pod.status.startTime → container.finishedAt`; o bloco "silver distribution" usou `terminated.startedAt → terminated.finishedAt`. Por isso `min=6 s / soma=291 s` e `min=5 s / soma=278 s` medem a mesma coisa com margens distintas: a primeira inclui a criação do contêiner, a segunda não. Nenhum dos dois é o tempo de parede da silver, que roda com `max_active_tasks=4`.

## 2. Disco: o pico foi 40,5 GB, não 32 GB

A série amostrada (`du -sb` a cada ~5 s) mostra:

```text
$ sort -k2 -n .local/airflow/cnpj-git-full-20261203031320/full-disk.tsv | tail -1
1796268092	40476022151
$ head -1 (início, só raw)
1796267603	6857715897
$ du -sb /opt/course/cnpj-data/full (estado final)
32325325420	/opt/course/cnpj-data/full
$ du -sb /opt/course/cnpj-data/full/tmp (depois do run)
0	/opt/course/cnpj-data/full/tmp
```

O pico de **40.476.022.151 B (40,5 GB)** ocorreu durante o gold: é o spill do DuckDB em `full/tmp` (`SET temp_directory`), apagado ao fechar a conexão. Além disso, o `du -sb` do diretório inclui o próprio spill enquanto ele existe. Dimensionar disco por "32 GB por mês" subestima o pior caso em ~8 GB; a conta honesta é **até ~40,5 GB de pico** e ~32,3 GB em repouso, para um mês.

## 3. O bloco `failures` do log é artefato de snapshot

A seleção automática marcou o pod do mart como `Running` com `exit=0`/`reason=Completed` no instante em que o run virou `success`; o campo se chama `failures` por construção do filtro (`phase != Succeeded`), não porque houve falha. A prova de sucesso está separada: `state=success`, 25 pods `Succeeded` e o resultado do mart `rows=551947`.

## 4. "Idempotente em conteúdo" era forte demais

A comparação é **paridade entre duas pilhas** (desktop: Python 3.12, DuckDB 1.4.4; pods: Python 3.13.18, DuckDB 2.0.0) sobre a mesma entrada, não uma repetição no kind para provar idempotência. O que está provado: os dois ambientes produzem `74.373.417`, `unmatched=0`, `conflicts=51` e `551.947`. Repetir o mês completo no kind para medir idempotência e variância de tempo continua **NÃO VERIFICADO**.

## 5. A silver é serial, não 4 a 4

`max_active_tasks=4` limita o DAG, mas `build_silver` tem `max_active_tis_per_dag=1` no decorator: as 23 instâncias rodam uma por vez. A soma de 291 s **é** o tempo de parede da silver, e o pico simultâneo medido foi 2 pods no mês completo (gold sobrepondo o último silver). O texto aceito diz que a soma não é o tempo de parede; está errado por isso, não por arredondamento. Na demo de 8 pods o pico simultâneo foi **1**.

```text
$ kubectl -n airflow get pods -l run_id=cnpj-git-demo-20261203025231 -o json | concurrency
max_simultaneous_pods= 1 at 2026-12-03T02:52:37+00:00
$ (mês completo, pods.json) max_simultaneous_pods= 2
```
