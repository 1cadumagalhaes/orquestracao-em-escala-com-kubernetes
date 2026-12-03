# Etapa 0 — ambiente do desktop

A coleta não altera o contexto global. Os contextos `retize-core` e `retize-prod-gke` e seus aliases GKE são excluídos por apontarem para os mesmos clusters protegidos. As demais consultas são somente leitura.

## Ferramentas e contextos

```text
$ uname -a
Linux desktop 7.3.6-zen1-2-zen #1 ZEN SMP PREEMPT_DYNAMIC Sat, 28 Nov 2026 21:16:24 +0000 x86_64 GNU/Linux
exit=0

$ grep -E "^(NAME|VERSION|ID|PRETTY_NAME)=" /etc/os-release
NAME="EndeavourOS"
PRETTY_NAME="EndeavourOS"
ID="endeavouros"
exit=0

$ nproc
12
exit=0

$ free -h
               total        used        free      shared  buff/cache   available
Mem:            31Gi        14Gi       2,8Gi       277Mi        14Gi        16Gi
Swap:           31Gi       6,1Gi        25Gi
exit=0

$ df -h /
Filesystem      Size  Used Avail Use% Mounted on
/dev/nvme0n1p2  952G  441G  474G  49% /
exit=0

$ docker version
Client:
 Version:           29.10.1
 API version:       1.57
 Go version:        go1.27.4-X:nodwarf5
 Git commit:        c48360f51c
 Built:             Wed Nov 25 15:08:58 2026
 OS/Arch:           linux/amd64
 Context:           default

Server:
 Engine:
  Version:          29.10.1
  API version:      1.57 (minimum version 1.40)
  Go version:       go1.27.4-X:nodwarf5
  Git commit:       54cd494d0b
  Built:            Wed Nov 25 15:08:58 2026
  OS/Arch:          linux/amd64
  Experimental:     false
 containerd:
  Version:          v2.4.2
  GitCommit:        b7a25261e029d68978bbf290df0a62fc819b3c51.m
 runc:
  Version:          1.6.0
  GitCommit:        
 docker-init:
  Version:          0.19.0
  GitCommit:        de40ad0
exit=0

$ docker info | head -20
Client:
 Version:    29.10.1
 Context:    default
 Debug Mode: false
 Plugins:
  buildx: Docker Buildx (Docker Inc.)
    Version:  0.39.1
    Path:     /usr/lib/docker/cli-plugins/docker-buildx
  compose: Docker Compose (Docker Inc.)
    Version:  5.8.1
    Path:     /usr/lib/docker/cli-plugins/docker-compose

Server:
 Containers: 15
  Running: 5
  Paused: 0
  Stopped: 10
 Images: 50
 Server Version: 29.10.1
 Storage Driver: overlayfs
exit=141

$ kind --version
bash: line 1: kind: command not found
exit=127

$ kubectl version --client
Client Version: v1.37.2
Kustomize Version: v5.8.1
exit=0

$ helm version
version.BuildInfo{Version:"v4.3.0", GitCommit:"bec5b06ed841fe5269972d864d5177944fd5970f", GitTreeState:"", GoVersion:"go1.27.1-X:nodwarf5", KubeClientVersion:"v1.37"}
exit=0

$ git --version
git version 2.56.1
exit=0

$ uv --version
uv 0.13.7 (x86_64-unknown-linux-gnu)
exit=0

$ python3 --version
Python 3.14.10
exit=0

$ kubectl config get-contexts
CURRENT   NAME                                            CLUSTER                                         AUTHINFO                                        NAMESPACE
          cbv-prod                                        gke_cbv-dw-prod_us-central1-a_cbv-dw-gke-prod   gke_cbv-dw-prod_us-central1-a_cbv-dw-gke-prod   airflow
          gke_cbv-dw-prod_us-central1-a_cbv-dw-gke-prod   gke_cbv-dw-prod_us-central1-a_cbv-dw-gke-prod   gke_cbv-dw-prod_us-central1-a_cbv-dw-gke-prod   airflow
          gke_retize-core_us-central1_retize-core         gke_retize-core_us-central1_retize-core         gke_retize-core_us-central1_retize-core         
          gke_retize-dev_us-central1_retize-dev-gke       gke_retize-dev_us-central1_retize-dev-gke       gke_retize-dev_us-central1_retize-dev-gke       
          gke_retize-prod_us-central1_retize-prod-gke     gke_retize-prod_us-central1_retize-prod-gke     gke_retize-prod_us-central1_retize-prod-gke     
*         retize-core                                     gke_retize-core_us-central1_retize-core         gke_retize-core_us-central1_retize-core         airflow
          retize-dev-gke                                  gke_retize-dev_us-central1_retize-dev-gke       gke_retize-dev_us-central1_retize-dev-gke       traefik
          retize-prod-gke                                 gke_retize-prod_us-central1_retize-prod-gke     gke_retize-prod_us-central1_retize-prod-gke     retize-crm
exit=0
```

`docker info | head -20` imprime o prefixo pedido; `141` com `pipefail` indica SIGPIPE ao fechar o pipe. `kind` ainda não estava instalado nessa coleta.

## `cbv-prod`

```text
$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context cbv-prod get nodes -o wide
NAME                                             STATUS   ROLES    AGE   VERSION               INTERNAL-IP   EXTERNAL-IP    OS-IMAGE                             KERNEL-VERSION   CONTAINER-RUNTIME
gke-cbv-dw-gke-prod-airflow-pool-e7329056-9u1t   Ready    <none>   36d   v1.35.8-gke.1796000   10.20.0.72    136.115.97.2   Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context cbv-prod describe nodes | awk '/^Name:/ {print} /^Allocatable:/ {alloc=1; print; next} alloc && /^  / {print; next} alloc {alloc=0} /^Allocated resources:/ {used=1; print; next} used && NF {print; next} used {used=0}'
Name:               gke-cbv-dw-gke-prod-airflow-pool-e7329056-9u1t
Allocatable:
  cpu:                3920m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             13591688Ki
  pods:               110
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests          Limits
  --------           --------          ------
  cpu                1415m (36%)       8443m (215%)
  memory             4439185024 (31%)  8631Mi (65%)
  ephemeral-storage  0 (0%)            0 (0%)
  hugepages-1Gi      0 (0%)            0 (0%)
  hugepages-2Mi      0 (0%)            0 (0%)
Events:              <none>
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context cbv-prod get pods -A --no-headers | wc -l
21
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context cbv-prod top nodes
NAME                                             CPU(cores)   CPU(%)   MEMORY(bytes)   MEMORY(%)   
gke-cbv-dw-gke-prod-airflow-pool-e7329056-9u1t   536m         13%      4536Mi          34%         
exit=0
```

## `gke_cbv-dw-prod_us-central1-a_cbv-dw-gke-prod`

```text
$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context gke_cbv-dw-prod_us-central1-a_cbv-dw-gke-prod get nodes -o wide
NAME                                             STATUS   ROLES    AGE   VERSION               INTERNAL-IP   EXTERNAL-IP    OS-IMAGE                             KERNEL-VERSION   CONTAINER-RUNTIME
gke-cbv-dw-gke-prod-airflow-pool-e7329056-9u1t   Ready    <none>   36d   v1.35.8-gke.1796000   10.20.0.72    136.115.97.2   Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context gke_cbv-dw-prod_us-central1-a_cbv-dw-gke-prod describe nodes | awk '/^Name:/ {print} /^Allocatable:/ {alloc=1; print; next} alloc && /^  / {print; next} alloc {alloc=0} /^Allocated resources:/ {used=1; print; next} used && NF {print; next} used {used=0}'
Name:               gke-cbv-dw-gke-prod-airflow-pool-e7329056-9u1t
Allocatable:
  cpu:                3920m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             13591688Ki
  pods:               110
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests          Limits
  --------           --------          ------
  cpu                1415m (36%)       8443m (215%)
  memory             4439185024 (31%)  8631Mi (65%)
  ephemeral-storage  0 (0%)            0 (0%)
  hugepages-1Gi      0 (0%)            0 (0%)
  hugepages-2Mi      0 (0%)            0 (0%)
Events:              <none>
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context gke_cbv-dw-prod_us-central1-a_cbv-dw-gke-prod get pods -A --no-headers | wc -l
21
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context gke_cbv-dw-prod_us-central1-a_cbv-dw-gke-prod top nodes
NAME                                             CPU(cores)   CPU(%)   MEMORY(bytes)   MEMORY(%)   
gke-cbv-dw-gke-prod-airflow-pool-e7329056-9u1t   536m         13%      4536Mi          34%         
exit=0
```

## `gke_retize-dev_us-central1_retize-dev-gke`

```text
$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context gke_retize-dev_us-central1_retize-dev-gke get nodes -o wide
NAME                                      STATUS   ROLES    AGE     VERSION               INTERNAL-IP   EXTERNAL-IP      OS-IMAGE                             KERNEL-VERSION   CONTAINER-RUNTIME
gk3-retize-dev-gke-pool-1-252c84d2-0ziy   Ready    <none>   32d     v1.35.8-gke.1796000   10.0.0.8      34.133.197.173   Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
gk3-retize-dev-gke-pool-1-57bdd5ed-5a76   Ready    <none>   32d     v1.35.8-gke.1796000   10.0.0.41     34.173.66.197    Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
gk3-retize-dev-gke-pool-1-b8d774c1-8js8   Ready    <none>   6h43m   v1.35.8-gke.1796000   10.0.0.213    34.132.160.176   Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
gk3-retize-dev-gke-pool-1-ca7dc92f-2s5d   Ready    <none>   30h     v1.35.8-gke.1796000   10.0.0.211    34.31.226.54     Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
gk3-retize-dev-gke-pool-1-ca7dc92f-nq3p   Ready    <none>   32d     v1.35.8-gke.1796000   10.0.0.222    34.58.7.15       Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context gke_retize-dev_us-central1_retize-dev-gke describe nodes | awk '/^Name:/ {print} /^Allocatable:/ {alloc=1; print; next} alloc && /^  / {print; next} alloc {alloc=0} /^Allocated resources:/ {used=1; print; next} used && NF {print; next} used {used=0}'
Name:               gk3-retize-dev-gke-pool-1-252c84d2-0ziy
Allocatable:
  cpu:                7910m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             28927032Ki
  pods:               32
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests           Limits
  --------           --------           ------
  cpu                7557m (95%)        15180m (191%)
  memory             29620482304 (99%)  30700368384 (103%)
  ephemeral-storage  15460Mi (34%)      15460Mi (34%)
  hugepages-1Gi      0 (0%)             0 (0%)
  hugepages-2Mi      0 (0%)             0 (0%)
Name:               gk3-retize-dev-gke-pool-1-57bdd5ed-5a76
Allocatable:
  cpu:                7910m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             28927032Ki
  pods:               32
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests           Limits
  --------           --------           ------
  cpu                7065m (89%)        15230m (192%)
  memory             29553159040 (99%)  33791936k (114%)
  ephemeral-storage  1Gi (2%)           1Gi (2%)
  hugepages-1Gi      0 (0%)             0 (0%)
  hugepages-2Mi      0 (0%)             0 (0%)
Name:               gk3-retize-dev-gke-pool-1-b8d774c1-8js8
Allocatable:
  cpu:                7910m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             28927032Ki
  pods:               32
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests           Limits
  --------           --------           ------
  cpu                6904m (87%)        15230m (192%)
  memory             29620482304 (99%)  32482947584 (109%)
  ephemeral-storage  2148Mi (4%)        2148Mi (4%)
  hugepages-1Gi      0 (0%)             0 (0%)
  hugepages-2Mi      0 (0%)             0 (0%)
Name:               gk3-retize-dev-gke-pool-1-ca7dc92f-2s5d
Allocatable:
  cpu:                7910m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             28927032Ki
  pods:               32
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests           Limits
  --------           --------           ------
  cpu                5758m (72%)        13634m (172%)
  memory             27472998656 (92%)  29597266432 (99%)
  ephemeral-storage  9Gi (20%)          9Gi (20%)
  hugepages-1Gi      0 (0%)             0 (0%)
  hugepages-2Mi      0 (0%)             0 (0%)
Name:               gk3-retize-dev-gke-pool-1-ca7dc92f-nq3p
Allocatable:
  cpu:                7910m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             28927032Ki
  pods:               32
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests           Limits
  --------           --------           ------
  cpu                6804m (86%)        18840m (238%)
  memory             29620482304 (99%)  35197710848 (118%)
  ephemeral-storage  8592Mi (19%)       8592Mi (19%)
  hugepages-1Gi      0 (0%)             0 (0%)
  hugepages-2Mi      0 (0%)             0 (0%)
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context gke_retize-dev_us-central1_retize-dev-gke get pods -A --no-headers | wc -l
131
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context gke_retize-dev_us-central1_retize-dev-gke top nodes
NAME                                      CPU(cores)   CPU(%)   MEMORY(bytes)   MEMORY(%)   
gk3-retize-dev-gke-pool-1-252c84d2-0ziy   627m         7%       3317Mi          11%         
gk3-retize-dev-gke-pool-1-57bdd5ed-5a76   607m         7%       2457Mi          8%          
gk3-retize-dev-gke-pool-1-b8d774c1-8js8   328m         4%       2035Mi          7%          
gk3-retize-dev-gke-pool-1-ca7dc92f-2s5d   440m         5%       3224Mi          11%         
gk3-retize-dev-gke-pool-1-ca7dc92f-nq3p   512m         6%       4319Mi          15%         
exit=0
```

## `retize-dev-gke`

```text
$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context retize-dev-gke get nodes -o wide
NAME                                      STATUS   ROLES    AGE     VERSION               INTERNAL-IP   EXTERNAL-IP      OS-IMAGE                             KERNEL-VERSION   CONTAINER-RUNTIME
gk3-retize-dev-gke-pool-1-252c84d2-0ziy   Ready    <none>   32d     v1.35.8-gke.1796000   10.0.0.8      34.133.197.173   Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
gk3-retize-dev-gke-pool-1-57bdd5ed-5a76   Ready    <none>   32d     v1.35.8-gke.1796000   10.0.0.41     34.173.66.197    Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
gk3-retize-dev-gke-pool-1-b8d774c1-8js8   Ready    <none>   6h43m   v1.35.8-gke.1796000   10.0.0.213    34.132.160.176   Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
gk3-retize-dev-gke-pool-1-ca7dc92f-2s5d   Ready    <none>   30h     v1.35.8-gke.1796000   10.0.0.211    34.31.226.54     Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
gk3-retize-dev-gke-pool-1-ca7dc92f-nq3p   Ready    <none>   32d     v1.35.8-gke.1796000   10.0.0.222    34.58.7.15       Container-Optimized OS from Google   6.12.105+        containerd://2.2.7
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context retize-dev-gke describe nodes | awk '/^Name:/ {print} /^Allocatable:/ {alloc=1; print; next} alloc && /^  / {print; next} alloc {alloc=0} /^Allocated resources:/ {used=1; print; next} used && NF {print; next} used {used=0}'
Name:               gk3-retize-dev-gke-pool-1-252c84d2-0ziy
Allocatable:
  cpu:                7910m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             28927032Ki
  pods:               32
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests           Limits
  --------           --------           ------
  cpu                7557m (95%)        15180m (191%)
  memory             29620482304 (99%)  30700368384 (103%)
  ephemeral-storage  15460Mi (34%)      15460Mi (34%)
  hugepages-1Gi      0 (0%)             0 (0%)
  hugepages-2Mi      0 (0%)             0 (0%)
Name:               gk3-retize-dev-gke-pool-1-57bdd5ed-5a76
Allocatable:
  cpu:                7910m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             28927032Ki
  pods:               32
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests           Limits
  --------           --------           ------
  cpu                7065m (89%)        15230m (192%)
  memory             29553159040 (99%)  33791936k (114%)
  ephemeral-storage  1Gi (2%)           1Gi (2%)
  hugepages-1Gi      0 (0%)             0 (0%)
  hugepages-2Mi      0 (0%)             0 (0%)
Name:               gk3-retize-dev-gke-pool-1-b8d774c1-8js8
Allocatable:
  cpu:                7910m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             28927032Ki
  pods:               32
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests           Limits
  --------           --------           ------
  cpu                6904m (87%)        15230m (192%)
  memory             29620482304 (99%)  32482947584 (109%)
  ephemeral-storage  2148Mi (4%)        2148Mi (4%)
  hugepages-1Gi      0 (0%)             0 (0%)
  hugepages-2Mi      0 (0%)             0 (0%)
Name:               gk3-retize-dev-gke-pool-1-ca7dc92f-2s5d
Allocatable:
  cpu:                7910m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             28927032Ki
  pods:               32
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests           Limits
  --------           --------           ------
  cpu                5758m (72%)        13634m (172%)
  memory             27472998656 (92%)  29597266432 (99%)
  ephemeral-storage  9Gi (20%)          9Gi (20%)
  hugepages-1Gi      0 (0%)             0 (0%)
  hugepages-2Mi      0 (0%)             0 (0%)
Name:               gk3-retize-dev-gke-pool-1-ca7dc92f-nq3p
Allocatable:
  cpu:                7910m
  ephemeral-storage:  47060071478
  hugepages-1Gi:      0
  hugepages-2Mi:      0
  memory:             28927032Ki
  pods:               32
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests           Limits
  --------           --------           ------
  cpu                6804m (86%)        18840m (238%)
  memory             29620482304 (99%)  35197710848 (118%)
  ephemeral-storage  8592Mi (19%)       8592Mi (19%)
  hugepages-1Gi      0 (0%)             0 (0%)
  hugepages-2Mi      0 (0%)             0 (0%)
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context retize-dev-gke get pods -A --no-headers | wc -l
131
exit=0

$ kubectl --cache-dir=.local/kubectl-cache --request-timeout=15s --context retize-dev-gke top nodes
NAME                                      CPU(cores)   CPU(%)   MEMORY(bytes)   MEMORY(%)   
gk3-retize-dev-gke-pool-1-252c84d2-0ziy   627m         7%       3317Mi          11%         
gk3-retize-dev-gke-pool-1-57bdd5ed-5a76   607m         7%       2457Mi          8%          
gk3-retize-dev-gke-pool-1-b8d774c1-8js8   328m         4%       2035Mi          7%          
gk3-retize-dev-gke-pool-1-ca7dc92f-2s5d   440m         5%       3224Mi          11%         
gk3-retize-dev-gke-pool-1-ca7dc92f-nq3p   512m         6%       4319Mi          15%         
exit=0
```

## Capacidade para a instalação de referência

Usamos `Allocatable − Requests`, não uso instantâneo de `top` nem `Limits`. Para a memória, `Ki × 1024 = bytes`. O alvo é **2.500m de CPU e 5–6 GB de memória**; nenhum deploy foi feito nesses clusters.

| Contexto | CPU livre | Memória livre | Cabe pelos requests? |
|---|---:|---:|---|
| `cbv-prod` | 3920m − 1415m = **2505m** | 13917888512 − 4439185024 = **9478703488 B** (8,828 GiB) | Sim, com 5m de margem na CPU. Não garante agendamento. |
| `gke_cbv-dw-prod_us-central1-a_cbv-dw-gke-prod` | 3920m − 1415m = **2505m** | 13917888512 − 4439185024 = **9478703488 B** (8,828 GiB) | Sim, com 5m de margem na CPU. Não garante agendamento. |
| `gke_retize-dev_us-central1_retize-dev-gke` | 39550m − 34088m = **5462m** | 148106403840 − 145887604608 = **2218799232 B** (2,066 GiB) | Não: memória abaixo de 5 GB. |
| `retize-dev-gke` | 39550m − 34088m = **5462m** | 148106403840 − 145887604608 = **2218799232 B** (2,066 GiB) | Não: memória abaixo de 5 GB. |

Aliases não são clusters adicionais. CBV tem um único nó; no Retize Dev a folga de memória por nó, na ordem da coleta, é 0,76 MiB, 64,97 MiB, 0,76 MiB, 2048,76 MiB, 0,76 MiB. Slots de pods, afinidade, taints e políticas não foram validados para um deploy.

**VERIFICADO**: comandos e resultados acima. **NÃO VERIFICADO**: capacidade dos dois clusters excluídos, por regra de escopo.
