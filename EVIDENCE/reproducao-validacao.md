# Reproduzir a validação estrita e o login local

> Nota: caminhos absolutos da máquina foram abreviados como `<repo>`/`<repo-antigo>`/`~`, e nomes de unidade do systemd perderam o prefixo do curso; o conteúdo das saídas foi preservado.

Do diretório `<repo-antigo>`, depois de `bash scripts/argo-up.sh` (gera o schema versionado do Workflow em cache):

```bash
export PATH="$HOME/.local/bin:$PATH"
mkdir -p .local/schemas
kubeconform -strict -summary -kubernetes-version 1.37.0 -cache .local/schemas \
  -schema-location default \
  -schema-location 'infra/keda/schemas/{{ .ResourceKind }}-{{ .Group }}-{{ .ResourceAPIVersion }}.json' \
  -schema-location '.local/argo/cache/schemas/{{ .ResourceKind }}.json' \
  infra/fundamentals/namespace.yaml infra/keda/workloads.yaml \
  infra/argo/executor-rbac.yaml infra/argo/workflow-smoke.yaml \
  infra/observability/prometheus.yaml
```

**VERIFICADO**:

```text
Summary: 25 resources found in 5 files - Valid: 25, Invalid: 0, Errors: 0, Skipped: 0
exit=0
```

## Airflow: senha local de uma linha

O bootstrap gera a senha do usuário `admin` em `.local/airflow/secrets/admin-password`, em uma única linha (sem LF final), para uso em campo de senha. Na instalação que já estava ativa, foi retirada a quebra final e atualizados o Secret e a conta local. Nenhum valor foi impresso:

```text
$ bash -n scripts/airflow-up.sh && shellcheck scripts/airflow-up.sh
exit=0

$ uv run --no-project --offline python <remove trailing LF from local lab admin password>
admin password: 48 characters; no line break; value not printed
exit=0

$ kubectl create secret ... --from-file | kubectl apply -f -
secret/airflow-admin-auth configured
exit=0

$ kubectl exec -i scheduler -- airflow users reset-password (password from stdin)
User "admin" password reset successfully
exit=0

$ jq --rawfile password ... | curl -o /dev/null http://127.0.0.1:18080/auth/token
HTTP 201
exit=0
```

**VERIFICADO**: a credencial gerada sem LF funciona no endpoint de autenticação do Airflow local. Todos os comandos Kubernetes acima usaram o kubeconfig local e `--context kind-cnpj-intel-5861`. O corpo da resposta, que contém o token, foi descartado.

## Varredura de segredos em arquivos candidatos ao Git

A varredura comparou os valores em 10 arquivos privados com o conteúdo retornado por `git ls-files -z -co --exclude-standard`, sem imprimir valores ou conteúdo dos arquivos.

```text
35 files; 10 secret files compared; files containing any generated value: 0
exit=0
```
