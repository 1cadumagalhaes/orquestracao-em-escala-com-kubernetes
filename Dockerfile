ARG AIRFLOW_BASE=apache/airflow:3.1.8@sha256:740da888bf8367e75e6db8c8cd62c4d7b4e6744cdf0e9b53bf4467458f8dadab
FROM ${AIRFLOW_BASE}

USER root
WORKDIR /opt/cnpj-build
COPY pyproject.toml uv.lock ./
RUN python -m pip install --no-cache-dir uv==0.8.22 \
    && uv export --locked --no-dev --no-emit-project --output-file /tmp/requirements.txt \
    && python -m pip install --no-cache-dir -r /tmp/requirements.txt \
    && python -m pip uninstall -y uv \
    && rm -rf /opt/cnpj-build /tmp/requirements.txt

USER airflow
WORKDIR /opt/airflow
