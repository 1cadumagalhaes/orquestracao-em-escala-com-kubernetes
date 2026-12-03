# Renomeação — nome provisório nos registros

**Aviso válido para todos os arquivos de `EVIDENCE/`:** onde aparecer `/home/cadu/work/alura/5861-cnpj-intel`, leia como `/home/cadu/work/alura/orquestracao-em-escala-com-kubernetes`. O nome antigo era provisório; a renomeação foi decidida em 2026-12-03.

As saídas coladas nesses arquivos são literais do momento da captura e **não foram reescritas**: reescrever um log para trocar o caminho falsificaria a prova e mudaria o sha256 dos artefatos já aceitos. Scripts e guia calculam o caminho a partir da própria localização, então nada em código depende do nome.

- Nome antigo: `/home/cadu/work/alura/5861-cnpj-intel`
- Nome novo: `/home/cadu/work/alura/orquestracao-em-escala-com-kubernetes`
- Cluster kind: apagado antes do `mv` e recriado depois; nome `cnpj-intel-5861` inalterado.
- Kubeconfig: `.local/kind/kubeconfig` dentro do novo caminho.
- Decisão e consequências: [decisoes.md](decisoes.md), seção "Renomeação do repositório".
