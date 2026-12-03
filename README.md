# CNPJ Intel — Alura 5861

Laboratório local **linux/amd64**: de um mês da base aberta de CNPJ da Receita a um mart de mercado em Parquet, com Airflow 3 e kind. Comece pelo [guia de gravação](GUIA.md).

- [`DESIGN.md`](DESIGN.md): contrato da CLI, grão e regras de qualidade.
- [`EVIDENCE/pipeline.md`](EVIDENCE/pipeline.md): prova do mês integral `2026-11` no desktop.
- [`EVIDENCE/RENOMEACAO.md`](EVIDENCE/RENOMEACAO.md): o caminho antigo `5861-cnpj-intel` que aparece em EVIDENCE é registro histórico.
- [`EVIDENCE/airflow-3.4.0.md`](EVIDENCE/airflow-3.4.0.md): cold boot do kind, chart 1.22.0, migração e UI.
- [`EVIDENCE/airflow-cnpj.md`](EVIDENCE/airflow-cnpj.md): GitDagBundle e run mapeado com 8 pods no recorte real.
- [`EVIDENCE/keda.md`](EVIDENCE/keda.md): fila PostgreSQL com dois jobs concluídos e escala `0 → 2 → 0`.
- [`EVIDENCE/observabilidade.md`](EVIDENCE/observabilidade.md): métrica do mart no Grafana e alerta gravado em arquivo.
- [`EVIDENCE/escala-3.4.0.md`](EVIDENCE/escala-3.4.0.md): mês completo no kind, 26 pods, tempos, memória e disco.
- [`EVIDENCE/escala-3.4.0-errata.md`](EVIDENCE/escala-3.4.0-errata.md): leitura correta do pico de disco e das duas tabelas de tempo.
- [`EVIDENCE/imagens-3.4.0.md`](EVIDENCE/imagens-3.4.0.md): uma imagem de task com `uv`, por que o núcleo usa a oficial.
- [`EVIDENCE/verificacoes-3.4.0.md`](EVIDENCE/verificacoes-3.4.0.md): comandos e saídas de testes/lint/validação.
- [`EVIDENCE/saidas-literal.md`](EVIDENCE/saidas-literal.md): blocos crús, aula por aula, para o roteiro.

Use somente `.local/kind/kubeconfig` para Kubernetes. ZIPs, dados materializados e segredos gerados ficam em `.local/` e não devem ser publicados. No Apple Silicon, rode o kind via emulação ou numa máquina amd64.
