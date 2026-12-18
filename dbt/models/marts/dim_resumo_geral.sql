{{ config(materialized="table") }}

WITH estabelecimentos AS (
    SELECT
        compet_month,
        sum(estabelecimentos)::bigint AS estabelecimentos,
        sum(ativos)::bigint AS ativos,
        sum(conflitos_empresa)::bigint AS conflitos_empresa
    FROM {{ ref('dim_uf_resumo') }}
    GROUP BY compet_month
),

empresas AS (
    SELECT
        compet_month,
        count(*)::bigint AS empresas_distintas
    FROM {{ ref('int_empresas_consenso') }}
    GROUP BY compet_month
)

SELECT
    estabelecimentos.compet_month,
    estabelecimentos.estabelecimentos,
    estabelecimentos.ativos,
    estabelecimentos.conflitos_empresa,
    COALESCE(empresas.empresas_distintas, 0) AS empresas_distintas,
    round(
        100.0 * estabelecimentos.ativos / nullif(estabelecimentos.estabelecimentos, 0),
        2
    ) AS pct_ativos
FROM estabelecimentos
LEFT JOIN empresas USING (compet_month)
