# CNPJ Intel

Laboratório local em linux/amd64. Lê um mês da base aberta de CNPJ da Receita e grava um mart de mercado em Parquet, com Airflow 3 e kind. Comece pelo [guia de gravação](GUIA.md).

- [`DESIGN.md`](DESIGN.md) traz o contrato da CLI, o grão e as regras de qualidade.
- [`EVIDENCE/pipeline.md`](EVIDENCE/pipeline.md) prova o mês integral `2026-11` no desktop.
- [`EVIDENCE/RENOMEACAO.md`](EVIDENCE/RENOMEACAO.md) registra o nome antigo do projeto. O caminho antigo continua em EVIDENCE porque as capturas são literais.
- [`EVIDENCE/airflow-3.4.0.md`](EVIDENCE/airflow-3.4.0.md) cobre o cold boot do kind, o chart 1.22.0, a migração e a UI.
- [`EVIDENCE/airflow-cnpj.md`](EVIDENCE/airflow-cnpj.md) mostra o GitDagBundle e um run mapeado com 8 pods no recorte real.
- [`EVIDENCE/keda.md`](EVIDENCE/keda.md) traz a fila PostgreSQL com dois jobs concluídos e o KEDA escalando de 0 para 2 pods e de volta para 0.
- [`EVIDENCE/observabilidade.md`](EVIDENCE/observabilidade.md) mostra a métrica do mart no Grafana e o alerta gravado em arquivo.
- [`EVIDENCE/escala-3.4.0.md`](EVIDENCE/escala-3.4.0.md) cobre o mês completo no kind, com 26 pods, tempos, memória e disco.
- [`EVIDENCE/escala-3.4.0-errata.md`](EVIDENCE/escala-3.4.0-errata.md) corrige a leitura do pico de disco e das duas tabelas de tempo.
- [`EVIDENCE/imagens-3.4.0.md`](EVIDENCE/imagens-3.4.0.md) mostra uma imagem de task com `uv` e explica por que o núcleo usa a oficial.
- [`EVIDENCE/verificacoes-3.4.0.md`](EVIDENCE/verificacoes-3.4.0.md) lista os comandos e as saídas de testes, lint e validação.
- [`EVIDENCE/saidas-literal.md`](EVIDENCE/saidas-literal.md) guarda os blocos crus, aula por aula, para o roteiro.

Use somente `.local/kind/kubeconfig` para Kubernetes. Os ZIPs, os dados materializados e os segredos gerados ficam em `.local/` e não devem ser publicados. No Apple Silicon, rode o kind via emulação ou use uma máquina amd64.
