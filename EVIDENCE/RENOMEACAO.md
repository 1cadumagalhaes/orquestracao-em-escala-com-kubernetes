# Renomeação — nome provisório nos registros

**Aviso válido para todos os arquivos de `EVIDENCE/`:** onde aparecer `/home/cadu/work/alura/5861-cnpj-intel`, leia como `/home/cadu/work/alura/orquestracao-em-escala-com-kubernetes`. O nome antigo era provisório; a renomeação foi decidida em 2026-12-03.

As saídas coladas nesses arquivos são literais do momento da captura e **não foram reescritas**: reescrever um log para trocar o caminho falsificaria a prova e mudaria o sha256 dos artefatos já aceitos. Scripts e guia calculam o caminho a partir da própria localização, então nada em código depende do nome.

- Nome antigo: `/home/cadu/work/alura/5861-cnpj-intel`
- Nome novo: `/home/cadu/work/alura/orquestracao-em-escala-com-kubernetes`
- Cluster kind: apagado antes do `mv` e recriado depois; nome `cnpj-intel-5861` inalterado.
- Kubeconfig: `.local/kind/kubeconfig` dentro do novo caminho.
- Decisão e consequências: [decisoes.md](decisoes.md), seção "Renomeação do repositório".

## Verificação pós-renomeação

```text
$ pwd
/home/cadu/work/alura/orquestracao-em-escala-com-kubernetes
$ kind get clusters
cnpj-intel-5861
$ kubectl config view --minify -o jsonpath='{.clusters[0].name}'   # kubeconfig do repo
kind-cnpj-intel-5861
$ curl -o /dev/null -w '%{http_code}' http://127.0.0.1:18080/
200
$ kubectl -n airflow exec deploy/cnpj-intel-5861-scheduler -c scheduler -- airflow version
3.4.0
```

O `up.sh` recusou uma vez antes de recriar o espelho: o bare local estava em `ad095fa` e o HEAD já era `7775cea`. O script passou a tratar o espelho como cache derivado (recria quando o SHA diverge), e a segunda execução imprimiu `Refreshing local bare mirror` e `Refreshing origin on <node>` antes de `Seeded committed GitDagBundle origin 7775cea…`.

**Observado, causa não isolada:** o run `git-bundle-smoke-final-034501` terminou `success`, mas o pod registrou `versions/ad095fa…` no `bundle_info`. As DAGs e o `src/` são idênticos entre `ad095fa` e `7775cea` (`git diff --stat ad095fa 7775cea -- dags src` vazio), então o conteúdo executado é o mesmo; por que o `bundle_version` ficou no commit anterior não foi investigado.
