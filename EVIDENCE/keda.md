# Etapa 4 — KEDA e métrica PostgreSQL

> Nota: caminhos absolutos da máquina foram abreviados como `<repo>`/`<repo-antigo>`/`~`, e nomes de unidade do systemd perderam o prefixo do curso; o conteúdo das saídas foi preservado.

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

## Fila com consumidores reais — VERIFICADO após Airflow 3.4.0

KEDA escala o Deployment **`keda-signal-worker`**, não workers do KubernetesExecutor. PostgreSQL guarda as unidades de trabalho; a métrica real de backlog conta `queued` + `running`. Dois pods reivindicaram unidades diferentes com `FOR UPDATE SKIP LOCKED` e gravaram conclusão. Os inputs são nomes e tamanhos efetivos dos ZIPs locais; o checksum é **de metadados**, não CRC nem verificação do conteúdo do ZIP. A pausa de 32 s torna a transição visível.

No primeiro replay, um LF na senha do worker causou `FATAL: password authentication failed for user "scaler"`; o script passou a remover o LF final, sem imprimir o segredo. Com HPA sem estabilização, um consumidor foi removido com o segundo job ainda `running`. Alterei `scaleDown.stabilizationWindowSeconds` para 60, recoloquei apenas o job abandonado em `queued` e esperei a fila esvaziar. O trecho abaixo é de **dois novos jobs**, sem alteração manual de estados. Não é uma implementação de fila tolerante a falhas arbitrárias; leases/retries não fazem parte do laboratório.

```text
$ bash scripts/keda-smoke.sh (seleção do log do run final)
deployment.apps/keda-signal-worker condition met
Input sizes: Empresas0.zip=2212 bytes; Estabelecimentos0.zip=6647 bytes
scaledobject.keda.sh/keda-signal-worker condition met
worker replicas: desired=0 actual=0 ready=0

--- initial queue metric and HPA ---
NAME                 SCALETARGETKIND      SCALETARGETNAME      MIN   MAX   READY   ACTIVE   FALLBACK   PAUSED    TRIGGERS     AUTHENTICATIONS       AGE
keda-signal-worker   apps/v1.Deployment   keda-signal-worker   0     2     True    False    False      Unknown   postgresql   keda-signal-db-auth   3m54s
NAME                          REFERENCE                       TARGETS     MINPODS   MAXPODS   REPLICAS   AGE
keda-hpa-keda-signal-worker   Deployment/keda-signal-worker   1/1 (avg)   1         2         1          3m42s
s0-postgresql target=1 current=1

$ kubectl get pods -w -l app.kubernetes.io/name=keda-signal-worker
NAME                                  READY   STATUS        RESTARTS   AGE
keda-signal-worker-58dc7dcf6f-xlk4m   1/1     Terminating   0          41s
keda-signal-worker-58dc7dcf6f-xlk4m   0/1     Error         0          42s
keda-signal-worker-58dc7dcf6f-xlk4m   0/1     Error         0          42s
keda-signal-worker-58dc7dcf6f-xlk4m   0/1     Error         0          42s
keda-signal-worker-58dc7dcf6f-xlk4m   0/1     Error         0          42s
keda-signal-worker-58dc7dcf6f-zd6tq   0/1     Pending       0          0s
keda-signal-worker-58dc7dcf6f-zd6tq   0/1     Pending       0          0s
keda-signal-worker-58dc7dcf6f-zd6tq   0/1     ContainerCreating   0          0s
keda-signal-worker-58dc7dcf6f-zd6tq   0/1     ContainerCreating   0          1s
keda-signal-worker-58dc7dcf6f-zd6tq   1/1     Running             0          1s
keda-signal-worker-58dc7dcf6f-rzmwp   0/1     Pending             0          0s
keda-signal-worker-58dc7dcf6f-rzmwp   0/1     Pending             0          0s
keda-signal-worker-58dc7dcf6f-rzmwp   0/1     ContainerCreating   0          0s
keda-signal-worker-58dc7dcf6f-rzmwp   0/1     ContainerCreating   0          0s
keda-signal-worker-58dc7dcf6f-rzmwp   1/1     Running             0          0s
worker replicas: desired=2 actual=2 ready=2

--- queued/running jobs (expected 2 replicas) ---
NAME                 SCALETARGETKIND      SCALETARGETNAME      MIN   MAX   READY   ACTIVE   FALLBACK   PAUSED    TRIGGERS     AUTHENTICATIONS       AGE
keda-signal-worker   apps/v1.Deployment   keda-signal-worker   0     2     True    True     False      Unknown   postgresql   keda-signal-db-auth   4m16s
NAME                          REFERENCE                       TARGETS     MINPODS   MAXPODS   REPLICAS   AGE
keda-hpa-keda-signal-worker   Deployment/keda-signal-worker   2/1 (avg)   1         2         1          4m4s
s0-postgresql target=1 current=2
 id |     archive_name      | payload_bytes | state |            consumer_name            |             checksum             |          started_at           |          finished_at          
----+-----------------------+---------------+-------+-------------------------------------+----------------------------------+-------------------------------+-------------------------------
  3 | Empresas0.zip         |          2212 | done  | keda-signal-worker-58dc7dcf6f-zd6tq | ec5a64fe80d7fc9aa1f616da28023a9a | 2026-12-03 03:05:15.784796+00 | 2026-12-03 03:05:47.803844+00
  4 | Estabelecimentos0.zip |          6647 | done  | keda-signal-worker-58dc7dcf6f-rzmwp | eb0feb78678866010abde5f994b6738d | 2026-12-03 03:05:30.084111+00 | 2026-12-03 03:06:02.168729+00
(2 rows)

keda-signal-worker-58dc7dcf6f-rzmwp   1/1     Terminating         0          40s
keda-signal-worker-58dc7dcf6f-zd6tq   1/1     Terminating         0          55s
keda-signal-worker-58dc7dcf6f-rzmwp   1/1     Terminating         0          40s
keda-signal-worker-58dc7dcf6f-zd6tq   1/1     Terminating         0          55s
keda-signal-worker-58dc7dcf6f-zd6tq   0/1     Error               0          56s
keda-signal-worker-58dc7dcf6f-rzmwp   0/1     Error               0          41s
worker replicas: desired=0 actual=0 ready=0

--- queue drained (expected 0 replicas) ---
NAME                 SCALETARGETKIND      SCALETARGETNAME      MIN   MAX   READY   ACTIVE   FALLBACK   PAUSED    TRIGGERS     AUTHENTICATIONS       AGE
keda-signal-worker   apps/v1.Deployment   keda-signal-worker   0     2     True    False    False      Unknown   postgresql   keda-signal-db-auth   4m54s
NAME                          REFERENCE                       TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
keda-hpa-keda-signal-worker   Deployment/keda-signal-worker   500m/1 (avg)   1         2         2          4m42s
s0-postgresql target=1 current=500m
KEDA PostgreSQL job smoke passed: 2 real input-size validation records; distinct consumers; 0 -> 2 -> 0 ready workers.
$ systemctl --user show keda-smoke-final -p Result -p ExecMainStatus
Result=success
ExecMainStatus=0
```

O HPA pode mostrar uma amostra atrasada; o Deployment e as duas linhas `done` são a prova da escala e do consumo. O status `Error` após `Terminating` no watch corresponde ao encerramento dos consumidores em loop, depois de registrar a conclusão.
