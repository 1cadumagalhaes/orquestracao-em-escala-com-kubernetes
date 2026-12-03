ARG AIRFLOW_BASE=apache/airflow:3.4.0@sha256:6a4c781c1cc722250139fa804ccbec0b898d66e9070d432f9ae22dacae6d94d4
FROM ${AIRFLOW_BASE}

USER root
WORKDIR /opt/cnpj-build
COPY pyproject.toml uv.lock ./
RUN python -m pip install --no-cache-dir uv==0.8.22 \
    && uv export --locked --no-dev --no-emit-project --output-file /tmp/requirements.txt \
    && python -m pip install --no-cache-dir \
      --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.13.txt \
      -r /tmp/requirements.txt \
    && python -m pip uninstall -y uv \
    && rm -rf /opt/cnpj-build /tmp/requirements.txt

USER airflow
WORKDIR /opt/airflow
