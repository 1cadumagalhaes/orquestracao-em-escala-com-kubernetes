# Etapa 4 — KEDA e métrica PostgreSQL

**VERIFICADO** — `COUNT(*)` em dados sintéticos retornou 0, 2 e 0; o Deployment acompanhou 0 → 2 → 0. A tabela do HPA é uma amostra assíncrona, então o último snapshot ainda pode mostrar a amostra anterior. O campo `FALLBACK` não foi usado para escalar.

```text
$ bash scripts/keda-up.sh
Release "keda" does not exist. Installing it now.
NAME: keda
LAST DEPLOYED: Wed Dec  2 22:00:32 2026
NAMESPACE: keda
STATUS: deployed
REVISION: 1
DESCRIPTION: Install complete
TEST SUITE: None
[notas do chart omitidas]
deployment "keda-operator" successfully rolled out
configmap/keda-signal-db-init created
service/keda-signal-db created
deployment.apps/keda-signal-db created
deployment.apps/keda-signal-worker created
triggerauthentication.keda.sh/keda-signal-db-auth created
scaledobject.keda.sh/keda-signal-worker created
Waiting for deployment "keda-signal-db" rollout to finish: 0 of 1 updated replicas are available...
deployment "keda-signal-db" successfully rolled out
KEDA 2.17.2 and PostgreSQL-backed synthetic scaler applied to kind-cnpj-intel-5861.
exit=0

$ bash scripts/keda-smoke.sh
PostgreSQL active-row count: 0
scaledobject.keda.sh/keda-signal-worker condition met
worker replicas: desired=0 actual=0 ready=0

--- initial metric and HPA ---
NAME                 SCALETARGETKIND      SCALETARGETNAME      MIN   MAX   READY   ACTIVE    FALLBACK   PAUSED    TRIGGERS     AUTHENTICATIONS       AGE
keda-signal-worker   apps/v1.Deployment   keda-signal-worker   0     2     True    Unknown   Unknown    Unknown   postgresql   keda-signal-db-auth   44s
NAME                          REFERENCE                       TARGETS             MINPODS   MAXPODS   REPLICAS   AGE
keda-hpa-keda-signal-worker   Deployment/keda-signal-worker   <unknown>/1 (avg)   1         2         0          0s
s0-postgresql target=1 current=

$ kubectl get pods -w -l app.kubernetes.io/name=keda-signal-worker
PostgreSQL active-row count: 2
NAME                                  READY   STATUS    RESTARTS   AGE
keda-signal-worker-5679cbbc68-fwzzz   0/1     Pending   0          0s
keda-signal-worker-5679cbbc68-fwzzz   0/1     Pending   0          0s
keda-signal-worker-5679cbbc68-fwzzz   0/1     ContainerCreating   0          0s
keda-signal-worker-5679cbbc68-fwzzz   0/1     ContainerCreating   0          1s
keda-signal-worker-5679cbbc68-fwzzz   1/1     Running             0          1s
keda-signal-worker-5679cbbc68-bcqnf   0/1     Pending             0          0s
keda-signal-worker-5679cbbc68-bcqnf   0/1     Pending             0          0s
keda-signal-worker-5679cbbc68-bcqnf   0/1     ContainerCreating   0          0s
keda-signal-worker-5679cbbc68-bcqnf   0/1     ContainerCreating   0          1s
keda-signal-worker-5679cbbc68-bcqnf   1/1     Running             0          1s
worker replicas: desired=2 actual=2 ready=2

--- active synthetic metric (expected 2 replicas) ---
NAME                 SCALETARGETKIND      SCALETARGETNAME      MIN   MAX   READY   ACTIVE    FALLBACK   PAUSED    TRIGGERS     AUTHENTICATIONS       AGE
keda-signal-worker   apps/v1.Deployment   keda-signal-worker   0     2     False   Unknown   False      Unknown   postgresql   keda-signal-db-auth   60s
NAME                          REFERENCE                       TARGETS     MINPODS   MAXPODS   REPLICAS   AGE
keda-hpa-keda-signal-worker   Deployment/keda-signal-worker   2/1 (avg)   1         2         1          16s
s0-postgresql target=1 current=2
PostgreSQL active-row count: 0
keda-signal-worker-5679cbbc68-bcqnf   1/1     Terminating         0          10s
keda-signal-worker-5679cbbc68-fwzzz   1/1     Terminating         0          20s
keda-signal-worker-5679cbbc68-bcqnf   1/1     Terminating         0          10s
keda-signal-worker-5679cbbc68-fwzzz   1/1     Terminating         0          20s
worker replicas: desired=0 actual=0 ready=0

--- quiet synthetic metric (expected 0 replicas) ---
NAME                 SCALETARGETKIND      SCALETARGETNAME      MIN   MAX   READY   ACTIVE   FALLBACK   PAUSED    TRIGGERS     AUTHENTICATIONS       AGE
keda-signal-worker   apps/v1.Deployment   keda-signal-worker   0     2     True    False    False      Unknown   postgresql   keda-signal-db-auth   70s
NAME                          REFERENCE                       TARGETS     MINPODS   MAXPODS   REPLICAS   AGE
keda-hpa-keda-signal-worker   Deployment/keda-signal-worker   2/1 (avg)   1         2         1          26s
s0-postgresql target=1 current=2
KEDA PostgreSQL metric smoke passed: 0 -> 2 -> 0 ready workers.
exit=0
```
