# Imagem e validação arquitetural — Airflow 3.4.0

## Uma imagem de task, sem Deployment de worker

KubernetesExecutor não tem Deployment de worker: o scheduler cria um pod por task instance. A renderização do chart confirma os papéis de núcleo no repositório oficial e o **único** Deployment de workers daemon é o do nosso laboratório KEDA, não do Airflow.

```text
$ kubectl -n airflow get deploy -o custom-columns=NAME:.metadata.name,CONTAINER:.spec.template.spec.containers[*].name,IMAGE:.spec.template.spec.containers[*].image
NAME                            CONTAINER                                 IMAGE
cnpj-intel-5861-scheduler       scheduler,scheduler-log-groomer           apache/airflow:3.4.0,apache/airflow:3.4.0
cnpj-intel-5861-dag-processor   dag-processor,dag-processor-log-groomer   apache/airflow:3.4.0,apache/airflow:3.4.0
cnpj-intel-5861-api-server      api-server                                apache/airflow:3.4.0

$ kubectl -n airflow get pods -l run_id=cnpj-git-full-20261203031320 -o custom-columns=TASK:.metadata.labels.task_id,IMAGE:.spec.containers[0].image,POLICY:.spec.containers[0].imagePullPolicy --no-headers | sort -u
build_gold        cnpj-intel-airflow:3.4.0   Never
build_mart        cnpj-intel-airflow:3.4.0   Never
build_silver      cnpj-intel-airflow:3.4.0   Never
source_archives   cnpj-intel-airflow:3.4.0   Never
```

Os papéis de núcleo usam a imagem oficial; os pods de task usam a nossa, com `Never` e a tag carregada pelo `kind load docker-image`.

## Construção com uv e lockfile

```text
$ cat Dockerfile
ARG AIRFLOW_BASE=apache/airflow:3.4.0@sha256:6a4c781c1cc722250139fa804ccbec0b898d66e9070d432f9ae22dacae6d94d4
FROM ${AIRFLOW_BASE}

USER root
WORKDIR /opt/cnpj-build
COPY pyproject.toml uv.lock ./
RUN python -m pip install --no-cache-dir uv==0.8.22 \
    && uv export --locked --no-dev --no-emit-project --output-file /tmp/requirements.txt \
    && python -m pip install --no-cache-dir \
      --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.13.txt \
      -r /tmp/requirements.txt \
    && python -m pip uninstall -y uv \
    && rm -rf /opt/cnpj-build /tmp/requirements.txt

USER airflow
WORKDIR /opt/airflow
```

```text
$ uv export --locked --no-dev --no-emit-project --no-hashes | grep -E '^(duckdb|pyarrow)='
duckdb==2.0.0

$ docker image inspect cnpj-intel-airflow:3.4.0 --format '{{.Os}}/{{.Architecture}} size={{.Size}}'
linux/amd64 size=3276792325

$ docker run --rm --network none --entrypoint python cnpj-intel-airflow:3.4.0@sha256:657ba5be… -c 'import sys, duckdb, pyarrow; ...'
python 3.13.18
duckdb 2.0.0
pyarrow 25.0.1

$ docker run --rm --network none --entrypoint sh cnpj-intel-airflow:3.4.0@sha256:657ba5be… -c 'command -v uv || echo "uv: absent"'
uv: absent
```

O `uv` entra só no build; a imagem final não o carrega. A instalação respeita o lock (`--locked`) e o constraints oficial do Airflow 3.4.0 para Python 3.13, portanto as dependências transitivas não sobem de versão sozinhas.

## Por que o núcleo não precisa da nossa imagem

O `dag-processor` (imagem oficial, sem `duckdb`) lê o bundle Git e cria as DAGs. Os imports de nível de módulo não tocam o pacote do pipeline; o `duckdb` só é importado dentro das funções de task, que rodam na imagem de task.

```text
$ ast scan of module-level imports (stdlib, airflow.sdk e kubernetes.client apenas)
cnpj_market.py: module-level imports=['__future__', 'airflow.sdk', 'datetime', 'kubernetes.client', 'pathlib'] pipeline_deps=[]
git_bundle_smoke.py: module-level imports=['__future__', 'airflow.sdk', 'datetime', 'importlib', 'pathlib', 'sys'] pipeline_deps=[]
synthetic_smoke.py: module-level imports=['airflow.sdk', 'datetime'] pipeline_deps=[]

$ kubectl -n airflow logs deploy/cnpj-intel-5861-dag-processor -c dag-processor | grep -E 'cnpj_market.py|Creating ORM DAG for cnpj_market'
cnpj-git  cnpj_market.py                                         0           0
2026-12-03T02:45:09.415719Z [info     ] Creating ORM DAG for cnpj_market [airflow.dag_processing.collection] loc=collection.py:104
cnpj-git  cnpj_market.py                                         1           0  1.37s            2026-12-03T02:45:09
```

A última linha é o resultado do parse: `1` arquivo, `0` erros, `1,37 s`. Se o núcleo precisasse da nossa imagem, esse parse falharia por `ModuleNotFoundError` no `kubernetes` ou no próprio `cnpj_intel`.

## Limites

- Só `linux/amd64`: não construí nem executei arm64. A base é um índice multi-arch validado em outra etapa; o Dockerfile herdaria a arquitetura do host.
- Não há imagem separada de scheduler/worker porque não há worker persistente neste executor. Criar uma seria configuração sem uso.
- A tag `3.4.0` da imagem é local ao kind; não há registry, push ou digest publicado.
