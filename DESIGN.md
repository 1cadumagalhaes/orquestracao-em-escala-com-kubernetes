# Pipeline CNPJ local

Uso: `uv run cnpj-intel --root .local/receita --month 2026-11 {list,extract,silver,gold,mart,run}`. Extração/prata aceitam `--file Estabelecimentos1.zip`. `process_file(root, month, name)` é o primitivo puro por arquivo adequado ao mapeamento Airflow posterior.

`month` é validado como `YYYY-MM` de calendário e cada nome de arquivo precisa estar entre as 23 fontes conhecidas **antes** de qualquer interpolação em caminho, glob ou URL.

## Entrada e cache

Offline: coloque ZIPs originais em `raw/<YYYY-MM>/<name>.zip`. A seleção offline usa **apenas** o cache (nomes conhecidos presentes); a listagem online usa **apenas** o PROPFIND Depth 1 na pasta mensal, filtrado às 23 fontes (Empresas0–9, Estabelecimentos0–9, Cnaes/Municipios/Naturezas). Um cache parcial nunca é confundido com inventário completo, então um primeiro download interrompido pode ser retomado; `--offline` nunca toca a rede. `list`/`silver` offline sem cache falham com mensagem explícita.

CSV da Receita é Latin-1, `;`, sem cabeçalho. A extração infla um único membro seguro do ZIP em blocos, valida tamanho e CRC-32 do membro e transcreve Latin-1 → UTF-8 no staging (`decode('latin-1').encode('utf-8')`; ISO-8859-1 é stateless, então o limite de bloco é seguro). O motivo: o leitor Latin-1 nativo do DuckDB rejeita alguns arquivos reais da Receita (`Estabelecimentos8.zip` → `File is not latin-1 encoded`), enquanto `unzip | iconv | DuckDB UTF-8` lê as mesmas linhas. O DuckDB lê exclusivamente UTF-8, em modo VARCHAR, com `quote='"'` e `escape='"'` explícitos, sem `null_padding`/`ignore_errors`. Nada de arquivo integral em RAM Python. DuckDB limita memória a 2 GB, 2 threads e spill em `<root>/tmp`.

Erro de CSV vira `ValueError` com o número da linha (`Line: N`) e **sem** repetir a mensagem original do DuckDB, que pode citar a linha com PII. Falha de ZIP/CRC e data inválida não vazia também falham alto, sem descarte silencioso de registros.

## Prata tipada

Identificadores e códigos (CNPJ, CNAE, município, natureza, porte, situação) permanecem `VARCHAR`, preservando zeros à esquerda. `data_inicio_atividade` é a única coluna convertida para `DATE` (`strptime('%Y%m%d')`); vazio vira `NULL`, valor não vazio inválido falha. A projeção omite nomes, contatos e `cnae_fiscal_secundaria` (não usado a jusante). Cada arquivo grava Parquet em staging (staging velho é descartado) e troca o destino atomicamente.

## Gold

Grão estabelecimento (chave CNPJ completo), com `month` como coluna física `VARCHAR` e diretório `month=YYYY-MM`; leituras usam `hive_partitioning=false` para nunca inferir tipo por partição. Join com Empresas e as três referências; `empresa_vinculada` marca estabelecimento sem empresa correspondente, e a contagem de linhas de gold é conferida contra a prata de estabelecimentos (divergência é erro). Rótulos desconhecidos ficam `NULL`. Gold roda sobre os arquivos de prata existentes: parcial quando `silver --file` trouxe um subconjunto que inclua referências; completo só com as 23 fontes. Gold e mart imprimem linhas, tempo, bytes (e `unmatched`/`conflicts` no gold) no CLI; contagens reais são responsabilidade do coordenador.

### Empresa duplicada na prata

O snapshot real da Receita traz chaves de empresa repetidas (medido: 1 chave duplicada em 71.068.586 registros de Empresas), e um join direto multiplicaria linhas de estabelecimento. Por isso a prata de Empresas é **colapsada para uma linha por `cnpj_basico`** com regra de consenso determinística, sem descartar linha por ordem arbitrária e sem inventar valor:

- um atributo (`natureza_juridica_codigo`, `porte_empresa_codigo`) sobrevive quando todos os valores não nulos da chave concordam (`min = max`);
- se os valores não nulos divergem, o atributo vira `NULL` (ambíguo) — nunca um sorteio entre as linhas;
- duplicatas com atributos idênticos também colapsam e não são marcadas;
- `empresa_conflito` (BOOLEAN, `false` para estabelecimento sem empresa) marca as linhas de empresa cujos atributos divergiam, e o gold reporta `conflicts` = linhas de gold impactadas.

A prata permanece intocada (é cópia fiel do arquivo de origem); a agregação acontece no gold via `GROUP BY cnpj_basico` com `min`/`max`, que o DuckDB executa com spill sob o limite de 2 GB. As três tabelas de referência têm chave única, então o check `rows == source_rows` continua valendo como guarda de grão: qualquer multiplicação de linha falha alto em vez de inflar o gold.

## Mart

Conta estabelecimentos e ativos, com `empresas_distintas` exposta separadamente (não somar entre segmentos). Grain idêntico ao gold (inclui matriz/filial), então o número de grupos reflete essa dimensão. `EX` é classificado como `Exterior`, distinto das 27 UFs e de `Desconhecida` (UF ausente/desconhecida). Idade da situação é calculada a partir do `DATE` tipado, em anos completos até o último dia da competência (não por virada de ano). Nenhum campo de linha/PII é registrado em log.
