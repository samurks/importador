"""
Schemas de validação baseados nos templates reais do sistema Velo.
Cada schema define: campos, obrigatoriedade, limites e regras de formatação.
"""

from dataclasses import dataclass, field
from typing import Optional, List


# ─────────────────────────────────────────────
#  CLIENTES / FORNECEDORES
# ─────────────────────────────────────────────
@dataclass
class CampoSchema:
    nome_velo: str          # Nome exato da coluna no template Velo
    obrigatorio: bool
    tipo: str               # str | int | float | date | time | binary
    max_chars: Optional[int] = None
    max_decimais: Optional[int] = None
    descricao: str = ""
    valores_validos: Optional[List] = None


SCHEMA_CLIENTES_FORNECEDORES = {
    "Código":                    CampoSchema("Código",                   True,  "int",   max_chars=11,
                                             descricao="Apenas números, até 11 chars. ID único do cliente."),
    "Nome/Razão Social":         CampoSchema("Nome/Razão Social",        True,  "str",   max_chars=60),
    "Apelido/Fantasia":          CampoSchema("Apelido/Fantasia",         False, "str",   max_chars=60),
    "CPF/CNPJ":                  CampoSchema("CPF/CNPJ",                 False, "str",
                                             descricao="Apenas números. Prefixar com 'CPF' se iniciar com 0."),
    "RG/IM":                     CampoSchema("RG/IM",                    False, "str",
                                             descricao="Apenas letras e números. Sem espaços e chars especiais."),
    "CNH/IE":                    CampoSchema("CNH/IE",                   False, "str"),
    "Isento I.E.":               CampoSchema("Isento I.E.",              True,  "binary",
                                             valores_validos=[0, 1]),
    "Simples Nacional":          CampoSchema("Simples Nacional",         True,  "binary",
                                             valores_validos=[0, 1]),
    "Data Nascimento/Fundação":  CampoSchema("Data Nascimento/Fundação", False, "date",
                                             descricao="Formato AAAA-MM-DD"),
    "Telefone":                  CampoSchema("Telefone",                 False, "str",   max_chars=10,
                                             descricao="Apenas números, sem código de país."),
    "Celular":                   CampoSchema("Celular",                  False, "str",   max_chars=11),
    "E-mail":                    CampoSchema("E-mail",                   False, "str",   max_chars=80),
    "CEP":                       CampoSchema("CEP",                      False, "str",   max_chars=8,
                                             descricao="Apenas números, sem hífen."),
    "Logradouro":                CampoSchema("Logradouro",               False, "str",   max_chars=150),
    "Número":                    CampoSchema("Número",                   False, "str",   max_chars=8),
    "Complemento":               CampoSchema("Complemento",              False, "str",   max_chars=50),
    "Bairro":                    CampoSchema("Bairro",                   False, "str",   max_chars=50),
    "Referência":                CampoSchema("Referência",               False, "str",   max_chars=50),
    "Cidade":                    CampoSchema("Cidade",                   False, "str",   max_chars=50,
                                             descricao="Sem acentos e chars especiais."),
    "Estado":                    CampoSchema("Estado",                   False, "str",   max_chars=2,
                                             descricao="Sigla UF, 2 chars."),
    "Cliente":                   CampoSchema("Cliente",                  False, "binary", valores_validos=[0, 1]),
    "Fornecedor":                CampoSchema("Fornecedor",               False, "binary", valores_validos=[0, 1]),
    "Forn. de produto":          CampoSchema("Forn. de produto",         False, "binary", valores_validos=[0, 1]),
    "Forn. de serviço":          CampoSchema("Forn. de serviço",         False, "binary", valores_validos=[0, 1]),
    "Forn. Transp.":             CampoSchema("Forn. Transp.",            False, "binary", valores_validos=[0, 1]),
    "Observação":                CampoSchema("Observação",               False, "str",   max_chars=300),
    "Data Cadastro":             CampoSchema("Data Cadastro",            False, "date",  descricao="AAAA-MM-DD"),
    "Hora Cadastro":             CampoSchema("Hora Cadastro",            False, "time",  descricao="HH:MM:SS"),
}

OBRIGATORIOS_CLIENTES = [k for k, v in SCHEMA_CLIENTES_FORNECEDORES.items() if v.obrigatorio]


# ─────────────────────────────────────────────
#  PRODUTOS SIMPLES
# ─────────────────────────────────────────────
SCHEMA_PRODUTOS_SIMPLES = {
    "Código":                    CampoSchema("Código",                   True,  "int",   max_chars=11),
    "Código de Barras":          CampoSchema("Código de Barras",         False, "str",   max_chars=300,
                                             descricao="Múltiplos separados por vírgula. Até 13 chars cada."),
    "Descrição do Produto":      CampoSchema("Descrição do Produto",     True,  "str",   max_chars=60),
    "Referência":                CampoSchema("Referência",               False, "str",   max_chars=120),
    "Preço Custo":               CampoSchema("Preço Custo",              False, "float", max_chars=10, max_decimais=2,
                                             descricao="Sem R$. Decimais com vírgula."),
    "Preço Venda":               CampoSchema("Preço Venda",              True,  "float", max_chars=10, max_decimais=2),
    "Marca":                     CampoSchema("Marca",                    False, "str",   max_chars=80),
    "Grupo":                     CampoSchema("Grupo",                    False, "str",   max_chars=50),
    "Código Grupo Tributário":   CampoSchema("Código Grupo Tributário",  False, "int"),
    "NCM":                       CampoSchema("NCM",                      False, "str",   max_chars=8,
                                             descricao="Apenas números inteiros, até 8 chars."),
    "CEST":                      CampoSchema("CEST",                     False, "str",   max_chars=7,
                                             descricao="Prefixar com 'CEST' se iniciar com 0."),
    "Qtd. Em Estoque":           CampoSchema("Qtd. Em Estoque",          False, "float", max_chars=13),
    "Observação":                CampoSchema("Observação",               False, "str"),
    "Unidade":                   CampoSchema("Unidade",                  False, "str",   max_chars=3),
    "Balança":                   CampoSchema("Balança",                  False, "binary", valores_validos=[0, 1]),
    "Ativo":                     CampoSchema("Ativo",                    True,  "binary", valores_validos=[0, 1]),
    "Balança Checkout":          CampoSchema("Balança Checkout",         False, "binary", valores_validos=[0, 1]),
    "Data Cadastro":             CampoSchema("Data Cadastro",            False, "date"),
    "Hora Cadastro":             CampoSchema("Hora Cadastro",            False, "time"),
    "CSOSN":                     CampoSchema("CSOSN",                    False, "int",
                                             descricao="Deixar em branco se Código Tributário informado."),
    "Origem":                    CampoSchema("Origem",                   False, "int"),
    "Peso":                      CampoSchema("Peso",                     False, "float", max_chars=10),
    "Validade":                  CampoSchema("Validade",                 False, "int",   max_chars=4),
}

OBRIGATORIOS_PRODUTOS = [k for k, v in SCHEMA_PRODUTOS_SIMPLES.items() if v.obrigatorio]


# ─────────────────────────────────────────────
#  PRODUTOS DE GRADE
# ─────────────────────────────────────────────
SCHEMA_PRODUTOS_GRADE = {
    "Coluna":      CampoSchema("Coluna",     False, "str",  max_chars=50,
                               descricao="Característica da grade (ex: Azul). Obrig. se TipoColuna preenchido."),
    "CodBarras":   CampoSchema("CodBarras",  False, "str",  max_chars=300),
    "Linha":       CampoSchema("Linha",      False, "str",  max_chars=50,
                               descricao="Característica da grade (ex: G). Obrig. se TipoLinha preenchido."),
    "Qtd":         CampoSchema("Qtd",        False, "float", max_chars=13),
    "PrecoCusto":  CampoSchema("PrecoCusto", False, "float", max_chars=10, max_decimais=2),
    "PrecoVenda":  CampoSchema("PrecoVenda", False, "float", max_chars=10, max_decimais=2),
    "QtdMin":      CampoSchema("QtdMin",     False, "float", max_chars=13),
    "TipoColuna":  CampoSchema("TipoColuna", False, "str",  max_chars=50),
    "TipoLinha":   CampoSchema("TipoLinha",  False, "str",  max_chars=50),
    "ProdutoId":   CampoSchema("ProdutoId",  True,  "int",  max_chars=11,
                               descricao="ID do produto pai já cadastrado no Velo."),
    "EmpresaId":   CampoSchema("EmpresaId",  True,  "int",  max_chars=2,
                               descricao="Código da empresa no Velo (geralmente 1)."),
}


# ─────────────────────────────────────────────
#  CONTAS A PAGAR
# ─────────────────────────────────────────────
SCHEMA_CONTAS_PAGAR = {
    "Código da Pessoa":   CampoSchema("Código da Pessoa",  True,  "int",   max_chars=2),
    "Código da Empresa":  CampoSchema("Código da Empresa", True,  "int",   max_chars=2),
    "Descrição":          CampoSchema("Descrição",         False, "str",   max_chars=80),
    "Valor":              CampoSchema("Valor",             True,  "float", max_chars=10, max_decimais=2,
                                      descricao="Valor original da conta. Sem R$."),
    "Data da Emissão":    CampoSchema("Data da Emissão",   False, "date",  descricao="AAAA-MM-DD"),
    "Categoria":          CampoSchema("Categoria",         False, "str",   max_chars=80),
    "Documento":          CampoSchema("Documento",         False, "str",   max_chars=80),
    "Data de Vencimento": CampoSchema("Data de Vencimento",False, "date",  descricao="AAAA-MM-DD"),
}

OBRIGATORIOS_CP = [k for k, v in SCHEMA_CONTAS_PAGAR.items() if v.obrigatorio]


# ─────────────────────────────────────────────
#  CONTAS A RECEBER
# ─────────────────────────────────────────────
SCHEMA_CONTAS_RECEBER = {
    "Código da Pessoa":       CampoSchema("Código da Pessoa",       True,  "int",   max_chars=9),
    "Código da Empresa":      CampoSchema("Código da Empresa",      True,  "int",   max_chars=2),
    "Valor em Aberto":        CampoSchema("Valor em Aberto",        True,  "float", max_chars=10, max_decimais=2,
                                          descricao="Decimais com ponto."),
    "Data de Emissão":        CampoSchema("Data de Emissão",        False, "date"),
    "Data de Vencimento":     CampoSchema("Data de Vencimento",     False, "date"),
    "Data de Recebimento":    CampoSchema("Data de Recebimento",    False, "date",
                                          descricao="Deixar vazio se conta ainda em aberto."),
    "Descrição":              CampoSchema("Descrição",              False, "str",   max_chars=80),
    "Observação":             CampoSchema("Observação",             False, "str",   max_chars=300),
    "Documento":              CampoSchema("Documento",              False, "str",   max_chars=50),
    "Código de Barras":       CampoSchema("Código de Barras",       False, "str",   max_chars=13),
    "Valor Quitado":          CampoSchema("Valor Quitado",          False, "float", max_chars=10, max_decimais=2),
    "Multa (%)":              CampoSchema("Multa (%)",              False, "float", max_chars=5,  max_decimais=2),
    "Juros (%)":              CampoSchema("Juros (%)",              False, "float", max_chars=5,  max_decimais=2),
    "Carência Multa (dias)":  CampoSchema("Carência Multa (dias)",  False, "int",   max_chars=3),
    "Carência Juros (dias)":  CampoSchema("Carência Juros (dias)",  False, "int",   max_chars=3),
    "Nome de Cliente":        CampoSchema("Nome de Cliente",        False, "str",   max_chars=60),
    "CPF/CNPJ":               CampoSchema("CPF/CNPJ",              False, "str",
                                          descricao="Prefixar com 'CPF' se iniciar com 0."),
}

OBRIGATORIOS_CR = [k for k, v in SCHEMA_CONTAS_RECEBER.items() if v.obrigatorio]


# ─────────────────────────────────────────────
#  MAPEAMENTO MYSQL → SCHEMA VELO
#  (tabela pessoa do banco desktop)
# ─────────────────────────────────────────────
MYSQL_PESSOA_PARA_VELO_CLIENTE = {
    # campo MySQL           : campo Velo
    "PessoaId":              "Código",
    "NOMERAZAOSOCIAL":       "Nome/Razão Social",
    "NOMEFANTASIA":          "Apelido/Fantasia",
    "CPFCNPJ":               "CPF/CNPJ",
    "RGIE":                  "RG/IM",
    "TELEFONE":              "Telefone",
    "CELULAR":               "Celular",
    "EMAIL":                 "E-mail",
    "CEP":                   "CEP",
    "LOGRADOURO":            "Logradouro",
    "NUMERO":                "Número",
    "COMPLEMENTO":           "Complemento",
    "BAIRRO":                "Bairro",
    "MUNICIPIO":             "Cidade",
    "OBSERVACAO":            "Observação",
    "DATACADASTRO":          "Data Cadastro",
    "ISCLIENTE":             "Cliente",
    "ISFORNECEDOR":          "Fornecedor",
}

MYSQL_CONTASPR_PARA_VELO = {
    # campo MySQL                    : campo Velo CP/CR
    "PESSOAID":                       "Código da Pessoa",
    "VALOR":                          "Valor",
    "VENCIMENTO":                     "Data de Vencimento",
    "DATACADASTRO":                   "Data da Emissão",
    "DOCUMENTO":                      "Documento",
    "OBSERVACOES":                    "Descrição",
    "VALOR_JUROS":                    "Juros (%)",
    "VALOR_MULTA":                    "Multa (%)",
    "DATALIQUIDACAO":                 "Data de Recebimento",
    "VALOR_PAGO":                     "Valor Quitado",
}
