{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='compet_month'
) }}

SELECT
    compet_month,
    cnpj_basico,
    CASE
        WHEN min(natureza_juridica_codigo) IS NOT DISTINCT FROM max(natureza_juridica_codigo)
            THEN min(natureza_juridica_codigo)
        ELSE NULL
    END AS natureza_juridica_codigo,
    CASE
        WHEN min(porte_empresa_codigo) IS NOT DISTINCT FROM max(porte_empresa_codigo)
            THEN min(porte_empresa_codigo)
        ELSE NULL
    END AS porte_empresa_codigo,
    (
        min(natureza_juridica_codigo) IS DISTINCT FROM max(natureza_juridica_codigo)
        OR min(porte_empresa_codigo) IS DISTINCT FROM max(porte_empresa_codigo)
    ) AS empresa_conflito,
    count(*)::bigint AS registros_origem,
    max(loaded_at) AS loaded_at
FROM {{ ref('stg_empresas') }}
{% if is_incremental() %}
WHERE compet_month IN (
    SELECT src.compet_month
    FROM (
        SELECT compet_month, max(loaded_at) AS loaded_at
        FROM {{ ref('stg_empresas') }}
        GROUP BY compet_month
    ) AS src
    LEFT JOIN (
        SELECT compet_month, max(loaded_at) AS loaded_at
        FROM {{ this }}
        GROUP BY compet_month
    ) AS tgt
        ON src.compet_month = tgt.compet_month
    WHERE tgt.compet_month IS NULL
        OR src.loaded_at > tgt.loaded_at
)
{% endif %}
GROUP BY compet_month, cnpj_basico
