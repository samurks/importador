"""
account_classifier.py  v5
- Classifica: a_receber | recebida | a_pagar | paga
- Divide arquivos de contas em múltiplos (limite 10 MB)
- Divide grade em múltiplos (limite 5 MB)
- Enriquece contas com nome/CPF do cliente via join
"""

import io, math, re
import pandas as pd
from typing import Optional

# ─────────────────────────────────────────────────────────────
#  Palavras-chave para classificação de contas
# ─────────────────────────────────────────────────────────────
KW_RECEBER = {
    "RECEBIMENTO","ENTRADA","ENTRADAS","VENDA","VENDAS","RECEITA",
    "RECEITAS","CRÉDITO","CREDITO","MENSALIDADE","DUPLICATA RECEBER",
}
KW_PAGAR = {
    "DESPESA","DESPESAS","SAÍDA","SAÍDAS","SAIDA","SAIDAS","COMPRA",
    "COMPRAS","FGTS","INSS","SALÁRIO","SALARIO","ALUGUEL","ÁGUA","AGUA",
    "LUZ","ENERGIA","TELEFONE","MANUTENÇÃO","MANUTENCAO","PUBLICIDADE",
    "FUNCIONÁRIOS","FUNCIONARIOS","MATERIAL","EXPEDIENTE","LIMPEZA",
    "CONSERVAÇÃO","CONSERVACAO","IMPOSTOS","TRIBUTOS","SIMPLES","DARF",
    "FORNECEDOR","FORNECEDORES","PAGAMENTO","PGTO","COSTUREIRA",
    "DIARISTA","MOTO","TAXA","TAXAS","HONORÁRIOS","HONORARIOS","SEGURO",
    "IPTU","RESCISÃO","RESCISAO","FÉRIAS","FERIAS","SALÁRIO","PRÓ-LABORE",
    "COMISSÃO","COMISSAO","CONSTRUÇÃO","INFORMÁTICA","EQUIPAMENTO",
    "BANCÁRIA","BANCARIO","CONTRIBUIÇÃO","SINDICAL","CORREIO","BOMBEIRO",
    "RETIRADA","ADIANTAMENTO","PASSES","ESCRITÓRIO","OUTROS DESPESAS",
    "OUTRAS DESPESAS","MONITORAMENTO","PLANO DE SAUDE","GPS","ACIA",
    "LICENÇA","OPERACIONAIS","ACRÉSCIMOS","DESCONTO","BAIXA DE CRÉDITO",
}

_NORM = str.maketrans(
    "ÀÁÂÃÄÈÉÊËÌÍÎÏÒÓÔÕÖÙÚÛÜÇàáâãäèéêëìíîïòóôõöùúûüç",
    "AAAAAEEEEIIIIOOOOOUUUUCaaaaaeeeeiiiiooooouuuuc"
)

def _normalizar(s: str) -> str:
    return s.upper().translate(_NORM)


def _score(plano: str) -> tuple:
    p = _normalizar(str(plano).strip())
    sr = sum(1 for kw in KW_RECEBER if kw in p)
    sp = sum(1 for kw in KW_PAGAR   if kw in p)
    return sr, sp


def classificar_linha_conta(row: dict) -> str:
    plano   = str(row.get("PLANO_CONTA", "") or "").strip()
    data_p  = str(row.get("DATA_PAGAMENTO", "") or "").strip()
    pagamento = str(row.get("pagamento", "") or "").strip()  # CONTAS_RECEBIDAS usa 'pagamento'

    pago = any(
        v not in ("", "nan", "None", "NaT", "0000-00-00", "00/00/0000")
        for v in [data_p, pagamento]
    )

    if not plano or plano.lower() in ("nan", "none"):
        return "recebida" if pago else "a_receber"

    sr, sp = _score(plano)
    if sr > sp:
        return "recebida" if pago else "a_receber"
    elif sp > sr:
        return "paga" if pago else "a_pagar"
    else:
        return "recebida" if pago else "a_receber"


def classificar_df_contas(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["_tipo_conta"] = df.apply(lambda r: classificar_linha_conta(r.to_dict()), axis=1)
    return df


def separar_contas(df: pd.DataFrame) -> dict:
    df = classificar_df_contas(df)
    result = {}
    for tipo in ["a_receber", "recebida", "a_pagar", "paga"]:
        sub = df[df["_tipo_conta"] == tipo].drop(columns=["_tipo_conta"])
        if not sub.empty:
            result[tipo] = sub.reset_index(drop=True)
    return result


LABELS_CONTA = {
    "a_receber": "Contas_a_Receber",
    "recebida":  "Contas_Recebidas",
    "a_pagar":   "Contas_a_Pagar",
    "paga":      "Contas_Pagas",
}

# ─────────────────────────────────────────────────────────────
#  Enriquecimento com pessoas
# ─────────────────────────────────────────────────────────────
def enriquecer_com_pessoas(
    df_contas:     pd.DataFrame,
    df_pessoas:    pd.DataFrame,
    col_id_conta:  str,
    col_id_pessoa: str,
    col_nome:      str,
    col_cpf:       Optional[str] = None,
) -> pd.DataFrame:
    red = df_pessoas[[col_id_pessoa, col_nome]].copy()
    red = red.rename(columns={col_id_pessoa: col_id_conta, col_nome: "Nome de Cliente"})

    if col_cpf and col_cpf in df_pessoas.columns:
        cpf_df = df_pessoas[[col_id_pessoa, col_cpf]].rename(
            columns={col_id_pessoa: col_id_conta, col_cpf: "CPF/CNPJ"}
        )
        red = red.merge(cpf_df, on=col_id_conta, how="left")

    df_c = df_contas.copy()
    df_c[col_id_conta] = df_c[col_id_conta].astype(str).str.strip()
    red[col_id_conta]  = red[col_id_conta].astype(str).str.strip()

    return df_c.merge(red, on=col_id_conta, how="left")


def detectar_arquivo_pessoas(dfs: list) -> tuple:
    """
    Dado uma lista de DataFrames, identifica qual é de pessoas e quais são de contas.
    Retorna (df_pessoas, [dfs_restantes]).
    """
    COLS_P = {"razao_social","nomerazaosocial","nome","fantasia","cpf","cnpj","cpfcnpj",
              "tipo_pessoa","nascimento","data_nascimento","bairro","logradouro"}
    COLS_C = {"valor_conta","vencimento_parcela","data_pagamento","plano_conta",
              "codconta","codpessoa","emissao_parcela","vencimento","pagamento"}

    melhor_idx, melhor_score = None, 0
    for i, df in enumerate(dfs):
        cols = {c.lower() for c in df.columns}
        score_p = len(cols & COLS_P)
        score_c = len(cols & COLS_C)
        if score_p >= 3 and score_p > score_c and score_p > melhor_score:
            melhor_idx, melhor_score = i, score_p

    if melhor_idx is None:
        return None, dfs

    return dfs[melhor_idx], [df for i, df in enumerate(dfs) if i != melhor_idx]


# ─────────────────────────────────────────────────────────────
#  Divisão por tamanho
# ─────────────────────────────────────────────────────────────
def estimar_linhas_max(df: pd.DataFrame, max_bytes: int = 5 * 1024 * 1024) -> int:
    """Exporta 100 linhas de amostra e extrapola."""
    amostra = df.head(min(100, len(df)))
    buf = io.BytesIO()
    try:
        import openpyxl
        wb = openpyxl.Workbook(write_only=True)
        ws = wb.create_sheet()
        ws.append(list(amostra.columns))
        for row in amostra.itertuples(index=False):
            ws.append([str(v) if v is not None else "" for v in row])
        wb.save(buf)
    except Exception:
        amostra.to_csv(buf, index=False)

    bpl = max(buf.tell() / max(len(amostra), 1), 50)
    return max(int(max_bytes / bpl), 200)


def dividir_em_chunks(df: pd.DataFrame, max_linhas: int) -> list:
    if len(df) <= max_linhas:
        return [df]
    n = math.ceil(len(df) / max_linhas)
    return [df.iloc[i*max_linhas:(i+1)*max_linhas].reset_index(drop=True)
            for i in range(n)]