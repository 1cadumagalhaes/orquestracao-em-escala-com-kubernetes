# Argo CD — sync real da Application `argo-demo`

> Nota: caminhos absolutos da máquina foram abreviados como `<repo>`/`<repo-antigo>`/`~`, e nomes de unidade do systemd perderam o prefixo do curso; o conteúdo das saídas foi preservado.

**VERIFICADO em 2026-12-03, 14:52 UTC**, no kind `kind-cnpj-intel-5861`, Argo CD `quay.io/argoproj/argocd:v3.6.4`. Resultado final: `Synced Healthy bbe4103fc60b4ce1bdac236d993a92563f50879a`.

O estado anterior era real e reprodutível: `SYNC Unknown`, com `ComparisonError … failed to list refs: repository not found`. A causa não era o manifesto: o `hostPath` do `repo-server` apontava para um diretório que já não existia. O bare em `/opt/course/dag-origin/repo.git` foi recriado às 10:03 UTC (mtime do diretório), depois que o pod do `repo-server` já estava montado — o bind mount ficou preso ao inode antigo, então dentro do pod o caminho aparecia **vazio** enquanto no nó o repositório estava íntegro.

## 1. Estado antes do conserto — VERIFICADO

medido antes da troca para main (03/12) — histórico

```text
$ kubectl -n argocd get application argo-demo -o wide
NAME        SYNC STATUS   HEALTH STATUS   REVISION   PROJECT
argo-demo   Unknown       Healthy         master     default

$ kubectl -n argocd get application argo-demo -o jsonpath='{.status.sync.status}{" "}{.status.health.status}{" "}{.status.sync.revision}'
Unknown Healthy master

$ kubectl -n argocd get application argo-demo -o jsonpath='{.status.conditions}'
[{"lastTransitionTime":"2026-12-03T10:07:38Z","message":"Failed to load target state: failed to generate manifest for source 1 of 1: rpc error: code = Unknown desc = failed to list refs: repository not found","type":"ComparisonError"}]

$ kubectl -n argocd exec deploy/argocd-repo-server -- ls -la /opt/course/dag-origin/repo.git
Defaulted container "argocd-repo-server" out of: argocd-repo-server, copyutil (init)
total 0
drwxr-xr-x 0 50000 root  0 Dec  3 10:03 .
drwxr-xr-x 1 root  root 16 Dec  3 05:15 ..

$ docker exec cnpj-intel-5861-worker ls -la /opt/course/dag-origin/repo.git
total 16
drwxr-xr-x 1 50000 root 104 Dec  3 10:03 .
-rw-r--r-- 1 50000 root  23 Dec  3 10:03 HEAD
-rw-r--r-- 1 50000 root  66 Dec  3 10:03 config
-rw-r--r-- 1 50000 root  73 Dec  3 10:03 description
drwxr-xr-x 1 50000 root 556 Dec  3 10:03 hooks
drwxr-xr-x 1 50000 root  14 Dec  3 10:03 info
drwxr-xr-x 1 50000 root  16 Dec  3 10:03 objects
-rw-r--r-- 1 50000 root 105 Dec  3 10:03 packed-refs
```

## 2. Conserto aplicado — `rollout restart` do `repo-server` — VERIFICADO

```text
$ kubectl -n argocd rollout restart deploy/argocd-repo-server
deployment.apps/argocd-repo-server restarted
$ kubectl -n argocd rollout status deploy/argocd-repo-server --timeout=180s
Waiting for deployment "argocd-repo-server" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "argocd-repo-server" rollout to finish: 1 old replicas are pending termination...
deployment "argocd-repo-server" successfully rolled out
exit=0

$ kubectl -n argocd exec deploy/argocd-repo-server -- ls /opt/course/dag-origin/repo.git
Defaulted container "argocd-repo-server" out of: argocd-repo-server, copyutil (init)
HEAD
config
description
hooks
info
objects
packed-refs
refs
```

## 3. Sync — VERIFICADO

A `Application` já existia com sync automático (`{"automated":{"prune":false,"selfHeal":false},"syncOptions":["CreateNamespace=true"]}`), então o `refresh` foi suficiente; nenhuma flag escondida foi usada.

```text
$ kubectl -n argocd annotate application argo-demo argocd.argoproj.io/refresh=normal --overwrite
application.argoproj.io/argo-demo annotated

$ kubectl -n argocd get application argo-demo -o wide
NAME        SYNC STATUS   HEALTH STATUS   REVISION                                   PROJECT
argo-demo   Synced        Healthy         bbe4103fc60b4ce1bdac236d993a92563f50879a   default

$ kubectl -n argocd get application argo-demo -o jsonpath='{.status.sync.status}{" "}{.status.health.status}{" "}{.status.sync.revision}'
Synced Healthy bbe4103fc60b4ce1bdac236d993a92563f50879a

$ kubectl -n argocd get application argo-demo -o jsonpath='{.status.operationState.phase}{" "}{.status.operationState.message}'
Succeeded successfully synced (all tasks run)

$ kubectl -n argo-demo get all,cm
NAME                         DATA   AGE
configmap/argo-demo-proof    2      9h
configmap/kube-root-ca.crt   1      9h

$ kubectl -n argo-demo get cm argo-demo-proof -o jsonpath='{.metadata.namespace}/{.data.created-by}'
argo-demo/argocd-application
```

## 4. Ressalva sobre `REVISION` — NÃO é o HEAD do repositório

`bbe4103` é o commit que o bare local tinha quando foi copiado para o nó, às 10:03 UTC. O `HEAD` do checkout hoje é `2b08efd` (um commit só de `GUIA.md`), posterior ao bundle. Para a tela mostrar `REVISION` igual a `git rev-parse HEAD`, a ordem é: commitar, rodar `bash scripts/airflow-git-bundle-up.sh` (recria o bare) e **reiniciar o `repo-server`** — o mesmo conserto da seção 2, porque o bare é recriado com outro inode.

```text
$ git log --oneline -2
2b08efd guia: 3.5 como corte declarado e saidas literais das aulas 4.1, 4.2, 5 e 6
bbe4103 Fix the airflow pod count and the demo run duration in the guide
```

## 5. O que este arquivo não prova

- Nada de repo remoto: `file:///opt/course/dag-origin/repo.git`, sem credencial e sem rede externa.
- Argo CD não sincroniza a partir do diretório de trabalho: o conteúdo sincronizado é o do bare no nó.
- O Workflow de `argo-smoke.sh` é outra prova (`argo.md`); este arquivo cobre só a `Application`.

## 6. Realinhamento ao HEAD (03/12, decisão do Cadu)

Objetivo: a tela fechar com `REVISION` igual ao `HEAD` do repositório do curso, e a DAG revalidada depois do restart do repo-server. Ordem executada:

1. commit deste registro e do guia — o `HEAD` passa a ser o commit novo;
2. `bash scripts/airflow-git-bundle-up.sh` — recomputa o bare local a partir do `HEAD`, copia para os dois nós e roda `scripts/airflow-up.sh`;
3. `kubectl -n argocd rollout restart deploy/argocd-repo-server` — o bare é recriado com outro inode, e sem o restart o `hostPath` continua preso ao diretório antigo (o `repository not found` da seção 1);
4. `kubectl -n argocd annotate application argo-demo argocd.argoproj.io/refresh=normal --overwrite`;
5. leitura de `SYNC`, `HEALTH`, `REVISION` e `PHASE` da `Application`;
6. `airflow dags trigger cnpj_market` em modo demo, espera do run `success` e leitura de `Returned value` de gold e mart;
7. commit final do registro — o `HEAD` muda de novo, então os passos 2 a 4 são repetidos uma última vez, sem novo commit.

Os SHAs e as saídas literais de cada passo estão na seção 7, preenchida depois da execução.

## 7. Execução do realinhamento — VERIFICADO

`HEAD` no início do ciclo: `1e53f0c`. O commit do registro criou `9c0783310d896e53e088202eead2fc04f4bf7c05`.

```text
$ bash scripts/airflow-git-bundle-up.sh
Refreshing local bare mirror (was bbe4103fc60b4ce1bdac236d993a92563f50879a, expected 9c0783310d896e53e088202eead2fc04f4bf7c05).
Cloning into bare repository '<repo>/.local/dag-origin/repo.git.tmp.4136145'...
Refreshing origin on cnpj-intel-5861-control-plane from 9c0783310d896e53e088202eead2fc04f4bf7c05.
Refreshing origin on cnpj-intel-5861-worker from 9c0783310d896e53e088202eead2fc04f4bf7c05.
Seeded committed GitDagBundle origin 9c0783310d896e53e088202eead2fc04f4bf7c05 on both kind nodes.
Release "cnpj-intel-5861" has been upgraded. Happy Helming!
NAME: cnpj-intel-5861
LAST DEPLOYED: Thu Dec  3 12:03:44 2026
NAMESPACE: airflow
STATUS: deployed
REVISION: 9
DESCRIPTION: Upgrade complete
TEST SUITE: None
deployment "cnpj-intel-5861-api-server" successfully rolled out
Airflow ready: http://127.0.0.1:18080 (NodePort 30080).
exit=0

$ docker exec cnpj-intel-5861-worker cat /opt/course/dag-origin/repo.git/packed-refs
# pack-refs with: peeled fully-peeled sorted 
9c0783310d896e53e088202eead2fc04f4bf7c05 refs/heads/master

$ docker exec cnpj-intel-5861-worker git --git-dir=/opt/course/dag-origin/repo.git rev-parse HEAD
OCI runtime exec failed: exec failed: unable to start container process: exec: "git": executable file not found in $PATH
exit=127
```

O nó do kind não tem `git` no PATH, então a leitura do ref foi pelo `packed-refs` — que é o arquivo que o próprio script valida por `sha256sum` antes de declarar sucesso. Os dois caminhos apontam para `9c07833`.

medido antes da troca para main (03/12) — histórico. A leitura do bare já em `main` está na seção 12.

```text
$ kubectl -n argocd rollout restart deploy/argocd-repo-server
deployment.apps/argocd-repo-server restarted
$ kubectl -n argocd rollout status deploy/argocd-repo-server --timeout=180s
Waiting for deployment "argocd-repo-server" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "argocd-repo-server" rollout to finish: 1 old replicas are pending termination...
deployment "argocd-repo-server" successfully rolled out
exit=0

$ kubectl -n argocd annotate application argo-demo argocd.argoproj.io/refresh=normal --overwrite
application.argoproj.io/argo-demo annotated

$ kubectl -n argocd get application argo-demo -o wide
NAME        SYNC STATUS   HEALTH STATUS   REVISION                                   PROJECT
argo-demo   Synced        Healthy         9c0783310d896e53e088202eead2fc04f4bf7c05   default

$ kubectl -n argocd get application argo-demo -o jsonpath='{.status.sync.status}{" "}{.status.health.status}{" "}{.status.sync.revision}{" "}{.status.operationState.phase}'
Synced Healthy 9c0783310d896e53e088202eead2fc04f4bf7c05 Succeeded
```

## 8. DAG revalidada depois do restart — VERIFICADO

`cnpj_market`, modo demo, disparada no Airflow do kind. Os oito pods do run (1 source, 5 silver, gold, mart) terminaram `Succeeded`.

```text
$ airflow dags trigger cnpj_market --run-id cnpj-head-9c07833 --conf '{"month":"2026-11","mode":"demo"}'

$ airflow dags list-runs cnpj_market -o table
cnpj_market | cnpj-head-9c07833             | success | 2026-12-03T15:04:45.663845+00:00 | | 2026-12-03T15:04:46.449958+00:00 | 2026-12-03T15:05:40.209873+00:00
cnpj_market | cnpj-live-head-20261203040551 | success | 2026-12-03T04:05:53.436679+00:00 | | 2026-12-03T04:05:54.532139+00:00 | 2026-12-03T04:06:46.653078+00:00

$ kubectl -n airflow logs cnpj-market-build-gold-114sdl77 -c base | grep 'Returned value'
Returned value was: {'file': '/cnpj-data/demo/gold/month=2026-11/establishments.parquet', 'rows': 384, 'unmatched': 0, 'conflicts': 0, 'seconds': 0.033, 'bytes': 21404}
$ kubectl -n airflow logs cnpj-market-build-mart-ypyd4w74 -c base | grep 'Returned value'
Returned value was: {'file': '/cnpj-data/demo/mart/month=2026-11/establishments.parquet', 'rows': 310, 'seconds': 0.029, 'bytes': 4845}
```

## 9. O que o realinhamento não muda

O bundle do Airflow não precisou de restart manual: `airflow-git-bundle-up.sh` roda `scripts/airflow-up.sh` no fim e o `dag-processor` reprocessa a partir do bare novo. O commit final do guia muda o `HEAD` outra vez; a seção 6 declara a ordem para recompô-lo — e o `REVISION` da tela só é o `HEAD` enquanto o bare estiver no commit atual, que é exatamente o que a seção 6 mede.

## 10. O ciclo inteiro: `1e53f0c` → `9c07833` → `c206a56`

| momento | commit no bare e `REVISION` | como foi lido |
|---|---|---|
| início do ciclo | `1e53f0c` (HEAD, sem realinhamento) | `git log -1 --oneline` |
| medição de 15:04 UTC | `9c0783310d896e53e088202eead2fc04f4bf7c05` | `jsonpath` da `argo-demo`: `Synced Healthy 9c07833… Succeeded` |
| medição de 15:07 UTC | `c206a56e7874d3020c573eadfb96ce2475361395` | mesmo `jsonpath`, depois de `airflow-git-bundle-up.sh` + `rollout restart` + `refresh` |

**Por que o guia não fixa SHA:** nenhum commit contém o próprio hash — gravar o literal do `REVISION` dentro do guia cria um commit novo, que muda o `HEAD` e desalinha o `REVISION` outra vez. Por isso o guia mostra a igualdade (`REVISION` = `git rev-parse HEAD`) e o literal medido mora aqui.

**Estado final depois desta rodada:** `REVISION` = `HEAD` = o commit que contém este arquivo. O último literal que este arquivo consegue gravar é `c206a56e7874d3020c573eadfb96ce2475361395`, o do ciclo anterior; a leitura do ciclo novo é o próprio `git rev-parse HEAD` do checkout.

## 11. Ciclo em `main` — 2026-12-03, 18:18–18:21 UTC

Decisão do Cadu: o bare do curso, o `GitDagBundle` do Airflow e a `Application` passam a usar `main`, para bater com o repositório do GitHub. `master` deixa de existir no bare.

```text
$ git --git-dir=.local/dag-origin/repo.git branch -a
* main
$ git --git-dir=.local/dag-origin/repo.git symbolic-ref HEAD
refs/heads/main
$ git --git-dir=.local/dag-origin/repo.git rev-parse main
56725f146306ac7a9e94fe6b952731cdbbd531f7

$ bash scripts/airflow-git-bundle-up.sh
Refreshing local bare mirror (was 8be43fc560014ab93f6a62859d5a26437743e986, expected 56725f146306ac7a9e94fe6b952731cdbbd531f7).
Cloning into bare repository '.../repo.git.tmp.382478'...
Refreshing origin on cnpj-intel-5861-control-plane from 56725f146306ac7a9e94fe6b952731cdbbd531f7.
Refreshing origin on cnpj-intel-5861-worker from 56725f146306ac7a9e94fe6b952731cdbbd531f7.
Seeded committed GitDagBundle origin 56725f146306ac7a9e94fe6b952731cdbbd531f7 on both kind nodes.
Release "cnpj-intel-5861" has been upgraded. Happy Helming!
STATUS: deployed
REVISION: 15
Airflow ready: http://127.0.0.1:18080 (NodePort 30080).
exit=0

$ airflow dags list (api-server)
cnpj_market      | .../dags/cnpj_market.py      | airflow | False | cnpj-git | 56725f146306ac7a9e94fe6b952731cdbbd531f7

$ kubectl -n argocd get application argo-demo -o jsonpath='{.spec.source.targetRevision} {.status.sync.status} {.status.health.status} {.status.sync.revision}'
main Synced Healthy 56725f146306ac7a9e94fe6b952731cdbbd531f7

$ airflow dags list-runs cnpj_market -o table (linha do run)
cnpj_market | manual__2026-12-03T18:20:19.641015+00:00 | success | 18:20:19 | | 2026-12-03T18:20:20 | 2026-12-03T18:21:18
```

O run fez 8 pods, todos `Succeeded` (`source_archives`, cinco `build_silver`, `build_gold`, `build_mart`).

**Nota de execução:** `git --git-dir=.local/dag-origin/repo.git branch -m master main` falhou com `fatal: a branch named 'main' already exists` — o bare já tinha `main`; o `airflow-git-bundle-up.sh` recomputou o bare a partir do `HEAD` e deixou só `main`, apontando para o commit pedido.

## 12. Estado depois da troca — medido em 2026-12-03, 18:22 UTC

`HEAD` do checkout, `refs/heads/main` do bare e `REVISION` da `Application` no mesmo commit; `targetRevision` e `tracking_ref` os dois em `main`. Medido antes do commit que contém esta seção — depois do ciclo, `REVISION` e `bundle_version` acompanham o novo `HEAD` e nenhum literal de SHA é fixado aqui.

```text
$ git rev-parse --short HEAD
30f81e0

$ cat .local/dag-origin/repo.git/packed-refs
# pack-refs with: peeled fully-peeled sorted 
30f81e08338015155673c65ec3781c60e6584e2d refs/heads/main

$ git ls-remote --exit-code "file://$PWD/.local/dag-origin/repo.git" HEAD refs/heads/main refs/heads/master
30f81e08338015155673c65ec3781c60e6584e2d	HEAD
30f81e08338015155673c65ec3781c60e6584e2d	refs/heads/main
exit=0

$ kubectl -n argocd get application argo-demo -o jsonpath='{.spec.source.targetRevision}{" | "}{.status.sync.status}{" "}{.status.health.status}{" REVISION="}{.status.sync.revision}{" "}{.status.operationState.phase}{"\n"}'
main | Synced Healthy REVISION=30f81e08338015155673c65ec3781c60e6584e2d Succeeded

$ kubectl -n argocd get applications
NAME        SYNC STATUS   HEALTH STATUS
argo-demo   Synced        Healthy

$ helm -n airflow get values cnpj-intel-5861 | grep -o 'tracking_ref[^,]*'
tracking_ref":"main"
```

`refs/heads/master` não existe mais no bare: o `ls-remote` não devolve linha para ela e o comando sai `0` porque `HEAD` e `refs/heads/main` casaram.
