# Imagem não carregada no nó — `ErrImageNeverPull`

Verificado por execução em 03/12 10:03–10:16 UTC, cluster kind-cnpj-intel-5861, HEAD bbe4103.

A tag `cnpj-intel-airflow:0.0.0-probe` foi usada **de propósito**, num namespace descartável (`errprobe`), para provocar o evento: a `3.4.0` já estava nos dois nós e com `imagePullPolicy: Never` o kubelet não tenta puxar nada. Não é caminho de tela — a 3.3 grava sem o erro (decisão de 03/12, Cadu).

```text
$ kubectl -n errprobe describe pod pull-probe   (seção Containers)
Containers:
  pull-probe:
    Container ID:  
    Image:         cnpj-intel-airflow:0.0.0-probe
    Image ID:      
    Port:          <none>
    Host Port:     <none>
    Command:
      sleep
      30
    State:          Waiting
      Reason:       ErrImageNeverPull
    Ready:          False
    Restart Count:  0
```

```text
$ kubectl -n errprobe describe pod pull-probe   (Events)
Events:
  Type     Reason             Age              From               Message
  ----     ------             ----             ----               -------
  Normal   Scheduled          2s               default-scheduler  Successfully assigned errprobe/pull-probe to cnpj-intel-5861-worker
  Warning  ErrImageNeverPull  2s (x2 over 2s)  kubelet            spec.containers{pull-probe}: Container image "cnpj-intel-airflow:0.0.0-probe" is not present with pull policy of Never
  Warning  Failed             2s (x2 over 2s)  kubelet            spec.containers{pull-probe}: Error: ErrImageNeverPull
```

O conserto é carregar a imagem no nó (`kind load docker-image cnpj-intel-airflow:3.4.0 --name cnpj-intel-5861`); com `KubernetesExecutor` o pod de task é criado a cada task, então o run seguinte já sobe com `Never` satisfeito — não há Deployment de worker para reiniciar.
