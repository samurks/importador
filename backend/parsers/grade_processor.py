"""
grade_processor.py  v3
Detecta grades, gera produto simples + grade filhos.
Suporte a 3 modos de código:
  - "sequencial"  → gera 1, 2, 3, 4... automaticamente
  - "origem"      → usa o valor de uma coluna do arquivo original (garante unicidade)
  - "barras"      → usa o código de barras como código do produto simples
Padrão Unidade: "UN" quando não identificado.
Suporte a múltiplos arquivos via mesclar_dataframes().
"""

import re
from typing import Optional, Literal
import pandas as pd


# ── Regex de tamanho (no final do nome) ──────────────────────
REGEX_TAMANHO = re.compile(
    r'\s+(GGG|GG|XGG|XG|G[1-9]|PP|P|M|XL|XXL|XXXL|XS|S|L|PLUS\s*SIZE|PLUS'
    r'|\d{2}/\d{2}|\d{2})\s*$',
    re.IGNORECASE
)

ORDEM_TAMANHO = [
    "PP", "P", "XS", "S", "M", "G", "G1", "G2", "G3", "G4",
    "GG", "GGG", "XG", "XGG", "XL", "XXL", "XXXL", "L", "PLUS", "PLUS SIZE",
]

ModoCodigo = Literal["sequencial", "origem", "barras"]


def _peso_tamanho(t: str) -> int:
    t = str(t).upper().strip()
    try:
        return 1000 + int(t)
    except ValueError:
        pass
    try:
        return ORDEM_TAMANHO.index(t)
    except ValueError:
        return 999


def extrair_tamanho_do_nome(nome: str) -> Optional[str]:
    m = REGEX_TAMANHO.search(str(nome).strip())
    return m.group(1).strip().upper() if m else None


def nome_base(nome: str) -> str:
    return REGEX_TAMANHO.sub("", str(nome).strip()).strip()


class _Sequencial:
    def __init__(self, inicio: int = 1):
        self._n = inicio - 1

    def proximo(self) -> str:
        self._n += 1
        return str(self._n)


class GradeProcessor:
    """
    Converte DataFrame(s) de produtos para o formato Velo.

    Parâmetros principais:
        modo_codigo: "sequencial" | "origem" | "barras"
        inicio_seq:  número inicial quando modo="sequencial" (default 1)
    """

    def processar(
        self,
        df: pd.DataFrame,
        col_nome:        str,
        col_codigo:      Optional[str],
        col_barras:      Optional[str],
        col_preco_venda: Optional[str],
        col_preco_custo: Optional[str] = None,
        col_estoque:     Optional[str] = None,
        col_grupo:       Optional[str] = None,
        col_unidade:     Optional[str] = None,
        col_ncm:         Optional[str] = None,
        col_obs:         Optional[str] = None,
        empresa_id:      int = 1,
        modo_codigo:     ModoCodigo = "sequencial",
        inicio_seq:      int = 1,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:

        seq    = _Sequencial(inicio_seq)
        usados: set[str] = set()
        produtos_simples: list[dict] = []
        itens_grade:      list[dict] = []

        # Agrupar por código de origem
        if col_codigo and col_codigo in df.columns:
            chave_series = df[col_codigo].astype(str).str.strip()
            grupos = df.groupby(chave_series, sort=False)
        else:
            df = df.copy()
            df["_idx_g"] = range(len(df))
            grupos = df.groupby("_idx_g", sort=False)

        for chave_orig, grupo in grupos:
            grupo = grupo.copy()
            grupo["_tamanho"] = grupo[col_nome].apply(extrair_tamanho_do_nome)
            tem_grade = grupo["_tamanho"].notna().any() and len(grupo) > 1

            cod_simples = self._gerar_codigo(
                grupo, str(chave_orig), col_barras, modo_codigo, seq, usados
            )

            if tem_grade:
                linha_pai = grupo[grupo["_tamanho"].isna()]
                if len(linha_pai) == 0:
                    linha_pai = grupo.iloc[[0]]
                linha_pai = linha_pai.iloc[0]
                nome_prod = nome_base(str(linha_pai[col_nome]))[:60]

                produtos_simples.append(self._mk_simples(
                    linha_pai, nome_prod, cod_simples,
                    col_barras, col_preco_venda, col_preco_custo,
                    col_estoque, col_grupo, col_unidade, col_ncm, col_obs
                ))

                filhos = grupo[grupo["_tamanho"].notna()].copy()
                filhos = filhos.sort_values("_tamanho", key=lambda s: s.map(_peso_tamanho))
                for _, row in filhos.iterrows():
                    itens_grade.append(self._mk_grade(
                        row, str(row["_tamanho"]).upper().strip(), cod_simples,
                        col_barras, col_preco_venda, col_preco_custo,
                        col_estoque, empresa_id
                    ))
            else:
                linha = grupo.iloc[0]
                nome_prod = str(linha[col_nome]).strip()[:60]
                produtos_simples.append(self._mk_simples(
                    linha, nome_prod, cod_simples,
                    col_barras, col_preco_venda, col_preco_custo,
                    col_estoque, col_grupo, col_unidade, col_ncm, col_obs
                ))

        return pd.DataFrame(produtos_simples), pd.DataFrame(itens_grade) if itens_grade else pd.DataFrame()

    # ── Geração de código ─────────────────────────────────────
    def _gerar_codigo(self, grupo, chave_orig, col_barras, modo, seq, usados) -> str:
        if modo == "sequencial":
            return seq.proximo()

        if modo == "barras":
            if col_barras and col_barras in grupo.columns:
                vals = grupo[col_barras].dropna().astype(str).str.strip()
                vals = vals[vals.isin(["", "nan"]) == False]
                if len(vals):
                    return self._unicificar(vals.iloc[0][:11], usados)
            return seq.proximo()

        # modo "origem"
        cod = str(chave_orig).strip()[:11]
        if not cod or cod in ("nan", "None", ""):
            return seq.proximo()
        return self._unicificar(cod, usados)

    def _unicificar(self, cod: str, usados: set) -> str:
        if cod not in usados:
            usados.add(cod)
            return cod
        i = 2
        while f"{cod}_{i}" in usados:
            i += 1
        novo = f"{cod}_{i}"
        usados.add(novo)
        return novo

    # ── Construtores de linha ─────────────────────────────────
    def _mk_simples(
        self, row, nome_prod, cod_simples,
        col_barras, col_preco_venda, col_preco_custo,
        col_estoque, col_grupo, col_unidade, col_ncm, col_obs
    ) -> dict:
        return {
            "Código":               cod_simples,
            "Código de Barras":     self._val(row, col_barras),
            "Descrição do Produto": nome_prod,
            "Referência":           cod_simples,
            "Preço Custo":          self._decimal(row, col_preco_custo),
            "Preço Venda":          self._decimal(row, col_preco_venda),
            "Grupo":                self._val(row, col_grupo, ""),
            "NCM":                  self._val(row, col_ncm, ""),
            "Qtd. Em Estoque":      self._decimal(row, col_estoque) or "0",
            "Observação":           self._val(row, col_obs, ""),
            "Unidade":              self._val(row, col_unidade) or "UN",
            "Ativo":                "1",
            "Balança":              "0",
            "Balança Checkout":     "0",
        }

    def _mk_grade(
        self, row, tamanho, cod_simples,
        col_barras, col_preco_venda, col_preco_custo,
        col_estoque, empresa_id
    ) -> dict:
        return {
            "ProdutoId":  cod_simples,
            "EmpresaId":  str(empresa_id),
            "Coluna":     tamanho,
            "TipoColuna": "Tamanho",
            "Linha":      "",
            "TipoLinha":  "",
            "CodBarras":  self._val(row, col_barras, ""),
            "Qtd":        self._decimal(row, col_estoque) or "0",
            "PrecoCusto": self._decimal(row, col_preco_custo) or "0",
            "PrecoVenda": self._decimal(row, col_preco_venda) or "0",
            "QtdMin":     "0",
        }

    def _val(self, row, col, default="") -> str:
        if col is None:
            return default
        v = row.get(col, default)
        if v is None or str(v).strip() in ("", "nan", "None"):
            return default
        return str(v).strip()

    def _decimal(self, row, col) -> str:
        v = self._val(row, col, "0")
        v = v.replace(",", ".").replace("R$", "").replace(" ", "")
        try:
            return str(round(float(v), 2))
        except ValueError:
            return "0"


# ─────────────────────────────────────────────────────────────
#  Mesclagem de múltiplos DataFrames
# ─────────────────────────────────────────────────────────────
def mesclar_dataframes(
    dfs: list[pd.DataFrame],
    estrategia: Literal["empilhar", "colunas_comuns"] = "empilhar",
) -> pd.DataFrame:
    """
    Combina múltiplos DataFrames.
      "empilhar"       → concatena tudo (colunas ausentes viram NaN)
      "colunas_comuns" → mantém só colunas presentes em todos os arquivos
    """
    if not dfs:
        raise ValueError("Nenhum DataFrame para mesclar.")
    if len(dfs) == 1:
        return dfs[0]

    if estrategia == "colunas_comuns":
        cols = set(dfs[0].columns)
        for df in dfs[1:]:
            cols &= set(df.columns)
        if not cols:
            raise ValueError("Nenhuma coluna em comum entre os arquivos enviados.")
        return pd.concat([df[sorted(cols)] for df in dfs], ignore_index=True)

    return pd.concat(dfs, ignore_index=True)


# ─────────────────────────────────────────────────────────────
#  Utilitários de limpeza
# ─────────────────────────────────────────────────────────────
def limpar_documento(valor: str) -> str:
    if not valor or str(valor).strip() in ("", "nan", "None"):
        return ""
    digits = re.sub(r"\D", "", str(valor))
    if len(digits) == 11 and digits.startswith("0"):
        return f"CPF{digits}"
    return digits


def limpar_telefone(valor: str) -> str:
    if not valor or str(valor).strip() in ("", "nan", "None"):
        return ""
    return re.sub(r"\D", "", str(valor))


def normalizar_binario(valor, default: int = 0) -> str:
    if valor is None or str(valor).strip() in ("", "nan", "None"):
        return str(default)
    s = str(valor).strip().upper()
    if s in ("1", "S", "SIM", "YES", "Y", "TRUE", "T", "ATIVO", "ATIVA"):
        return "1"
    if s in ("0", "N", "NAO", "NÃO", "NO", "FALSE", "F", "INATIVO"):
        return "0"
    try:
        return "1" if int(float(s)) >= 1 else "0"
    except (ValueError, TypeError):
        return str(default)


def normalizar_decimal(valor: str) -> str:
    if not valor or str(valor).strip() in ("", "nan", "None"):
        return ""
    s = str(valor).strip().replace("R$", "").replace(" ", "").replace(",", ".")
    try:
        return str(round(float(s), 2))
    except ValueError:
        return ""