# Argo CD — sync real da Application `argo-demo`

**VERIFICADO em 2026-12-03, 14:52 UTC**, no kind `kind-cnpj-intel-5861`, Argo CD `quay.io/argoproj/argocd:v3.6.4`. Resultado final: `Synced Healthy bbe4103fc60b4ce1bdac236d993a92563f50879a`.

O estado anterior era real e reprodutível: `SYNC Unknown`, com `ComparisonError … failed to list refs: repository not found`. A causa não era o manifesto: o `hostPath` do `repo-server` apontava para um diretório que já não existia. O bare em `/opt/course/dag-origin/repo.git` foi recriado às 10:03 UTC (mtime do diretório), depois que o pod do `repo-server` já estava montado — o bind mount ficou preso ao inode antigo, então dentro do pod o caminho aparecia **vazio** enquanto no nó o repositório estava íntegro.

## 1. Estado antes do conserto — VERIFICADO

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
