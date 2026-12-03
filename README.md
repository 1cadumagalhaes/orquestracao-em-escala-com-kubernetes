# CNPJ Intel — Alura 5861

Laboratório local **linux/amd64**: de um mês da base aberta de CNPJ da Receita a um mart de mercado em Parquet, com Airflow 3 e kind. Comece pelo [guia de gravação](GUIA.md).

- [`DESIGN.md`](DESIGN.md): contrato da CLI, grão e regras de qualidade.
- [`EVIDENCE/pipeline.md`](EVIDENCE/pipeline.md): prova do mês integral `2026-11` no desktop.
- [`EVIDENCE/airflow-cnpj.md`](EVIDENCE/airflow-cnpj.md): prova do ambiente Airflow e estado do DAG CNPJ.
- [`EVIDENCE/keda.md`](EVIDENCE/keda.md): demonstração local de escala `0 → 2 → 0`.

Use somente `.local/kind/kubeconfig` para Kubernetes. ZIPs, dados materializados e segredos gerados ficam em `.local/` e não devem ser publicados. No Apple Silicon, rode o kind via emulação ou numa máquina amd64.
