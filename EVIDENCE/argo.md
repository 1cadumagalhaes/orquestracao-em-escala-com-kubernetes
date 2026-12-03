# Argo no kind

> Nota: caminhos absolutos da máquina foram abreviados como `<repo>`/`<repo-antigo>`/`~`, e nomes de unidade do systemd perderam o prefixo do curso; o conteúdo das saídas foi preservado.

**VERIFICADO** — Argo CD: API local, sem configurar Git ou sincronizar apps. Argo Workflows: execução local de um contêiner.

O primeiro Workflow falhou por falta de `create` em `workflowtaskresults`; a conta `course-workflow-executor` recebeu apenas `create` e `patch` desse recurso no namespace `argo`.

```text
  message: 'wait: Error (exit code 64): workflowtaskresults.argoproj.io is forbidden:
    User "system:serviceaccount:argo:argo" cannot create resource "workflowtaskresults"
```

```text
$ bash scripts/argo-up.sh (last apply and readiness lines)
rolebinding.rbac.authorization.k8s.io/argo-binding serverside-applied
rolebinding.rbac.authorization.k8s.io/argo-server-binding serverside-applied
configmap/workflow-controller-configmap serverside-applied
service/argo-server serverside-applied
priorityclass.scheduling.k8s.io/workflow-controller serverside-applied
deployment.apps/argo-server serverside-applied
deployment.apps/workflow-controller serverside-applied
serviceaccount/course-workflow-executor created
role.rbac.authorization.k8s.io/course-workflow-task-results created
rolebinding.rbac.authorization.k8s.io/course-workflow-task-results created
deployment.apps/argocd-applicationset-controller condition met
deployment.apps/argocd-dex-server condition met
deployment.apps/argocd-notifications-controller condition met
deployment.apps/argocd-redis condition met
deployment.apps/argocd-repo-server condition met
deployment.apps/argocd-server condition met
partitioned roll out complete: 1 new pods have been updated...
deployment.apps/argo-server condition met
deployment.apps/workflow-controller condition met
Argo CD v3.6.4 and Argo Workflows v4.1.7 installed and Ready in kind-cnpj-intel-5861.
exit=0

$ bash scripts/argo-smoke.sh
BusyBox pinned OCI index includes linux/amd64 and linux/arm64
Argo CD API healthy (version v3.6.4); no Git repo configured and no sync performed.
Created Workflow argo-smoke-rckl8
Workflow argo-smoke-rckl8 phase=Succeeded; output: argo-workflows-local-proof: ok
exit=0
```

## Replay após o cold boot do Airflow 3.4.0 — VERIFICADO

O primeiro wrapper de serviço não incluía `~/.local/bin`: `argo-up: kubeconform is required`. Com o PATH correto, os mesmos manifestos foram aplicados no kind; não configurei Git, sync ou instalação de produção.

```text
$ bash scripts/argo-up.sh && bash scripts/argo-smoke.sh  # trecho final
deployment.apps/argocd-dex-server condition met
deployment.apps/argocd-notifications-controller condition met
deployment.apps/argocd-redis condition met
deployment.apps/argocd-repo-server condition met
deployment.apps/argocd-server condition met
partitioned roll out complete: 1 new pods have been updated...
deployment.apps/argo-server condition met
deployment.apps/workflow-controller condition met
Argo CD v3.6.4 and Argo Workflows v4.1.7 installed and Ready in kind-cnpj-intel-5861.
$ bash scripts/argo-smoke.sh
BusyBox pinned OCI index includes linux/amd64 and linux/arm64
Argo CD API healthy (version v3.6.4); no Git repo configured and no sync performed.
Created Workflow argo-smoke-rzrhk
Workflow argo-smoke-rzrhk phase=Succeeded; output: argo-workflows-local-proof: ok
$ systemctl --user show argo34-final -p Result -p ExecMainStatus
Result=success
ExecMainStatus=0
```

## Correção posterior — o sync da Application **foi** executado

A frase `no Git repo configured and no sync performed` vale para o `argo-smoke.sh` e para o estado de 03/12 05:09, não para o cluster depois disso. Em **03/12 14:52 UTC** a `Application argo-demo` sincronizou de verdade: `Synced Healthy bbe4103fc60b4ce1bdac236d993a92563f50879a`, com `PHASE=Succeeded`. O caminho percorrido — `SYNC=Unknown` com `ComparisonError … repository not found`, o `hostPath` preso ao inode antigo e o `rollout restart` que consertou — está em [argo-sync.md](argo-sync.md).
