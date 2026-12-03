# Integração — `down.sh` → zero → `up.sh`

**VERIFICADO** — execução no desktop x86_64. `kind get clusters` consulta o Docker local; os `test ! -e` confirmam a remoção dos arquivos indicados.

```text
$ sha256sum /home/cadu/.kube/config
400f14557ff5c70cfd0ca7de39d00142321ee1ba144b6b5b52568cfedf3c3745  /home/cadu/.kube/config
exit=0

$ bash scripts/down.sh
Deleting kind cluster cnpj-intel-5861 owned by project repository /home/cadu/work/alura/5861-cnpj-intel
Deleting cluster "cnpj-intel-5861" ...
Deleted nodes: ["cnpj-intel-5861-control-plane" "cnpj-intel-5861-worker"]
Removed repo-local generated secrets.
Removed repo-local kind kubeconfig and generated config only.
exit=0

$ kind get clusters
No kind clusters found.
exit=0

$ test \! -e /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig
exit=0

$ test \! -e .local/airflow/secrets/db-password
exit=0

$ bash scripts/up.sh
No kind clusters found.
Creating cluster "cnpj-intel-5861" ...
 • Ensuring node image (kindest/node:v1.37.0) 🖼️  ...
 ✓ Ensuring node image (kindest/node:v1.37.0) 🖼️
 • Preparing nodes 📦 📦   ...
 ✓ Preparing nodes 📦 📦 
 • Writing configuration 📜  ...
 ✓ Writing configuration 📜
 • Starting control-plane 🕹️  ...
 ✓ Starting control-plane 🕹️
 • Installing CNI 🔌  ...
 ✓ Installing CNI 🔌
 • Installing StorageClass 💾  ...
 ✓ Installing StorageClass 💾
 • Joining worker nodes 🚜  ...
 ✓ Joining worker nodes 🚜
 • Waiting ≤ 5m0s for control-plane = Ready ⏳  ...
 ✓ Waiting ≤ 5m0s for control-plane = Ready ⏳
 • Ready after 6s 💚
Set kubectl context to "kind-cnpj-intel-5861"
You can now use your cluster with:

kubectl cluster-info --context kind-cnpj-intel-5861 --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig

Not sure what to do next? 😅  Check out https://kind.sigs.k8s.io/docs/user/quick-start/
Set kubectl context to "kind-cnpj-intel-5861"
node/cnpj-intel-5861-control-plane condition met
node/cnpj-intel-5861-worker condition met
NAME                            STATUS   ROLES           AGE   VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                       KERNEL-VERSION             CONTAINER-RUNTIME
cnpj-intel-5861-control-plane   Ready    control-plane   26s   v1.37.0   172.22.0.2    <none>        Debian GNU/Linux 13 (trixie)   7.3.6-zen1-2-zen (amd64)   containerd://2.3.4
cnpj-intel-5861-worker          Ready    <none>          12s   v1.37.0   172.22.0.3    <none>        Debian GNU/Linux 13 (trixie)   7.3.6-zen1-2-zen (amd64)   containerd://2.3.4
Cluster cnpj-intel-5861 is Ready (2 nodes); kubeconfig: /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig
Release "cnpj-intel-5861" does not exist. Installing it now.
NAME: cnpj-intel-5861
LAST DEPLOYED: Wed Dec  2 22:05:38 2026
NAMESPACE: airflow
STATUS: deployed
REVISION: 1
DESCRIPTION: Install complete
TEST SUITE: None
[NOTES do chart omitidas: apresentam valores padrão que não são os Secrets deste laboratório]
deployment "cnpj-intel-5861-api-server" successfully rolled out
Airflow ready: http://127.0.0.1:18080 (NodePort 30080).
exit=0

$ kubectl --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n airflow get pods
NAME                                            READY   STATUS      RESTARTS      AGE
cnpj-intel-5861-api-server-7b46897864-ch5j2     1/1     Running     0             2m
cnpj-intel-5861-create-user-d986z               0/1     Completed   3 (35s ago)   2m
cnpj-intel-5861-dag-processor-d5f94b897-xjxbm   2/2     Running     0             2m
cnpj-intel-5861-postgresql-0                    1/1     Running     0             2m
cnpj-intel-5861-run-airflow-migrations-8nx6m    0/1     Completed   0             2m
cnpj-intel-5861-scheduler-547bd57747-f4596      2/2     Running     0             2m
cnpj-intel-5861-statsd-687ffdb557-v9r4r         1/1     Running     0             2m
cnpj-intel-5861-triggerer-0                     2/2     Running     0             2m
exit=0

$ kubectl --kubeconfig /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig --context kind-cnpj-intel-5861 -n airflow exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow version
2026-12-03T01:07:41.265857Z [info     ] setup plugin alembic.autogenerate.schemas [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:07:41.266009Z [info     ] setup plugin alembic.autogenerate.tables [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:07:41.266108Z [info     ] setup plugin alembic.autogenerate.types [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:07:41.266215Z [info     ] setup plugin alembic.autogenerate.constraints [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:07:41.266328Z [info     ] setup plugin alembic.autogenerate.defaults [alembic.runtime.plugins] loc=plugins.py:37
2026-12-03T01:07:41.266437Z [info     ] setup plugin alembic.autogenerate.comments [alembic.runtime.plugins] loc=plugins.py:37
/home/airflow/.local/lib/python3.12/site-packages/requests/__init__.py:113 RequestsDependencyWarning: urllib3 (2.6.3) or chardet (6.0.0.post1)/charset_normalizer (3.4.5) doesn't match a supported version!
/home/airflow/.local/lib/python3.12/site-packages/airflow/providers/common/compat/security/permissions.py:30 RemovedInAirflow4Warning: The airflow.security.permissions module is deprecated; please see https://airflow.apache.org/docs/apache-airflow/stable/security/deprecated_permissions.html
3.1.8
exit=0

$ curl -fsS --max-time 10 -o /dev/null -w $'HTTP %{http_code}\n' http://127.0.0.1:18080/
HTTP 200
exit=0

$ sha256sum /home/cadu/.kube/config
400f14557ff5c70cfd0ca7de39d00142321ee1ba144b6b5b52568cfedf3c3745  /home/cadu/.kube/config
exit=0

$ git remote -v
exit=0
```

## Segunda execução de `up.sh` sem apagar o cluster

A atualização reutilizou os mesmos nós e não exibiu as credenciais padrão das notas do chart (`--hide-notes`).

```text
$ timeout 90s bash scripts/up.sh
Reusing verified cluster cnpj-intel-5861 for /home/cadu/work/alura/5861-cnpj-intel
Set kubectl context to "kind-cnpj-intel-5861"
node/cnpj-intel-5861-control-plane condition met
node/cnpj-intel-5861-worker condition met
NAME                            STATUS   ROLES           AGE     VERSION   INTERNAL-IP   EXTERNAL-IP   OS-IMAGE                       KERNEL-VERSION             CONTAINER-RUNTIME
cnpj-intel-5861-control-plane   Ready    control-plane   8m8s    v1.37.0   172.22.0.2    <none>        Debian GNU/Linux 13 (trixie)   7.3.6-zen1-2-zen (amd64)   containerd://2.3.4
cnpj-intel-5861-worker          Ready    <none>          7m54s   v1.37.0   172.22.0.3    <none>        Debian GNU/Linux 13 (trixie)   7.3.6-zen1-2-zen (amd64)   containerd://2.3.4
Cluster cnpj-intel-5861 is Ready (2 nodes); kubeconfig: /home/cadu/work/alura/5861-cnpj-intel/.local/kind/kubeconfig
Release "cnpj-intel-5861" has been upgraded. Happy Helming!
NAME: cnpj-intel-5861
LAST DEPLOYED: Wed Dec  2 22:13:21 2026
NAMESPACE: airflow
STATUS: deployed
REVISION: 2
DESCRIPTION: Upgrade complete
TEST SUITE: None
deployment "cnpj-intel-5861-api-server" successfully rolled out
Airflow ready: http://127.0.0.1:18080 (NodePort 30080).
exit=0
```
