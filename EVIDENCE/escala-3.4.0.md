# Escala: mês completo no kind — VERIFICADO

> Nota: caminhos absolutos da máquina foram abreviados como `<repo>`/`<repo-antigo>`/`~`, e nomes de unidade do systemd perderam o prefixo do curso; o conteúdo das saídas foi preservado.

Run `cnpj-git-full-20261203031320` no Airflow 3.4.0, DAG `cnpj_market` com `mode=full`, sobre os 23 ZIPs reais de `2026-11` copiados para `/opt/course/cnpj-data/full/raw` no worker. Nenhuma amostragem ou recorte: 10 `Empresas`, 10 `Estabelecimentos`, 3 referências.

```text
run=cnpj-git-full-20261203031320 datadir=<repo-antigo>/.local/airflow/cnpj-git-full-20261203031320
$ airflow dags trigger cnpj_market --run-id cnpj-git-full-20261203031320 --conf {"month":"2026-11","mode":"full"}
[{"dag_id":"cnpj_market","run_id":"cnpj-git-full-20261203031320","state":"queued"}]
$ airflow dags list-runs cnpj_market -o json (selected)
cnpj-git-full-20261203031320 state=success wall_s=589
$ kubectl get pods -n airflow -l dag_id=cnpj_market,run_id=cnpj-git-full-20261203031320,kubernetes_executor=True -o json
{"count":26,"phase_counts":[{"phase":"Running","count":1},{"phase":"Succeeded","count":25}],"failures":[{"name":"cnpj-market-build-mart-41mpw5zm","phase":"Running","task":"build_mart","map":null,"node":"cnpj-intel-5861-worker","exit":0,"reason":"Completed"}]}
$ kubectl -n airflow logs cnpj-market-build-gold-22sm7ofv -c base (result)
Done. Returned value was: {'file': '/cnpj-data/full/gold/month=2026-11/establishments.parquet', 'rows': 74373417, 'unmatched': 0, 'conflicts': 51, 'seconds': 236.888, 'bytes': 1305815707}
$ kubectl -n airflow logs cnpj-market-build-mart-41mpw5zm -c base (result)
Done. Returned value was: {'file': '/cnpj-data/full/mart/month=2026-11/establishments.parquet', 'rows': 551947, 'seconds': 27.568, 'bytes': 3757742}
```

## Tempo por task, lido do status dos pods

$ per-task wall time from pod status (startTime → container finishedAt)
source_archives  instances= 1 min=   7.0s max=   7.0s total=    7.0s
build_silver     instances=23 min=   6.0s max=  54.0s total=  291.0s
build_gold       instances= 1 min= 244.0s max= 244.0s total=  244.0s
build_mart       instances= 1 min=  35.0s max=  35.0s total=   35.0s
observed pod span=585.0s

$ silver distribution
n= 23 min= 5.0 median= 9.0 max= 54.0 sum= 278.0

**Total:** `wall_s=589` do disparo ao estado `success`; o intervalo observado entre o primeiro e o último pod foi de 585 s. A silver roda com `max_active_tasks=4`, então a soma de 291 s não é o tempo de parede dela.

## Memória por pod

Amostragem a cada ~0,8 s de `memory.peak` e `memory.events` de cada cgroup de pod no worker:

```text
cnpj-market-build-silver-vz7wtbwu           2940.5 MiB oom_kill=0
cnpj-market-build-silver-xp2462gh           3009.8 MiB oom_kill=0
cnpj-market-build-gold-22sm7ofv             4096.0 MiB oom_kill=0
cnpj-market-build-mart-41mpw5zm             4096.0 MiB oom_kill=0
pods sampled=26 samples=619
0
```

Os quatro maiores são o teto. `memory.peak` inclui page cache dos Parquets lidos e escritos, então o número de gold e mart está **grampeado no limite de 4 GiB** do pod; não é RSS. Não houve `oom_kill` em nenhum dos 26 pods. Dentro do pod, o DuckDB tem `SET memory_limit='2GB'` e `threads=2`, com spill em `<root>/tmp`. Os valores de silver variam de 326 MiB a 3,0 GiB pelo mesmo motivo (cache), não por volume de dados.

## Disco

```text
$ docker exec cnpj-intel-5861-worker sh -c 'du -sb .../full/<dir>'
6857715897	/opt/course/cnpj-data/full/raw
22924678773	/opt/course/cnpj-data/full/extracted
1233357301	/opt/course/cnpj-data/full/silver
1305815707	/opt/course/cnpj-data/full/gold
3757742	/opt/course/cnpj-data/full/mart
32325325420	/opt/course/cnpj-data/full
```

O maior consumidor é `extracted/` com 22,9 GB de CSV cru, **mantido** depois do processamento; o pipeline não apaga a extração. Um mês ocupa ~32 GB no hostPath do worker. `silver` 1,2 GB, `gold` 1,3 GB e `mart` 3,6 MB.

## Paridade com o desktop

Gold e mart produziram exatamente os mesmos números do mês integral no desktop, agora vindos de pods com Python 3.13.18 e DuckDB 2.0.0 (o desktop usou 3.12 e 1.4.4): `rows=74373417 unmatched=0 conflicts=51` e `rows=551947`. Repetir o mês com a mesma entrada é idempotente em conteúdo; o número permanece igual.

## Limites desta prova

- Uma única repetição no kind; não há segunda execução do mês completo para medir variância de tempo.
- `memory.peak` grampeado no limite não distingue cache de RSS; uma medição de `memory.stat anon` por pod não foi coletada.
- O mês ficou em `mode=full` no worker; não foi exercitada a execução de dois meses simultâneos nem a limpeza automática de `extracted/`.
- O run de demonstração de 30 s (`cnpj-git-demo-20261203025231`) continua sendo o material de gravação; este run é a prova de escala.
