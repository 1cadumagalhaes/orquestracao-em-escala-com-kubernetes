# Decisões do laboratório (CNPJ Intel)

> Nota: caminhos absolutos da máquina foram abreviados como `<repo>`/`<repo-antigo>`/`~`, e nomes de unidade do systemd perderam o prefixo do curso; o conteúdo das saídas foi preservado.

## 03/12/2026, 02:34 — Airflow 3.4.0, por decisão de Cadu

Alvo único `linux/amd64`. O chart oficial `apache-airflow/airflow` **1.22.0** declara `appVersion: 3.2.2` e não embarca 3.4.0. **Combinação não suportada oficialmente, testada por nós no kind:** lint/render com `airflowVersion` explícito, cold boot, migração, GitDagBundle e DAG CNPJ do recorte real. A migração e o Job de usuário precisaram de dois reinícios iniciais, mas completaram; ver [airflow-3.4.0.md](airflow-3.4.0.md). Fixar `airflowVersion: "3.4.0"` para as ramificações do chart, `defaultAirflowRepository: apache/airflow`, `defaultAirflowTag: "3.4.0"`; limpar `defaultAirflowDigest` e `images.airflow.digest` para não herdar o digest 3.1.8. Pin do Dockerfile de dependências: digest oficial amd64 `sha256:6a4c781c1cc722250139fa804ccbec0b898d66e9070d432f9ae22dacae6d94d4`. Imagem própria por `kind load docker-image`, sem registry, com `Never`.

### Pré-flight — VERIFICADO

```text
$ helm version
version.BuildInfo{Version:"v4.3.0", GitCommit:"bec5b06ed841fe5269972d864d5177944fd5970f", GitTreeState:"", GoVersion:"go1.27.1-X:nodwarf5", KubeClientVersion:"v1.37"}

$ helm show chart apache-airflow/airflow --version 1.22.0 (official host)
apiVersion: v2
appVersion: 3.2.2
name: airflow
version: 1.22.0
{"digest":"sha256:6a4c781c1cc722250139fa804ccbec0b898d66e9070d432f9ae22dacae6d94d4","platform":{"architecture":"amd64","os":"linux"}}
```

```text
$ docker run --rm --platform linux/amd64 --network none --entrypoint /bin/bash apache/airflow:3.4.0@sha256:6a4c781c1cc722250139fa804ccbec0b898d66e9070d432f9ae22dacae6d94d4 -ec 'python -V; PYTHONWARNINGS=ignore AIRFLOW__LOGGING__LOGGING_LEVEL=ERROR airflow version'
Digest: sha256:6a4c781c1cc722250139fa804ccbec0b898d66e9070d432f9ae22dacae6d94d4
Python 3.13.18
3.4.0
exit=0
```

```text
$ curl -fsS (Airflow 3.4.0 constraints-3.13) | grep selected dependencies
GitPython==3.2.1
apache-airflow-providers-cncf-kubernetes==10.25.0
apache-airflow-providers-git==1.0.1
duckdb==2.0.0
httpx==0.28.1
exit=0

$ helm lint .local/airflow/chart-1.22/airflow-1.22.0.tgz (override 3.4.0)
==> Linting .local/airflow/chart-1.22/airflow-1.22.0.tgz

1 chart(s) linted, 0 chart(s) failed
$ helm template ... | grep -n image: | head -12
268:          image: apache/airflow:3.4.0
850:          image: apache/airflow:3.4.0
905:          image: apache/airflow:3.4.0
1080:          image: apache/airflow:3.4.0
1135:          image: apache/airflow:3.4.0
1210:          image: apache/airflow:3.4.0
1321:          image: apache/airflow:3.4.0
1378:          image: apache/airflow:3.4.0
1475:          image: apache/airflow:3.4.0
1560:          image: quay.io/prometheus/statsd-exporter:v0.30.0
1661:          image: docker.io/bitnamilegacy/postgresql@sha256:8a7826fa70627ffd2d90d60356be4e8978b051934aaf3e685bf363d550cec487
1846:          image: apache/airflow:3.4.0
exit=0
```

A imagem oficial usa Python **3.13.18**. O alvo do projeto passa a Python 3.13; o lock e o build precisam respeitar as constraints 3.4.0/3.13 (DuckDB **2.0.0**). Os tempos/contagens já medidos com DuckDB 1.4.4 continuam prova histórica do desktop, não medição de 2.0.0.

### KEDA (aula 4.2)

KubernetesExecutor cria pods de task e não oferece um Deployment de workers Airflow para o KEDA. A demonstração atual escala **o Deployment do laboratório `keda-signal-worker`**, não workers do Airflow. Ele consome uma fila PostgreSQL de trabalhos sobre os metadados dos ZIPs; não abre o conteúdo de cada ZIP. O scaler conta jobs `queued` + `running`. Não ativar `workers.celery.keda` em KubernetesExecutor.

```text
$ bash scripts/keda-smoke.sh  # seleção após Airflow 3.4.0
worker replicas: desired=0 actual=0 ready=0
worker replicas: desired=2 actual=2 ready=2
worker replicas: desired=0 actual=0 ready=0
KEDA PostgreSQL job smoke passed: 2 real input-size validation records; distinct consumers; 0 -> 2 -> 0 ready workers.
```

Logs dos dois jobs `done` e os contornos de senha e estabilização estão em [keda.md](keda.md).

### Pendências

Cold boot, migração e HTTP 200: [airflow-3.4.0.md](airflow-3.4.0.md). `GitDagBundle` e DAG CNPJ do recorte real: [airflow-cnpj.md](airflow-cnpj.md). O primeiro commit `db64aff` é histórico (3.1.8); o segundo, `bd0657b`, é a fonte 3.4.0 usada pelos pods. A métrica do mart, o painel e o alerta em arquivo foram verificados separadamente em [observabilidade.md](observabilidade.md).

## Referência de engenharia — VERIFICADO (somente leitura)

`$ /usr/bin/ls -la /home/cadu/Work/retize/retize-dags | grep -E ' (Dockerfile|Makefile|airflow|dag_definitions|dags|deploy|pyproject\.toml|tests|uv\.lock|\.github|\.python-version)$'` (apenas as entradas consultadas, sem arquivos locais privados):

```text
drwxrwxrwx  1 cadu cadu      94 23 abr  2026 airflow
drwxrwxrwx  1 cadu cadu     134 10 ago 22:05 dag_definitions
drwxrwxrwx  1 cadu cadu      68 19 ago 19:26 dags
drwxrwxrwx  1 cadu cadu     110 19 nov 12:21 deploy
-rw-r--r--  1 cadu cadu    2582  2 dez 18:25 Dockerfile
drwxr-xr-x  1 cadu cadu      18  1 out 19:55 .github
-rw-r--r--  1 cadu cadu    4469 19 nov 12:21 Makefile
-rw-r--r--  1 cadu cadu    3264  2 dez 18:25 pyproject.toml
-rw-r--r--  1 cadu cadu       5 11 mar  2026 .python-version
drwxr-xr-x  1 cadu cadu      52  2 dez 18:25 tests
-rw-r--r--  1 cadu cadu 1403765  2 dez 18:25 uv.lock
```

Leitura adicional: `deploy/values.yaml`, `.github/workflows/airflow-ci-cd.yml`; árvore parcial de arquivos rastreados (`git ls-files`, agregada por subdiretório):

```text
     17 dag_definitions/core
     55 dag_definitions/ingest
     35 dag_definitions/monitor
     21 dag_definitions/transform
      7 dags/development
     97 dags/generated
      3 tests/airflow_runtime
      5 tests/ingest
```

Entre `dags/` e `dag_definitions/`, `rg -il --glob '*.py' '<padrão>' … | wc -l`:

```text
@dag|from airflow.sdk import = 177
@task_group|TaskGroup\( = 60
dag_generator = 71
max_active_runs\s*= = 98
execution_timeout\s*= = 51
retry_exponential_backoff\s*= = 0
data_interval_start|logical_date = 14
MERGE INTO|ON CONFLICT|WRITE_TRUNCATE = 46
backfill = 14
```

`rg -n` dos comandos técnicos (trecho):

```text
.github/workflows/airflow-ci-cd.yml:92:        run: uv sync --locked --all-groups
.github/workflows/airflow-ci-cd.yml:95:        run: make ci
.github/workflows/airflow-ci-cd.yml:99:          uv run python -m pytest -o addopts='' -q
Dockerfile:1:ARG PYTHON_VERSION=3.13
Dockerfile:2:ARG AIRFLOW_VERSION=3.4.0
Dockerfile:10:FROM apache/airflow:slim-${AIRFLOW_VERSION}-python${PYTHON_VERSION}
Dockerfile:33:    uv export --frozen --no-dev --no-emit-project --no-hashes -o requirements.txt \
Dockerfile:34:    && uv pip install -r requirements.txt "apache-airflow==${AIRFLOW_VERSION}" \
Dockerfile:57:USER 50000
Makefile:85:	@uv run ruff check dags
Makefile:89:	@uv run python -m compileall -q airflow/plugins dag_definitions dags/generated
```

## Chart fixado — VERIFICADO (metadados upstream)

```text
$ helm show chart airflow --repo https://airflow.apache.org --version 1.20.0 | grep -E '^(appVersion|version|name|kubeVersion):'
appVersion: 3.1.8
name: airflow
version: 1.20.0
$ docker buildx imagetools inspect apache/airflow:3.1.8 | grep -E '^(Name:|MediaType:|Digest:| +Platform:)'
Name:      docker.io/apache/airflow:3.1.8
MediaType: application/vnd.oci.image.index.v1+json
Digest:    sha256:740da888bf8367e75e6db8c8cd62c4d7b4e6744cdf0e9b53bf4467458f8dadab
  Platform:    linux/amd64
  Platform:    unknown/unknown
  Platform:    linux/arm64
  Platform:    unknown/unknown
```

## O que entra no laboratório e o que fica fora

| Referência | Aplicação no curso | Simplificação |
|---|---|---|
| DAGs explícitas e geradas, TaskFlow, TaskGroup, concorrência e timeouts | `dags/synthetic_smoke.py`: DAG explícita, pequena e manual, sem I/O no import, concorrência limitada e uma tarefa determinística | Factory, geração e TaskGroup não ajudam num teste de um pod. Nenhum pipeline CNPJ é implementado nesta thread. |
| Imagem Apache Airflow com usuário não-root; lockfile `uv`, Ruff, compilação e testes no CI | `infra/airflow/values.yaml`: distribuição oficial compatível com a aula. Validação do DAG no runtime local, mais checagem estática. | Um Dockerfile, build/push, dependências de dados e CI próprios não são necessários para um DAG que usa apenas a SDK e a biblioteca padrão. A versão do Dockerfile da referência não substitui a versão fixada para a aula. |
| Configuração por seção, probes, recursos, execução Kubernetes e referências a Secrets | `infra/airflow/` e `scripts/airflow-up.sh`: chart oficial `1.20.0`, PostgreSQL local, executor único e API Server. | Sem executor misto, sincronização de Git remoto, IAM, integrações internas, políticas ou identificadores de cliente. O render do chart da aula é a fonte de verdade para as chaves. |
| Partições recalculáveis e reexecução | Mesmo insumo sintético em duas execuções da mesma DAG, comparando resultado. | Sem extração, watermark, partição persistida nem teste de freshness de um dataset inexistente; a skill exige esses controles quando o pipeline real entrar. |

**DAGs locais.** O Docker do desktop monta `dags/` como somente leitura nos dois nós kind, e o chart entrega o diretório à DAG processor e aos pods do executor. As edições locais ficam visíveis sem publicação ou imagem própria. `hostPath` depende do caminho existir, por isso o mesmo mount precisa estar nos dois nós; não é padrão para produção multinó, onde distribuir um bundle versionado ou usar armazenamento compartilhado evita depender do filesystem de cada nó.

**Divergências intencionais.** A referência usa factory/geração e a imagem Airflow 3.4.0. A prova local usa TaskFlow explícita, `refs_mode=synthetic`, zero retries (não há falha transitória a mascarar) e a imagem exigida pelo chart 1.20.0. Não foram copiadas dependências ou rotinas de deploy da referência. O suporte arm64 foi conferido nos índices, não em execução nativa.

**Uso na gravação.** `scripts/up.sh` chama `scripts/kind-up.sh`, que renderiza `infra/kind/kind-config.yaml` para `.local/kind/cluster.yaml` e executa `kind create cluster` com esse arquivo. O YAML com `__DAGS_PATH__` não é o arquivo a passar diretamente ao kind. O segundo comando é `scripts/down.sh`; ele apaga apenas o kind que possui os binds desta cópia e os arquivos de setup locais. Os blocos 4, 5–6 e Argo ficam em scripts separados para que o caminho de dois comandos da aula 3 não os instale implicitamente.

## Renomeação do repositório — 2026-12-03 00:42 BRT

- **Nome antigo:** `<repo-antigo>` (provisório, com o código do curso)
- **Nome novo:** `<repo>`
- **Motivo:** o diretório passa a usar o nome da classe, sem o número da disciplina.
- **Consequência:** o cluster kind foi apagado antes do `mv` e recriado depois, porque os nós guardam `extraMounts` com caminho absoluto para `dags/`. O `KUBECONFIG` continua em `.local/kind/kubeconfig`, agora dentro do novo caminho. O `.git` foi movido junto; não há remote, push ou tag.
- **Registro histórico:** os caminhos `<repo-antigo>` que aparecem dentro de `EVIDENCE/` são saídas literais de antes da renomeação e foram preservados; ver [RENOMEACAO.md](RENOMEACAO.md).
