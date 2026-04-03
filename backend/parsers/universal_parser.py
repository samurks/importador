"""
universal_parser.py  v5
Lê qualquer arquivo de backup:
  - XLSX / XLS (OLE2 binário via xlrd, HTML disfarçado de XLS via regex)
  - CSV (detecta encoding e delimitador automaticamente)
  - Arquivos de banco: .fdb .gdb .bak .mdf .dump .sql → encaminha ao db_connector
Casos especiais:
  - Header na linha 1 (linha 0 = índices numéricos)
  - Padding de espaços fixos (SQL Server export)
  - Datas em inglês (03-May-00, 28-Sep-16)
  - Aspas simples como placeholder de vazio
  - Encoding automático com chardet/fallback latin-1
"""

import io, re, sys, os, logging
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

# Extensões de banco de dados — tratadas pelo db_connector
DB_EXTENSIONS = {".fdb", ".gdb", ".bak", ".mdf", ".ldf", ".dump", ".sql", ".dmp"}

# Extensões de planilha
PLANILHA_EXT  = {".xlsx", ".xls", ".xlsm", ".xlsb"}
CSV_EXT       = {".csv", ".tsv", ".txt"}

# Formatos de data em inglês (ex: "03-May-00")
_DATA_INGLES  = re.compile(
    r"^\d{1,2}-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)-\d{2,4}$",
    re.IGNORECASE,
)


class UniversalParser:

    def __init__(self):
        self._libreoffice_path = self._detectar_libreoffice()

    # ── Ponto de entrada principal ──────────────────────────
    def parse(self, dados: bytes, nome_arquivo: str) -> pd.DataFrame:
        ext = os.path.splitext(nome_arquivo.lower())[1]

        if ext in DB_EXTENSIONS:
            raise ValueError(
                f"Arquivo de banco de dados '{nome_arquivo}' deve ser processado "
                "pelo módulo db_connector, não pelo parser universal."
            )

        if ext in PLANILHA_EXT:
            return self._ler_planilha(dados, nome_arquivo)

        if ext in CSV_EXT or ext == "":
            # Tenta planilha primeiro, depois CSV
            try:
                return self._ler_planilha(dados, nome_arquivo)
            except Exception:
                return self._ler_csv(dados, nome_arquivo)

        # Fallback: tenta tudo
        for metodo in [self._ler_planilha, self._ler_csv]:
            try:
                df = metodo(dados, nome_arquivo)
                if not df.empty:
                    return df
            except Exception:
                continue

        raise ValueError(f"Não foi possível ler o arquivo '{nome_arquivo}'.")

    # ── Planilha ────────────────────────────────────────────
    def _ler_planilha(self, dados: bytes, nome: str) -> pd.DataFrame:
        ext = os.path.splitext(nome.lower())[1]

        # XLS: tenta HTML primeiro (export de sistemas legados), depois OLE2
        if ext == ".xls":
            df = self._ler_xls_html(dados)
            if df is not None:
                return self._pos_processar(df, nome)
            return self._ler_xls_ole2(dados, nome)

        # XLSX / XLSM
        buf = io.BytesIO(dados)
        try:
            df = pd.read_excel(buf, dtype=str, engine="openpyxl")
        except Exception as e:
            raise ValueError(f"Erro ao ler planilha '{nome}': {e}")

        # Detecta header na linha 1 (linha 0 = números sequenciais 1..N)
        df = self._corrigir_header_offset(df)

        return self._pos_processar(df, nome)

    def _ler_xls_html(self, dados: bytes) -> Optional[pd.DataFrame]:
        """Lê XLS que é na verdade HTML (export de sistemas web)."""
        for enc in ["utf-8", "latin-1", "cp1252"]:
            try:
                txt = dados.decode(enc)
            except UnicodeDecodeError:
                continue
            if not re.search(r"<(table|html|tr|td)", txt, re.IGNORECASE):
                continue

            rows = re.findall(r"<tr[^>]*>(.*?)</tr>", txt, re.IGNORECASE | re.DOTALL)
            if not rows:
                return None

            parsed = []
            for row in rows:
                cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.IGNORECASE | re.DOTALL)
                cells = [re.sub(r"<[^>]+>", "", c).strip() for c in cells]
                # Corrige encoding utf-8 interpretado como latin-1
                cells = [self._fixar_encoding(c) for c in cells]
                parsed.append(cells)

            if not parsed:
                return None

            # Detecta linha de header
            headers = parsed[0]
            max_cols = max(len(r) for r in parsed)
            # Normaliza todas as linhas para o mesmo número de colunas
            data_rows = [r + [""] * (max_cols - len(r)) for r in parsed[1:]]
            headers   = headers + [f"col_{i}" for i in range(len(headers), max_cols)]

            df = pd.DataFrame(data_rows, columns=headers)
            # Remove linhas completamente vazias
            df = df[df.apply(lambda r: any(v.strip() for v in r.astype(str)), axis=1)]
            logger.info(f"XLS-HTML: {len(df)} linhas, {len(df.columns)} colunas")
            return df

        return None

    def _ler_xls_ole2(self, dados: bytes, nome: str) -> pd.DataFrame:
        """Lê XLS OLE2 real. Requer xlrd no ambiente do usuário."""
        try:
            import xlrd
            wb = xlrd.open_workbook(file_contents=dados)
            ws = wb.sheet_by_index(0)
            headers = [str(ws.cell_value(0, c)) for c in range(ws.ncols)]
            rows = []
            for r in range(1, ws.nrows):
                row = []
                for c in range(ws.ncols):
                    cell = ws.cell(r, c)
                    if cell.ctype == xlrd.XL_CELL_DATE:
                        import xlrd.xldate as xd
                        try:
                            dt = xd.xldate_as_datetime(cell.value, wb.datemode)
                            row.append(dt.strftime("%Y-%m-%d"))
                        except Exception:
                            row.append(str(cell.value))
                    else:
                        row.append(str(cell.value) if cell.value != "" else "")
                rows.append(row)
            df = pd.DataFrame(rows, columns=headers)
            return self._pos_processar(df, nome)
        except ImportError:
            raise ValueError(
                f"Arquivo XLS binário requer xlrd: pip install xlrd==2.0.1"
            )
        except Exception as e:
            raise ValueError(f"Erro ao ler XLS '{nome}': {e}")

    def _corrigir_header_offset(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Detecta se a linha 0 são números sequenciais (1, 2, 3...) e os headers
        reais estão na linha 0 do df (nome das colunas) enquanto a linha 0 dos dados
        é índices. Nesse caso, re-lê usando header=1.
        """
        if df.empty or len(df) < 2:
            return df

        # Verifica se os nomes das colunas parecem índices numéricos
        col_names = [str(c) for c in df.columns]
        numericos = sum(1 for c in col_names if re.match(r"^\d+$", c.strip()))
        if numericos > len(col_names) * 0.7:
            # Linha 0 dos dados são os headers reais
            novos_headers = df.iloc[0].astype(str).tolist()
            df = df.iloc[1:].reset_index(drop=True)
            df.columns = novos_headers
            logger.info("Header corrigido: linha 0 era índices, headers na linha 1")

        return df

    # ── CSV ─────────────────────────────────────────────────
    def _ler_csv(self, dados: bytes, nome: str) -> pd.DataFrame:
        # Detectar encoding
        enc = self._detectar_encoding(dados)
        try:
            texto = dados.decode(enc)
        except UnicodeDecodeError:
            texto = dados.decode("latin-1", errors="replace")

        # Detectar delimitador
        delim = self._detectar_delimitador(texto)

        df = pd.read_csv(io.StringIO(texto), sep=delim, dtype=str, low_memory=False)
        logger.info(f"CSV '{nome}': {len(df)} linhas, delim='{delim}', enc={enc}")
        return self._pos_processar(df, nome)

    # ── Pós-processamento comum ──────────────────────────────
    def _pos_processar(self, df: pd.DataFrame, nome: str) -> pd.DataFrame:
        df = df.copy()

        # Remove colunas completamente vazias
        df = df.dropna(how="all", axis=1)

        # Remove linhas completamente vazias
        df = df.dropna(how="all", axis=0)

        # Strip em todas as colunas string (remove padding fixo do SQL Server)
        for col in df.columns:
            if df[col].dtype == object:
                df[col] = df[col].apply(self._limpar_celula)

        # Normalizar nomes de colunas
        df.columns = [str(c).strip() for c in df.columns]

        df = df.reset_index(drop=True)
        logger.info(f"Parser '{nome}': {len(df)} linhas x {len(df.columns)} colunas")
        return df

    def _limpar_celula(self, v) -> str:
        if v is None:
            return ""
        s = str(v).strip()
        # Aspas simples/duplas como placeholder de vazio
        if s in ("'", '"', "''", '""', "None", "nan", "NaN", "NULL", "null"):
            return ""
        return s

    # ── Utilitários ─────────────────────────────────────────
    def _detectar_encoding(self, dados: bytes) -> str:
        try:
            import chardet
            result = chardet.detect(dados[:50000])
            enc    = result.get("encoding", "utf-8") or "utf-8"
            if enc.lower() in ("ascii", "windows-1252"):
                enc = "cp1252"
            return enc
        except ImportError:
            pass
        for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
            try:
                dados[:10000].decode(enc)
                return enc
            except UnicodeDecodeError:
                continue
        return "latin-1"

    def _detectar_delimitador(self, texto: str) -> str:
        linha = texto.split("\n")[0]
        contagens = {d: linha.count(d) for d in [";", ",", "\t", "|"]}
        return max(contagens, key=contagens.get)

    def _fixar_encoding(self, s: str) -> str:
        """Tenta corrigir texto com encoding incorreto (latin-1 vs utf-8)."""
        try:
            return s.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return s

    def _detectar_libreoffice(self) -> Optional[str]:
        import shutil
        for cmd in ["libreoffice", "soffice", "/usr/bin/libreoffice", "/usr/bin/soffice"]:
            if shutil.which(cmd):
                return shutil.which(cmd)
        return None

    def info_libreoffice(self) -> dict:
        return {
            "encontrado": self._libreoffice_path is not None,
            "caminho": self._libreoffice_path,
            "plataforma": sys.platform,
        }

    def amostra(self, df: pd.DataFrame, n: int = 8) -> list:
        sample = df.head(n).copy()
        result = []
        for _, row in sample.iterrows():
            d = {}
            for col in sample.columns:
                v = row[col]
                if v is not None and str(v) not in ("nan", "None", ""):
                    d[col] = str(v)
                else:
                    d[col] = None
            result.append(d)
        return result

    def colunas(self, df: pd.DataFrame) -> list:
        return list(df.columns)