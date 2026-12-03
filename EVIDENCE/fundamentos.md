# Etapa 2 — fundamentos no kind

**VERIFICADO** — namespace e recursos locais; o valor do Secret não foi consultado nem impresso.

```text
$ kubectl --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n cnpj-intel get nodes -o wide
NAME                            STATUS   ROLES           AGE   VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                       KERNEL-VERSION             CONTAINER-RUNTIME
cnpj-intel-5861-control-plane   Ready    control-plane   26s   v1.37.0   172.22.0.2    <none>        Debian GNU/Linux 13 (trixie)   7.3.6-zen1-2-zen (amd64)   containerd://2.3.4
cnpj-intel-5861-worker          Ready    <none>          12s   v1.37.0   172.22.0.3    <none>        Debian GNU/Linux 13 (trixie)   7.3.6-zen1-2-zen (amd64)   containerd://2.3.4
exit=0

$ bash scripts/fundamentals-up.sh
namespace/cnpj-intel created
resourcequota/cnpj-intel-budget created
limitrange/cnpj-intel-defaults created
configmap/cnpj-intel-runtime created
pod/fundamentals-normal created
pod/fundamentals-oom created
job.batch/fundamentals-job created
cronjob.batch/fundamentals-cronjob created
Fundamentals applied to kind-cnpj-intel-5861; generated secret remains local and private.
exit=0

$ kubectl --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n cnpj-intel wait --for=condition=Complete job/fundamentals-job --timeout=100s
job.batch/fundamentals-job condition met
exit=0

$ kubectl --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n cnpj-intel wait --for=jsonpath=\{.status.phase\}=Failed pod/fundamentals-oom --timeout=100s
pod/fundamentals-oom condition met
exit=0

$ kubectl --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n cnpj-intel get all
NAME                         READY   STATUS      RESTARTS   AGE
pod/fundamentals-job-j4gvg   0/1     Completed   0          10s
pod/fundamentals-normal      1/1     Running     0          10s
pod/fundamentals-oom         0/1     OOMKilled   0          10s

NAME                                 SCHEDULE       TIMEZONE   SUSPEND   ACTIVE   LAST SCHEDULE   AGE
cronjob.batch/fundamentals-cronjob   */15 * * * *   <none>     False     0        <none>          10s

NAME                         STATUS     COMPLETIONS   DURATION   AGE
job.batch/fundamentals-job   Complete   1/1           10s        10s
exit=0

$ kubectl --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n cnpj-intel logs job/fundamentals-job
job-complete
exit=0

$ kubectl --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n cnpj-intel get cronjob fundamentals-cronjob
NAME                   SCHEDULE       TIMEZONE   SUSPEND   ACTIVE   LAST SCHEDULE   AGE
fundamentals-cronjob   */15 * * * *   <none>     False     0        <none>          11s
exit=0

$ kubectl --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n cnpj-intel get configmap\,resourcequota\,limitrange
NAME                           DATA   AGE
configmap/cnpj-intel-runtime   1      11s
configmap/kube-root-ca.crt     1      11s

NAME                              REQUEST                                                                                                                                                    LIMIT                                        AGE
resourcequota/cnpj-intel-budget   count/cronjobs.batch: 1/4, count/jobs.batch: 1/8, persistentvolumeclaims: 0/2, pods: 1/20, requests.cpu: 10m/2, requests.memory: 16Mi/2Gi, services: 0/8   limits.cpu: 50m/4, limits.memory: 32Mi/4Gi   11s

NAME                             CREATED AT
limitrange/cnpj-intel-defaults   2026-12-03T00:49:05Z
exit=0

$ kubectl --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n cnpj-intel get secret fundamentals-secret -o name
secret/fundamentals-secret
exit=0

$ kubectl --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n cnpj-intel describe pod fundamentals-oom
Name:             fundamentals-oom
Namespace:        cnpj-intel
Priority:         0
Service Account:  default
Node:             cnpj-intel-5861-worker/172.22.0.3
Start Time:       Wed, 02 Dec 2026 21:49:05 -0300
Labels:           app.kubernetes.io/managed-by=local-fundamentals
                  app.kubernetes.io/name=fundamentals-oom
                  app.kubernetes.io/part-of=cnpj-intel
Annotations:      <none>
Status:           Failed
SeccompProfile:   RuntimeDefault
IP:               10.244.1.3
IPs:
  IP:  10.244.1.3
Containers:
  bounded-allocator:
    Container ID:  containerd://0da254f8bad9eb4b5933936149d8a39b329aa8187fd365f93e0e8800cf79948c
    Image:         python:3.13.7-alpine@sha256:9ba6d8cbebf0fb6546ae71f2a1c14f6ffd2fdab83af7fa5669734ef30ad48844
    Image ID:      docker.io/library/python@sha256:9ba6d8cbebf0fb6546ae71f2a1c14f6ffd2fdab83af7fa5669734ef30ad48844
    Port:          <none>
    Host Port:     <none>
    Command:
      python
      -c
      x=bytearray(96*1024*1024); [x.__setitem__(i,1) for i in range(0,len(x),4096)]
    State:          Terminated
      Reason:       OOMKilled
      Exit Code:    137
      Started:      Wed, 02 Dec 2026 21:49:09 -0300
      Finished:     Wed, 02 Dec 2026 21:49:09 -0300
    Ready:          False
    Restart Count:  0
    Limits:
      cpu:     250m
      memory:  48Mi
    Requests:
      cpu:        50m
      memory:     16Mi
    Environment:  <none>
    Mounts:
      /var/run/secrets/kubernetes.io/serviceaccount from kube-api-access-xsf6j (ro)
Conditions:
  Type                        Status
  PodReadyToStartContainers   False 
  Initialized                 True 
  Ready                       False 
  ContainersReady             False 
  PodScheduled                True 
Volumes:
  kube-api-access-xsf6j:
    Type:                    Projected (a volume that contains injected data from multiple sources)
    TokenExpirationSeconds:  3607
    ConfigMapName:           kube-root-ca.crt
    Optional:                false
    DownwardAPI:             true
QoS Class:                   Burstable
Node-Selectors:              <none>
Tolerations:                 node.kubernetes.io/not-ready:NoExecute op=Exists for 300s
                             node.kubernetes.io/unreachable:NoExecute op=Exists for 300s
Events:
  Type    Reason     Age   From               Message
  ----    ------     ----  ----               -------
  Normal  Scheduled  11s   default-scheduler  Successfully assigned cnpj-intel/fundamentals-oom to cnpj-intel-5861-worker
  Normal  Pulling    11s   kubelet            spec.containers{bounded-allocator}: Pulling image "python:3.13.7-alpine@sha256:9ba6d8cbebf0fb6546ae71f2a1c14f6ffd2fdab83af7fa5669734ef30ad48844"
  Normal  Pulled     7s    kubelet            spec.containers{bounded-allocator}: Successfully pulled image "python:3.13.7-alpine@sha256:9ba6d8cbebf0fb6546ae71f2a1c14f6ffd2fdab83af7fa5669734ef30ad48844" in 3.77s (3.77s including waiting). Image size: 16645012 bytes.
  Normal  Created    7s    kubelet            spec.containers{bounded-allocator}: Container created
  Normal  Started    7s    kubelet            spec.containers{bounded-allocator}: Container started
exit=0

$ kubeconform -strict -summary -kubernetes-version 1.37.0 -cache .local/schemas infra/fundamentals/namespace.yaml
Summary: 8 resources found in 1 file - Valid: 8, Invalid: 0, Errors: 0, Skipped: 0
exit=0
```
