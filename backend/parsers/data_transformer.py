"""
data_transformer.py  v5
Transformações completas para todos os casos reais encontrados:
- Datas em inglês (03-May-00, 28-Sep-16)
- Header offset (linha 0 = índices numéricos)
- Padding de espaços fixos (SQL Server export)
- Aspas simples como placeholder de vazio
- Datas 0000-00-00 inválidas
- Cidade+UF juntos (ex: "Arapongas (PR)", "São Paulo - SP", "Curitiba/PR")
- Endereço completo concatenado
- Separação via IA (Ollama) para casos ambíguos
- TIPO_PESSOA: pf/pj/Cl/Fo/FU/CL/FO siglas e texto completo
- Transformação wide→long para PRODUTOS_GRADE (t01..t25 / q01..q25)
- Filtro de produtos por estoque (com lógica especial para grade)
"""

import re
import pandas as pd
from datetime import datetime
from typing import Optional

# ─────────────────────────────────────────────────────────────
#  String
# ─────────────────────────────────────────────────────────────
_VAZIOS = {"", "nan", "none", "null", "n/a", "na", "'", '"', "''", '""', "0000-00-00", "00/00/0000"}

def limpar_string(v, maxlen: int = None) -> str:
    if v is None:
        return ""
    s = str(v).strip()
    if s.lower() in _VAZIOS:
        return ""
    s = re.sub(r"\s{2,}", " ", s)
    return s[:maxlen] if maxlen else s


def limpar_ncm(v) -> str:
    if not v or str(v).strip().lower() in _VAZIOS:
        return ""
    return re.sub(r"\D", "", str(v))[:8]


# ─────────────────────────────────────────────────────────────
#  Data / Hora  — TODOS os formatos incluindo inglês
# ─────────────────────────────────────────────────────────────
_FORMATOS_DATA = [
    # Padrões ISO
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d",
    # BR
    "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
    "%d-%m-%Y", "%Y/%m/%d",
    # Inglês abreviado (03-May-00, 28-Sep-16)
    "%d-%b-%y", "%d-%b-%Y",
    # Americano
    "%m/%d/%Y", "%m/%d/%y",
    # Outros
    "%d.%m.%Y", "%Y%m%d",
]

_DATA_INGLES = re.compile(
    r"^\d{1,2}-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)-\d{2,4}$",
    re.IGNORECASE,
)


def formatar_data_curta(v) -> str:
    if v is None:
        return ""
    s = str(v).strip()
    if not s or s.lower() in _VAZIOS:
        return ""
    # Rejeita datas claramente inválidas
    if re.match(r"^0{4}", s) or s == "0000-00-00":
        return ""
    # Já no formato correto
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        try:
            dt = datetime.strptime(s, "%Y-%m-%d")
            if 1900 <= dt.year <= 2100:
                return s
        except ValueError:
            pass
        return ""
    # Tenta todos os formatos
    for fmt in _FORMATOS_DATA:
        try:
            dt = datetime.strptime(s, fmt)
            # Corrige anos de 2 dígitos: 00→2000, 99→1999
            if dt.year < 100:
                dt = dt.replace(year=dt.year + (2000 if dt.year <= 30 else 1900))
            if 1900 <= dt.year <= 2100:
                return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    # Extrai data de string longa
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    return m.group(1) if m else ""


def formatar_hora(v) -> str:
    if v is None or str(v).strip().lower() in _VAZIOS:
        return ""
    m = re.search(r"(\d{2}:\d{2}(:\d{2})?)", str(v))
    if m:
        t = m.group(1)
        return t if len(t) == 8 else t + ":00"
    return ""


# ─────────────────────────────────────────────────────────────
#  Valores monetários
# ─────────────────────────────────────────────────────────────
def formatar_currency(v) -> str:
    if v is None or str(v).strip().lower() in _VAZIOS:
        return ""
    s = str(v).strip().replace("R$", "").replace(" ", "")
    if "," in s and "." in s:
        # 1.234,56 → remove ponto de milhar, vírgula decimal
        if s.rindex(",") > s.rindex("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return str(round(float(s), 2))
    except ValueError:
        return ""


# ─────────────────────────────────────────────────────────────
#  Status → Ativo (binário)
# ─────────────────────────────────────────────────────────────
_ATIVOS   = {"1","ativo","ativa","active","s","sim","yes","y","true","habilitado","ja cliente","já cliente"}
_INATIVOS = {"0","inativo","inativa","inactive","n","nao","não","no","false","desabilitado"}

def status_para_ativo(v, default: str = "1") -> str:
    if v is None or str(v).strip().lower() in _VAZIOS:
        return default
    s = str(v).strip().lower()
    if s in _ATIVOS:   return "1"
    if s in _INATIVOS: return "0"
    try:
        return "1" if int(float(s)) >= 1 else "0"
    except (ValueError, TypeError):
        return default


# ─────────────────────────────────────────────────────────────
#  Documentos e telefones
# ─────────────────────────────────────────────────────────────
def limpar_cpfcnpj(v) -> str:
    if not v or str(v).strip().lower() in _VAZIOS:
        return ""
    digits = re.sub(r"\D", "", str(v))
    if not digits:
        return ""
    if len(digits) == 11 and digits.startswith("0"):
        return f"CPF{digits}"
    return digits


def limpar_telefone(v) -> str:
    if not v or str(v).strip().lower() in _VAZIOS:
        return ""
    digits = re.sub(r"\D", "", str(v))
    return digits if digits else ""


# ─────────────────────────────────────────────────────────────
#  Separação de Cidade + UF
# ─────────────────────────────────────────────────────────────
_UFs = {
    "AC","AL","AM","AP","BA","CE","DF","ES","GO","MA","MG","MS","MT",
    "PA","PB","PE","PI","PR","RJ","RN","RO","RR","RS","SC","SE","SP","TO"
}

# Padrões: "Arapongas (PR)", "São Paulo - SP", "Curitiba/PR", "Maringá PR"
_UF_PATTERNS = [
    re.compile(r"^(.*?)\s*\((\w{2})\)\s*$"),          # Cidade (UF)
    re.compile(r"^(.*?)\s*[-–/]\s*(\w{2})\s*$"),       # Cidade - UF  ou  Cidade/UF
    re.compile(r"^(.*?)\s+(\w{2})\s*$"),               # Cidade UF  (espaço simples)
]

def separar_cidade_uf(valor: str) -> tuple:
    """Retorna (cidade, uf). Se não encontrar UF, retorna (valor, "")."""
    if not valor or str(valor).strip().lower() in _VAZIOS:
        return "", ""
    s = str(valor).strip()
    for pat in _UF_PATTERNS:
        m = pat.match(s)
        if m:
            uf = m.group(2).upper()
            if uf in _UFs:
                return m.group(1).strip(), uf
    return s, ""


# ─────────────────────────────────────────────────────────────
#  Separação de Endereço completo
# ─────────────────────────────────────────────────────────────
_CEP_RE  = re.compile(r"\b(\d{5}-?\d{3})\b")
_NUM_RE  = re.compile(r",?\s*n[°º.]?\s*(\d+[\w/-]*)\s*$", re.IGNORECASE)
_NUM_RE2 = re.compile(r"\s+(\d+[\w/-]*)\s*$")
_SEPAR   = re.compile(r"\s*[,\-–;.]\s*")


def separar_endereco(valor: str) -> dict:
    """
    Tenta extrair logradouro, número, bairro e CEP de um campo concatenado.
    Ex: "RUA CAMBACICA , 875. JD. BANDEIRANTES ."  → logradouro + numero + bairro
    Ex: "RUA DAS FLORES, 123 - CENTRO - 86800-000" → todos os campos
    """
    vazio = {"logradouro": "", "numero": "", "bairro": "", "cep": ""}
    if not valor or str(valor).strip().lower() in _VAZIOS:
        return vazio

    s = str(valor).strip()
    result = {"logradouro": "", "numero": "", "bairro": "", "cep": ""}

    # Extrai CEP
    m_cep = _CEP_RE.search(s)
    if m_cep:
        result["cep"] = re.sub(r"\D", "", m_cep.group(1))
        s = s[:m_cep.start()].strip().rstrip("-,; ")

    # Divide por separadores comuns
    partes = [p.strip().strip(".").strip() for p in re.split(r"\s*[,\-–;]\s*|\.\s+", s)]
    partes = [p for p in partes if p]

    if len(partes) == 1:
        # Tenta extrair número do final
        for pat in [_NUM_RE, _NUM_RE2]:
            m = pat.search(partes[0])
            if m:
                result["numero"]     = m.group(1)
                result["logradouro"] = partes[0][:m.start()].strip()
                break
        else:
            result["logradouro"] = partes[0]
    elif len(partes) == 2:
        # Logradouro + número  OU  logradouro + bairro
        if re.match(r"^\d+[\w/-]*$", partes[1]):
            result["logradouro"] = partes[0]
            result["numero"]     = partes[1]
        else:
            result["logradouro"] = partes[0]
            result["bairro"]     = partes[1]
    elif len(partes) >= 3:
        result["logradouro"] = partes[0]
        if re.match(r"^\d+[\w/-]*$", partes[1]):
            result["numero"] = partes[1]
            result["bairro"] = partes[2]
        else:
            result["bairro"] = partes[-1]

    # Tenta extrair número embutido no logradouro
    if not result["numero"] and result["logradouro"]:
        for pat in [_NUM_RE, _NUM_RE2]:
            m = pat.search(result["logradouro"])
            if m:
                result["numero"]     = m.group(1)
                result["logradouro"] = result["logradouro"][:m.start()].strip()
                break

    return result


# ─────────────────────────────────────────────────────────────
#  TIPO_PESSOA → flags do Velo
# ─────────────────────────────────────────────────────────────
#  (cliente, fornecedor, forn_prod, forn_serv, forn_transp)
_MAPA_TIPO = {
    # Texto completo
    "cliente":        (1, 0, 0, 0, 0),
    "clientes":       (1, 0, 0, 0, 0),
    "fornecedor":     (0, 1, 0, 0, 0),
    "fornecedores":   (0, 1, 0, 0, 0),
    "funcionario":    (0, 0, 0, 0, 0),
    "funcionário":    (0, 0, 0, 0, 0),
    "transportadora": (0, 0, 0, 0, 1),
    "vendedor":       (0, 0, 0, 0, 0),
    "guia":           (1, 0, 0, 0, 0),
    # Siglas padrão
    "cl":  (1, 0, 0, 0, 0),
    "fo":  (0, 1, 0, 0, 0),
    "fu":  (0, 0, 0, 0, 0),
    "tr":  (0, 0, 0, 0, 1),
    "ve":  (0, 0, 0, 0, 0),
    "fn":  (0, 0, 0, 0, 0),
    "vd":  (0, 0, 0, 0, 0),
    "pf":  (1, 0, 0, 0, 0),   # pessoa física → tratar como cliente
    "pj":  (0, 1, 0, 0, 0),   # pessoa jurídica → tratar como fornecedor
    # Binário
    "1":   (1, 0, 0, 0, 0),
    "0":   (0, 0, 0, 0, 0),
    # Texto tipo situação
    "já cliente": (1, 0, 0, 0, 0),
    "ja cliente": (1, 0, 0, 0, 0),
}

_DEVE_IMPORTAR = {
    "cl","fo","tr","cliente","fornecedor","transportadora",
    "clientes","fornecedores","pf","pj","1",
    "já cliente","ja cliente",
}


def interpretar_tipo_pessoa(valor: str) -> dict:
    s = str(valor).strip().lower()
    flags = _MAPA_TIPO.get(s)
    if flags is None:
        # Busca parcial
        for k, v in _MAPA_TIPO.items():
            if k in s:
                flags = v
                break
    if flags is None:
        flags = (1, 0, 0, 0, 0)
    cl, fo, fp, fs, ft = flags
    return {
        "Cliente":           str(cl),
        "Fornecedor":        str(fo),
        "Forn. de produto":  str(fp),
        "Forn. de serviço":  str(fs),
        "Forn. Transp.":     str(ft),
    }


def deve_importar_pessoa(valor: str) -> bool:
    s = str(valor).strip().lower()
    return s in _DEVE_IMPORTAR or any(k in s for k in _DEVE_IMPORTAR)


# ─────────────────────────────────────────────────────────────
#  Pivot de categorias (estrutura com N linhas por produto)
# ─────────────────────────────────────────────────────────────
MAPA_CATEGORIA = {
    "MARCA": "Marca", "CATEGORIA": "Grupo", "GENERO": "_genero",
    "GÊNERO": "_genero", "ITENS": "_tipo_item", "COLEÇÃO": "_colecao",
    "COLECAO": "_colecao", "MODELO": "_modelo", "PADRONAGEM": "_padronagem",
    "SUBCATEGORIA": "_subcategoria", "COR": "_cor", "TAMANHO": "_tamanho_cat",
}


def pivotar_categorias(df, col_produto, col_tipo_cat, col_valor_cat) -> pd.DataFrame:
    df = df.copy()
    df.loc[:, "_cat_norm"] = (
        df[col_tipo_cat].astype(str).str.strip().str.upper()
        .str.normalize("NFKD").str.encode("ascii", errors="ignore").str.decode("ascii")
    )
    cats = set(MAPA_CATEGORIA.keys())
    df_f = df[df["_cat_norm"].isin(cats)].copy()
    if df_f.empty:
        df_f = df.copy()
        df_f.loc[:, "_cat_norm"] = df_f[col_tipo_cat].astype(str).str.strip().str.upper()

    pivot = (
        df_f.groupby([col_produto, "_cat_norm"])[col_valor_cat]
        .first().unstack("_cat_norm").reset_index()
    )
    pivot = pivot.rename(columns={k: v for k, v in MAPA_CATEGORIA.items() if k in pivot.columns})
    for col in ["Marca", "Grupo"]:
        if col not in pivot.columns:
            pivot[col] = ""
    return pivot


def detectar_estrutura_categorias(df: pd.DataFrame, colunas: list) -> Optional[dict]:
    candidatos = []
    for col in colunas:
        try:
            serie = df[col].dropna().astype(str)
            uniq  = serie.nunique()
            total = len(df)
            if 2 <= uniq <= 50 and uniq / total < 0.01:
                amostra = serie.str.strip().str.upper().unique().tolist()
                palavras = {"MARCA","CATEGORIA","GENERO","GÊNERO","GRUPO","TIPO",
                            "COLECAO","COLEÇÃO","MODELO","COR","TAMANHO"}
                overlap  = palavras & set(amostra)
                if overlap:
                    candidatos.append((col, len(overlap), amostra))
        except Exception:
            continue
    if not candidatos:
        return None
    candidatos.sort(key=lambda x: x[1], reverse=True)
    col_tipo = candidatos[0][0]
    idx = colunas.index(col_tipo)
    col_valor = colunas[idx + 1] if idx + 1 < len(colunas) else None
    col_produto = max(
        [c for c in colunas if c not in (col_tipo, col_valor)],
        key=lambda c: df[c].dropna().nunique(),
        default=None,
    )
    return {
        "tem_pivot": True,
        "col_produto": col_produto,
        "col_tipo_cat": col_tipo,
        "col_valor_cat": col_valor,
        "tipos_detectados": candidatos[0][2],
    } if col_produto and col_valor else None


# ─────────────────────────────────────────────────────────────
#  Transformação wide→long PRODUTOS_GRADE
# ─────────────────────────────────────────────────────────────
def grade_wide_to_long(
    df: pd.DataFrame,
    col_produto_id: str = "codigo",
    col_cod_barras: str = None,
    col_preco_venda: str = None,
    col_preco_custo: str = None,
    empresa_id: int = 1,
) -> pd.DataFrame:
    """
    Converte PRODUTOS_GRADE (wide: t01..t25, q01..q25)
    para formato long (uma linha por tamanho).
    Formato destino: Coluna, CodBarras, Qtd, PrecoCusto, PrecoVenda, TipoColuna, ProdutoId, EmpresaId
    """
    t_cols = sorted([c for c in df.columns if re.match(r"^t\d+$", c, re.IGNORECASE)])
    q_cols = sorted([c for c in df.columns if re.match(r"^q\d+$", c, re.IGNORECASE)])

    if not t_cols:
        # Fallback: procura colunas com nomes de tamanho
        return pd.DataFrame()

    rows = []
    for _, row in df.iterrows():
        prod_id    = str(row.get(col_produto_id, "")).strip()
        cod_barras = str(row.get(col_cod_barras, "")).strip() if col_cod_barras else ""
        preco_v    = formatar_currency(row.get(col_preco_venda, "")) if col_preco_venda else ""
        preco_c    = formatar_currency(row.get(col_preco_custo, "")) if col_preco_custo else ""

        for t_col, q_col in zip(t_cols, q_cols):
            tam = str(row.get(t_col, "")).strip()
            qtd = str(row.get(q_col, "0")).strip()
            if not tam or tam.lower() in ("nan", "none", ""):
                continue
            qtd = "0" if qtd.lower() in ("nan", "none", "") else qtd

            rows.append({
                "ProdutoId":  prod_id,
                "Coluna":     tam,
                "Linha":      "",
                "CodBarras":  cod_barras,
                "Qtd":        qtd,
                "PrecoCusto": preco_c,
                "PrecoVenda": preco_v,
                "QtdMin":     "",
                "TipoColuna": "Tamanho",
                "TipoLinha":  "",
                "EmpresaId":  str(empresa_id),
            })

    return pd.DataFrame(rows) if rows else pd.DataFrame()


# ─────────────────────────────────────────────────────────────
#  Filtro de produtos por estoque
# ─────────────────────────────────────────────────────────────
def filtrar_produtos_com_estoque(
    df_simples: pd.DataFrame,
    df_grade: pd.DataFrame,
    col_estoque_simples: str = "Qtd. Em Estoque",
    col_qtd_grade: str = "Qtd",
    col_produto_id_grade: str = "ProdutoId",
    col_codigo_simples: str = "Código",
) -> tuple:
    """
    Regras:
    - Produto simples sem grade: mantém se estoque > 0
    - Produto simples com grade: mantém se QUALQUER tamanho tiver Qtd > 0
    - Tamanhos individuais: TODOS são mantidos se o produto for mantido
    """
    def tem(v) -> bool:
        try:
            return float(str(v).replace(",", ".")) > 0
        except (ValueError, TypeError):
            return False

    df_s = df_simples.copy()
    df_g = df_grade.copy() if not df_grade.empty else pd.DataFrame()

    # IDs de produtos com estoque na grade
    ids_com_grade_estoque: set = set()
    if not df_g.empty and col_qtd_grade in df_g.columns and col_produto_id_grade in df_g.columns:
        df_g.loc[:, "_tem"] = df_g[col_qtd_grade].apply(tem)
        ids_com_grade_estoque = set(
            df_g.loc[df_g["_tem"], col_produto_id_grade].astype(str)
        )

    # Avalia cada produto simples
    if col_estoque_simples in df_s.columns:
        df_s.loc[:, "_est"] = df_s[col_estoque_simples].apply(tem)
    else:
        df_s.loc[:, "_est"] = False

    if col_codigo_simples in df_s.columns:
        df_s.loc[:, "_id_str"] = df_s[col_codigo_simples].astype(str)
        df_s.loc[:, "_manter"] = (
            df_s["_est"] |
            df_s["_id_str"].isin(ids_com_grade_estoque)
        )
        ids_mantidos = set(df_s.loc[df_s["_manter"], "_id_str"])
    else:
        df_s.loc[:, "_manter"] = df_s["_est"]
        ids_mantidos = set()

    df_s = df_s[df_s["_manter"]].drop(
        columns=["_est", "_id_str", "_manter"], errors="ignore"
    ).reset_index(drop=True)

    # Grade: mantém apenas itens de produtos mantidos
    if not df_g.empty and col_produto_id_grade in df_g.columns and ids_mantidos:
        df_g = df_g[
            df_g[col_produto_id_grade].astype(str).isin(ids_mantidos)
        ].drop(columns=["_tem"], errors="ignore").reset_index(drop=True)
    elif not df_g.empty:
        df_g = df_g.drop(columns=["_tem"], errors="ignore")

    return df_s, df_g


# ─────────────────────────────────────────────────────────────
#  Aplicar transformações Velo — campo a campo
# ─────────────────────────────────────────────────────────────
def _consolidar_colunas_duplicadas(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or not df.columns.duplicated().any():
        return df

    out = pd.DataFrame(index=df.index)
    for col in pd.unique(df.columns):
        bloco = df.loc[:, df.columns == col]
        if bloco.shape[1] == 1:
            out[col] = bloco.iloc[:, 0]
            continue

        bloco = bloco.copy()
        for i in range(bloco.shape[1]):
            serie = bloco.iloc[:, i]
            vazio = serie.isna() | serie.astype(str).str.strip().str.lower().isin(_VAZIOS)
            bloco.iloc[:, i] = serie.mask(vazio)

        out[col] = bloco.bfill(axis=1).iloc[:, 0].fillna("")

    return out


def aplicar_transformacoes_velo(df: pd.DataFrame, tipo: str) -> pd.DataFrame:
    df = _consolidar_colunas_duplicadas(df.copy())

    # Strip em tudo
    for i in range(df.shape[1]):
        serie = df.iloc[:, i]
        if serie.dtype == object:
            df.iloc[:, i] = serie.apply(limpar_string)

    if tipo in ("clientes", "fornecedores"):
        _transform_pessoas(df)

    elif tipo in ("produtos_simples", "produtos_grade"):
        _transform_produtos(df)

    elif tipo in ("contas_pagar", "contas_receber"):
        _transform_contas(df)

    return df


def _transform_pessoas(df: pd.DataFrame):
    if "CPFCNPJ" in df.columns:
        df.loc[:, "CPFCNPJ"] = df["CPFCNPJ"].apply(limpar_cpfcnpj)
    for col in ["Telefone", "Celular"]:
        if col in df.columns:
            df.loc[:, col] = df[col].apply(limpar_telefone)
    for col in ["Data Nascimento/Fundação", "Data Cadastro"]:
        if col in df.columns:
            df.loc[:, col] = df[col].apply(formatar_data_curta)
    if "Hora Cadastro" in df.columns:
        df.loc[:, "Hora Cadastro"] = df["Hora Cadastro"].apply(formatar_hora)

    # Cidade+UF: separa se vierem juntos
    if "Cidade" in df.columns:
        cuf = df["Cidade"].apply(separar_cidade_uf)
        df.loc[:, "Cidade"]  = cuf.apply(lambda x: limpar_string(x[0], 50))
        uf_vals              = cuf.apply(lambda x: x[1])
        if "Estado" not in df.columns or df["Estado"].fillna("").eq("").all():
            df.loc[:, "Estado"] = uf_vals

    # Campos binários com padrões
    _aplicar_binarios(df, {
        "Isento I.E.": "1", "Simples Nacional": "1",
        "Cliente": "1", "Fornecedor": "0",
        "Forn. de produto": "0", "Forn. de serviço": "0", "Forn. Transp.": "0",
    })


def _transform_produtos(df: pd.DataFrame):
    for col in ["Preço Venda", "Preço Custo"]:
        if col in df.columns:
            df.loc[:, col] = df[col].apply(formatar_currency)
    if "Qtd. Em Estoque" in df.columns:
        df.loc[:, "Qtd. Em Estoque"] = df["Qtd. Em Estoque"].apply(formatar_currency)
    if "NCM" in df.columns:
        df.loc[:, "NCM"] = df["NCM"].apply(limpar_ncm)
    if "Unidade" in df.columns:
        df.loc[:, "Unidade"] = df["Unidade"].apply(lambda v: limpar_string(v, 3) or "UN")
    if "Data Cadastro" in df.columns:
        df.loc[:, "Data Cadastro"] = df["Data Cadastro"].apply(formatar_data_curta)
    if "Hora Cadastro" in df.columns:
        df.loc[:, "Hora Cadastro"] = df["Hora Cadastro"].apply(formatar_hora)
    if "Código de Barras" in df.columns:
        df.loc[:, "Código de Barras"] = df["Código de Barras"].apply(lambda v: limpar_string(v, 300))
    _aplicar_binarios(df, {"Ativo": "1", "Balança": "0", "Balança Checkout": "0"})


def _transform_contas(df: pd.DataFrame):
    for col in ["Data de Emissão", "Data da Emissão", "Data de Vencimento",
                "Data de Recebimento", "Data Pagamento"]:
        if col in df.columns:
            df.loc[:, col] = df[col].apply(formatar_data_curta)
    for col in ["Valor", "Valor em Aberto", "Valor Quitado"]:
        if col in df.columns:
            df.loc[:, col] = df[col].apply(formatar_currency)
    if "CPF/CNPJ" in df.columns:
        df.loc[:, "CPF/CNPJ"] = df["CPF/CNPJ"].apply(limpar_cpfcnpj)


def _aplicar_binarios(df: pd.DataFrame, mapa: dict):
    for col, default in mapa.items():
        if col in df.columns:
            df.loc[:, col] = df[col].apply(lambda v, d=default: status_para_ativo(v, d))
        else:
            df[col] = default


# ─────────────────────────────────────────────────────────────
#  Código sequencial
# ─────────────────────────────────────────────────────────────
def aplicar_modo_codigo(df: pd.DataFrame, modo: str, inicio_seq: int) -> pd.DataFrame:
    df = df.copy()
    if modo == "sequencial":
        df.loc[:, "Código"] = [str(inicio_seq + i) for i in range(len(df))]
        return df

    # Modos que preservam o código original (origem / barras)
    if "Código" not in df.columns:
        df.loc[:, "Código"] = [str(inicio_seq + i) for i in range(len(df))]
        return df

    usados, novos, seq = set(), [], inicio_seq
    for v in df["Código"].astype(str):
        v = v.strip()[:11]
        if not v or v.lower() in ("nan", "none", ""):
            v = str(seq); seq += 1
        if v in usados:
            i = 2
            while f"{v}_{i}" in usados:
                i += 1
            v = f"{v}_{i}"
        usados.add(v); novos.append(v)

    df.loc[:, "Código"] = novos
    return df