# Airflow 3.4.0 — cold boot e validação local

> Nota: caminhos absolutos da máquina foram abreviados como `<repo>`/`<repo-antigo>`/`~`, e nomes de unidade do systemd perderam o prefixo do curso; o conteúdo das saídas foi preservado.

## Origem Git e escopo

Segundo commit expressamente autorizado, sem publicar:

```text
$ git log --oneline -1
bd0657b Target Airflow 3.4.0 and bootstrap the native Git bundle
$ git rev-parse HEAD
bd0657b7e7d00344eadced8ba2c9329ec2417480
$ git rev-list --count HEAD; git remote -v; git tag --list
2
$ git status --porcelain
exit=0
```

## Chart 1.22.0 + Airflow 3.4.0 — render estático VERIFICADO

```text
$ helm version --short
v4.3.0+gbec5b06
$ helm lint .local/airflow/chart-1.22/airflow-1.22.0.tgz -f infra/airflow/values.yaml -f infra/airflow/git-bundle-values.yaml
==> Linting .local/airflow/chart-1.22/airflow-1.22.0.tgz

1 chart(s) linted, 0 chart(s) failed
$ helm template cnpj-intel-5861 .local/airflow/chart-1.22/airflow-1.22.0.tgz -n airflow -f infra/airflow/values.yaml -f infra/airflow/git-bundle-values.yaml --kube-version 1.37.0 | grep -n image: | head -10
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
$ grep legacy task env prefixes in active config
no_matches; exit=0
```

## Cold boot — VERIFICADO no kind do curso

Antes, `airflow version` no scheduler reportava 3.1.8, o checksum do kubeconfig global era `400f14557ff5c70cfd0ca7de39d00142321ee1ba144b6b5b52568cfedf3c3745` e os dados baixados somavam `zips=23 bytes=6857715897`. Nenhuma outra instalação/cluster foi alterada.

```text
$ scripts/down.sh && scripts/up.sh (tail of real output)
kubectl cluster-info --context kind-cnpj-intel-5861 --kubeconfig <repo-antigo>/.local/kind/kubeconfig

Thanks for using kind! 😊
Set kubectl context to "kind-cnpj-intel-5861"
node/cnpj-intel-5861-control-plane condition met
node/cnpj-intel-5861-worker condition met
NAME                            STATUS   ROLES           AGE   VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                       KERNEL-VERSION             CONTAINER-RUNTIME
cnpj-intel-5861-control-plane   Ready    control-plane   26s   v1.37.0   172.22.0.3    <none>        Debian GNU/Linux 13 (trixie)   7.3.6-zen1-2-zen (amd64)   containerd://2.3.4
cnpj-intel-5861-worker          Ready    <none>          12s   v1.37.0   172.22.0.2    <none>        Debian GNU/Linux 13 (trixie)   7.3.6-zen1-2-zen (amd64)   containerd://2.3.4
Cluster cnpj-intel-5861 is Ready (2 nodes); kubeconfig: <repo-antigo>/.local/kind/kubeconfig
Cloning into bare repository '<repo-antigo>/.local/dag-origin/repo.git.tmp.2733958'...
Seeded committed GitDagBundle origin bd0657b7e7d00344eadced8ba2c9329ec2417480 on both kind nodes.
Release "cnpj-intel-5861" does not exist. Installing it now.
NAME: cnpj-intel-5861
LAST DEPLOYED: Wed Dec  2 23:43:51 2026
NAMESPACE: airflow
STATUS: deployed
REVISION: 1
DESCRIPTION: Install complete
TEST SUITE: None
deployment "cnpj-intel-5861-api-server" successfully rolled out
Airflow ready: http://127.0.0.1:18080 (NodePort 30080).
finished=2026-12-02T23:45:15-03:00
exit=0
$ kubectl -n airflow get pods
NAME                                             READY   STATUS      RESTARTS      AGE
cnpj-intel-5861-api-server-6c6bb6d5c4-49sh2      1/1     Running     0             104s
cnpj-intel-5861-create-user-lk7cs                0/1     Completed   2 (59s ago)   103s
cnpj-intel-5861-dag-processor-6f47f8bdbd-jqwhx   2/2     Running     0             104s
cnpj-intel-5861-postgresql-0                     1/1     Running     0             103s
cnpj-intel-5861-run-airflow-migrations-b8vcp     0/1     Completed   2 (60s ago)   103s
cnpj-intel-5861-scheduler-7b8549584b-4mp5q       2/2     Running     0             104s
cnpj-intel-5861-statsd-6559877895-5r69k          1/1     Running     0             104s
cnpj-intel-5861-triggerer-0                      2/2     Running     0             103s
$ kubectl -n airflow get job cnpj-intel-5861-run-airflow-migrations
NAME                                     STATUS     COMPLETIONS   DURATION   AGE
cnpj-intel-5861-run-airflow-migrations   Complete   1/1           65s        105s
$ kubectl -n airflow logs job/cnpj-intel-5861-run-airflow-migrations (migration completion)
2026-12-03T02:44:54.031247Z [info     ] Running stamp_revision  -> b4f1a7d2c903 [alembic.runtime.migration] loc=migration.py:611
2026-12-03T02:44:54.105169Z [info     ] Running stamp_revision  -> 02ca36b0235b [alembic.runtime.migration] loc=migration.py:611
2026-12-03T02:44:54.155315Z [info     ] Database migration done!       [airflow.cli.commands.db_command] loc=db_command.py:152
$ kubectl -n airflow exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow version
3.4.0
$ kubectl -n airflow exec deploy/cnpj-intel-5861-api-server -c api-server -- airflow version
3.4.0
$ curl http://127.0.0.1:18080/
HTTP 200
$ sha256sum ~/.kube/config
400f14557ff5c70cfd0ca7de39d00142321ee1ba144b6b5b52568cfedf3c3745  /home/cadu/.kube/config
$ stored dataset (after)
zips=23 bytes=6857715897
exit=0
```

Os Jobs de criação de usuário e migração tiveram **dois reinícios** antes de completar. A última execução da migração terminou com `Database migration done!`; isso não é prova de uma primeira tentativa sem reinícios. O kind foi recriado com o bundle Git efetivo; não reutilizou metadados 3.1.8.

O provider Git da imagem base foi também inspecionado localmente, sem rede no contêiner:

```text
git-provider 1.0.1
airflow.providers.git.bundles.git.GitDagBundle (*, tracking_ref: 'str', subdir: 'str | None' = None, git_conn_id: 'str | None' = None, repo_url: 'str | None' = None, submodules: 'bool' = False, prune_dotgit_folder: 'bool' = True, sparse_dirs: 'list[str] | None' = None, **kwargs) -> 'None'
```
