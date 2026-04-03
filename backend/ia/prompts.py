"""
prompts.py v3
- Prompts muito mais detalhados para forçar mapeamento correto
- Sem timeout (model decide quando terminar)
- Instruções específicas para cada coluna do Velo
- Detecta estrutura de categorias hierárquicas
- Simples Nacional sempre 1 por padrão
"""

from models.schemas import (
    SCHEMA_CLIENTES_FORNECEDORES, SCHEMA_PRODUTOS_SIMPLES,
    SCHEMA_CONTAS_PAGAR, SCHEMA_CONTAS_RECEBER,
)

# ── Valores padrão globais ────────────────────────────────────
VALORES_PADRAO = {
    "Ativo":            "1",
    "Isento I.E.":      "1",
    "Simples Nacional": "1",   # sempre 1
    "Balança":          "0",
    "Balança Checkout": "0",
    "Cliente":          "1",
    "Fornecedor":       "0",
    "EmpresaId":        "1",
    "TipoColuna":       "Tamanho",
    "Unidade":          "UN",
}

# ── Dicionário de sinônimos por campo Velo ────────────────────
SINONIMOS_CAMPOS = {
    # Clientes/Fornecedores
    "Código":                   ["id", "codigo", "cod", "id_cliente", "id_fornecedor", "id_pessoa", "num", "numero"],
    "Nome/Razão Social":        ["nome", "razao_social", "nome_completo", "name", "razaosocial", "empresa", "cliente"],
    "Apelido/Fantasia":         ["apelido", "fantasia", "nome_fantasia", "alias", "nomefantasia"],
    "CPF/CNPJ":                 ["cpf", "cnpj", "cpf_cnpj", "documento", "doc", "cpfcnpj"],
    "RG/IM":                    ["rg", "rgie", "inscricao_municipal", "im"],
    "CNH/IE":                   ["ie", "inscricao_estadual", "cnh"],
    "Isento I.E.":              ["isento", "isento_ie", "isentoie"],
    "Simples Nacional":         ["simples", "simples_nacional", "mei", "simplesNacional"],
    "Data Nascimento/Fundação": ["data_nascimento", "nascimento", "data_fundacao", "fundacao", "aniversario"],
    "Telefone":                 ["telefone", "fone", "tel", "phone", "telefone1"],
    "Celular":                  ["celular", "cel", "mobile", "whatsapp", "celular1"],
    "E-mail":                   ["email", "e_mail", "mail", "correio"],
    "CEP":                      ["cep", "zip", "codigo_postal"],
    "Logradouro":               ["logradouro", "rua", "endereco", "address", "street"],
    "Número":                   ["numero", "num", "number", "numero_endereco"],
    "Complemento":              ["complemento", "comp", "complement"],
    "Bairro":                   ["bairro", "district", "neighborhood"],
    "Cidade":                   ["cidade", "municipio", "city"],
    "Estado":                   ["estado", "uf", "state"],
    "Observação":               ["observacao", "obs", "nota", "note", "anotacao"],
    "Data Cadastro":            ["data_cadastro", "cadastro", "dt_cadastro", "created_at", "criado_em"],
    "Hora Cadastro":            ["hora_cadastro", "hora", "time"],

    # Produtos
    "Descrição do Produto":     ["nome", "descricao", "produto", "name", "description", "titulo", "title"],
    "Referência":               ["referencia", "ref", "sku", "reference", "cod_ref"],
    "Código de Barras":         ["codigo_barras", "ean", "barcode", "gtin", "codigobarras", "cod_barras"],
    "Preço Venda":              ["preco", "preco_venda", "valor_venda", "price", "venda", "valor"],
    "Preço Custo":              ["custo", "preco_custo", "valor_custo", "cost", "custo_produto"],
    "Marca":                    ["marca", "brand", "fabricante", "manufacturer"],
    "Grupo":                    ["grupo", "categoria", "category", "group", "departamento", "categoria_filho"],
    "Código Grupo Tributário":  ["grupo_tributario", "codigo_tributario", "tributario"],
    "NCM":                      ["ncm", "ncm_id", "codigo_ncm"],
    "CEST":                     ["cest", "cest_id"],
    "Qtd. Em Estoque":          ["estoque", "qtd", "quantidade", "stock", "qty", "estoque_atual"],
    "Unidade":                  ["unidade", "un", "tipo_un", "unidade_venda", "unit"],
    "Ativo":                    ["ativo", "status", "active", "habilitado", "disponivel"],
    "Peso":                     ["peso", "weight", "peso_liquido", "peso_bruto"],

    # Contas
    "Código da Pessoa":         ["id_pessoa", "id_cliente", "cod_cliente", "pessoa_id", "cliente_id"],
    "Código da Empresa":        ["empresa_id", "id_empresa", "empresa"],
    "Valor":                    ["valor", "vlr", "value", "montante", "total"],
    "Valor em Aberto":          ["valor_aberto", "saldo", "valor_pendente", "aberto"],
    "Data da Emissão":          ["data_emissao", "emissao", "data_abertura", "criado"],
    "Data de Vencimento":       ["vencimento", "data_vencimento", "dt_venc", "due_date"],
    "Data de Recebimento":      ["data_recebimento", "recebimento", "data_pagamento", "paid_at"],
    "Descrição":                ["descricao", "historico", "discriminacao", "obs", "note"],
    "Documento":                ["documento", "doc", "numero_doc", "nf", "nota_fiscal"],
    "Valor Quitado":            ["valor_pago", "quitado", "pago", "paid"],
}


def _gerar_lista_campos(schema: dict) -> str:
    linhas = []
    for nome, regra in schema.items():
        obrig  = "OBRIGATÓRIO" if regra.obrigatorio else "opcional"
        tipo   = regra.tipo
        chars  = f", máx {regra.max_chars} chars" if regra.max_chars else ""
        padrao = VALORES_PADRAO.get(nome)
        pad_str = f", PADRÃO='{padrao}' quando vazio" if padrao else ""
        sinonimos = SINONIMOS_CAMPOS.get(nome, [])
        sin_str = f"\n    Sinônimos: {', '.join(sinonimos[:8])}" if sinonimos else ""
        linhas.append(f"  • \"{nome}\" ({obrig}, {tipo}{chars}{pad_str}){sin_str}")
    return "\n".join(linhas)


def prompt_mapear_colunas(
    tipo: str,
    colunas_origem: list[str],
    amostra: list[dict],
    empresa_id: int = 1,
    info_pivot: dict = None,
) -> str:

    schemas = {
        "clientes":         SCHEMA_CLIENTES_FORNECEDORES,
        "fornecedores":     SCHEMA_CLIENTES_FORNECEDORES,
        "produtos_simples": SCHEMA_PRODUTOS_SIMPLES,
        "contas_pagar":     SCHEMA_CONTAS_PAGAR,
        "contas_receber":   SCHEMA_CONTAS_RECEBER,
    }
    schema = schemas.get(tipo, {})

    amostra_str = "\n".join(f"  Linha {i+1}: {row}" for i, row in enumerate(amostra[:8]))
    campos_str  = _gerar_lista_campos(schema)

    nota_pivot = ""
    if info_pivot and info_pivot.get("tem_pivot"):
        nota_pivot = f"""
## ATENÇÃO — ESTRUTURA ESPECIAL DETECTADA:
Este arquivo possui estrutura hierárquica de categorias.
Coluna "{info_pivot['col_tipo_cat']}" contém o TIPO de categoria (ex: MARCA, GRUPO, GENERO).
Coluna "{info_pivot['col_valor_cat']}" contém o VALOR da categoria (ex: CALVIN KLEIN, UNDERWEAR).
Quando TIPO = "MARCA" → o VALOR deve ser mapeado para "Marca".
Quando TIPO = "CATEGORIA" → o VALOR deve ser mapeado para "Grupo".
O sistema vai fazer o pivot automaticamente — você só precisa confirmar o mapeamento base.
"""

    instrucoes_tipo = _instrucoes_por_tipo(tipo, empresa_id)

    return f"""Você é especialista em migração de dados para o ERP Velo (sistema brasileiro de gestão).
Sua tarefa é mapear CADA coluna do arquivo legado para o campo correspondente no Velo.

## ENTIDADE ALVO: {tipo.upper().replace("_", " ")}

## CAMPOS DO VELO (destino):
{campos_str}

## COLUNAS DO ARQUIVO LEGADO (origem):
{', '.join(f'"{c}"' for c in colunas_origem)}

## AMOSTRA DOS DADOS (analise cuidadosamente):
{amostra_str}
{nota_pivot}
{instrucoes_tipo}

## REGRAS OBRIGATÓRIAS:
1. Mapeie TODAS as colunas — use null apenas se absolutamente impossível identificar.
2. Analise os DADOS da amostra, não só o nome da coluna.
3. Para campos com PADRÃO: se não houver coluna correspondente, retorne o valor padrão em "valores_padrao".
4. STATUS/ATIVO: "ATIVO"→1, "INATIVO"→0. Sempre busque coluna de status.
5. DATA: retorne apenas AAAA-MM-DD (sem hora). Se vier "2018-02-16 11:28:51", mapeia a parte da data.
6. HORA: retorne apenas HH:MM:SS separado da data.
7. NCM: remova pontos. "6206.90.00" → "62069000".
8. CPF/CNPJ: apenas dígitos. Se CPF começar com 0, prefixar "CPF".
9. Telefone/Celular: apenas dígitos.
10. Valores monetários: sem R$, ponto como decimal.
11. Simples Nacional é SEMPRE 1 por padrão.
12. Empresa ID é sempre {empresa_id}.

## RESPOSTA — retorne APENAS JSON válido, sem markdown, sem texto extra:
{{
  "mapeamento": {{
    "COLUNA_ORIGEM": "Campo Velo",
    "OUTRA_COLUNA": null
  }},
  "transformacoes": {{
    "COLUNA_ORIGEM": "descrição da transformação necessária"
  }},
  "campos_ausentes": ["Campo obrigatório sem correspondência"],
  "valores_padrao": {{
    "Campo Velo": "valor quando coluna ausente"
  }},
  "formato_data_detectado": "YYYY-MM-DD HH:MM:SS ou outro",
  "tem_estrutura_pivot": false,
  "confianca": 0.95
}}"""


def _instrucoes_por_tipo(tipo: str, empresa_id: int) -> str:
    if tipo == "produtos_simples":
        return f"""## INSTRUÇÕES ESPECÍFICAS — PRODUTOS:
- Procure coluna de NOME/DESCRICAO → "Descrição do Produto"
- Procure coluna de STATUS/ATIVO → "Ativo" (ATIVO=1, INATIVO=0)
- Procure coluna de NCM → remova pontos
- Procure coluna de UNIDADE/TIPO_UN → "Unidade" (padrão: UN)
- Procure coluna de DATA → extraia só a parte de data AAAA-MM-DD
- Procure coluna de HORA → extraia só HH:MM:SS
- Procure coluna de MARCA/BRAND → "Marca"
- Procure coluna de CATEGORIA/GRUPO → "Grupo"
- Empresa ID: {empresa_id}
- Ativo padrão: 1 (mesmo que "ATIVO" em texto)"""

    if tipo in ("clientes", "fornecedores"):
        return f"""## INSTRUÇÕES ESPECÍFICAS — CLIENTES/FORNECEDORES:
- Procure coluna de ID/CODIGO → "Código" (apenas números, máx 11)
- Procure coluna de CPF ou CNPJ → "CPF/CNPJ" (só dígitos)
- Procure colunas de TELEFONE e CELULAR separadas
- Procure coluna de DATA_CADASTRO → "Data Cadastro" (só AAAA-MM-DD)
- Simples Nacional padrão: 1
- Isento IE padrão: 1
- Empresa ID: {empresa_id}"""

    if tipo in ("contas_pagar", "contas_receber"):
        return f"""## INSTRUÇÕES ESPECÍFICAS — CONTAS:
- Procure coluna de ID cliente/pessoa → "Código da Pessoa"
- Procure coluna de VALOR → valor original da conta
- Procure coluna de VENCIMENTO → "Data de Vencimento" (AAAA-MM-DD)
- Procure coluna de DATA EMISSÃO → "Data da Emissão"
- Empresa ID: {empresa_id}"""

    return ""


def prompt_detectar_tipo_entidade(colunas: list[str], amostra: list[dict]) -> str:
    return f"""Analise as colunas e dados abaixo e identifique o tipo de entidade.

Colunas: {', '.join(f'"{c}"' for c in colunas)}
Amostra: {chr(10).join(f'  {row}' for row in amostra[:5])}

Tipos disponíveis:
- clientes (pessoas físicas ou jurídicas como clientes)
- fornecedores (pessoas como fornecedores)
- produtos_simples (produtos sem grade de tamanho/cor)
- produtos_grade (variações de produto por tamanho/cor)
- contas_pagar (contas a pagar, despesas)
- contas_receber (contas a receber, receitas)

DICAS:
- Se tem coluna de NOME e NCM/PRECO → produtos_simples
- Se tem CPF/CNPJ e TELEFONE → clientes
- Se tem VALOR e VENCIMENTO → contas_pagar ou contas_receber

Retorne APENAS JSON:
{{"tipo": "nome_do_tipo", "confianca": 0.0, "motivo": "justificativa em 1 linha"}}"""


def prompt_limpar_valor(campo_velo: str, valor_original: str, descricao: str) -> str:
    return f"""Transforme o valor para o campo "{campo_velo}" do sistema Velo.
Regra: {descricao}
Valor original: {valor_original}
Retorne APENAS o valor transformado. Se impossível, retorne null."""