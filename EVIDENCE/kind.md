# kind desktop lane evidence

> Nota: caminhos absolutos da máquina foram abreviados como `<repo>`/`<repo-antigo>`/`~`, e nomes de unidade do systemd perderam o prefixo do curso; o conteúdo das saídas foi preservado.

## Tools and pinned image

Host: `x86_64` (Linux); Docker Engine `29.10.1`.

Installed under `~/.local/bin`:

- kind `v0.33.0` (`kind-linux-amd64`): SHA-256 `aee6151561422756b764a4ae28e7f44cda5af5a9eead3cc9985112b1de8d8e0d`, matched the official release `.sha256sum`.
- kubeconform `v0.7.0` (`kubeconform-linux-amd64.tar.gz`): SHA-256 `c31518ddd122663b3f3aa874cfe8178cb0988de944f29c74a0b9260920d115d`, matched the official release `CHECKSUMS`.
- ShellCheck `v0.11.0` (`shellcheck-v0.11.0.linux.x86_64.tar.xz`): SHA-256 `8c3be12b05d5c177a04c29e3c78ce89ac86f1595681cab149b65b97c4e227198`, matched the release asset SHA-256 published by GitHub.

`docker buildx imagetools inspect kindest/node:v1.37.0` reported official multi-platform index digest `sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`:

| Platform | Manifest digest |
|---|---|
| linux/amd64 | `sha256:1aac8018c42eb5d48fae5be507caaee789fc6d9b9b3f560359dd4157ac00d4f6` |
| linux/arm64 | `sha256:6a3345f517a7df05185c648f83d18d464f2a94ea4a69eaee39b7e1de02611e59` |

The kind config pins the index digest for both nodes. The host is x86_64; both native platform descriptors were checked.

## Configuration and safety

`infra/kind/kind-config.yaml` defines one control-plane and one worker, maps host `127.0.0.1:18080` to container port `30080`, and mounts the repository's `dags/` read-only at `/opt/course/dags` on each node. `scripts/kind-up.sh` generates the config under `.local/kind/` by replacing a placeholder with a JSON/YAML-quoted absolute dags path, so spaces in the repository path are preserved.

Cluster name is `cnpj-intel-5861`; kubeconfig is repo-local at `.local/kind/kubeconfig`. Both scripts set `KUBECONFIG` to that path before kind operations. Existing same-name clusters are reused/deleted only after verifying both nodes' read-only dags bind mount source matches this repository. `down.sh` removes only the repo-local kind kubeconfig/generated config plus the known repo-owned `.local/airflow/secrets/` and `.local/fundamentals/` generated-secret paths; it refuses symlinked paths. It leaves Docker's unrelated state and global contexts untouched.

The global `~/.kube/config` SHA-256 was `400f14557ff5c70cfd0ca7de39d00142321ee1ba144b6b5b52568cfedf3c3745` before and after cluster deletion; the final hash remained identical.

## Lifecycle and verification

During implementation, the first generated config failed parsing because the placeholder represented only the repository prefix rather than the full dags path; it was changed to a quoted full-path placeholder. The first post-recreate readiness check also observed the worker as `NotReady` and exited 1; `kubectl wait --for=condition=Ready nodes --all --timeout=5m` was added before the final check. The final create/delete/recreate cycle below passed.

- `scripts/kind-up.sh` — exit 0; created `cnpj-intel-5861`; both control-plane and worker reached `Ready` on Kubernetes `v1.37.0`.
- `scripts/down.sh` — exit 0; printed `Deleting kind cluster cnpj-intel-5861 owned by project repository <repo-antigo>`; deleted only `cnpj-intel-5861-worker` and `cnpj-intel-5861-control-plane`; removed the repo-local kind state and known generated-secret paths. Global kubeconfig hash unchanged.
- `scripts/kind-up.sh` — exit 0 after deletion; recreated the cluster; `kubectl wait --for=condition=Ready nodes --all --timeout=5m` reported both node conditions met; final `kubectl get nodes` showed 2/2 `Ready`.
- `KUBECONFIG=.local/kind/kubeconfig kind get clusters` output: `cnpj-intel-5861`.
- Docker inspect verified both nodes bind the repository `dags/` at `/opt/course/dags` with `RW=false`, and control-plane port mapping is `127.0.0.1:18080` -> `30080/tcp`.
- `bash -n scripts/kind-up.sh scripts/down.sh scripts/up.sh` — pass (3/3); `shellcheck scripts/kind-up.sh scripts/down.sh scripts/up.sh` — pass (3/3); `git diff --check` — pass.

Final state: cluster `cnpj-intel-5861` is UP with two Ready nodes. No application/workload was deployed by this lane; `scripts/up.sh` was not run because it also starts the independently owned Airflow lane.
