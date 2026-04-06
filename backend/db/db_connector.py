"""
db_connector.py  v5
Suporte a restauração e leitura de bancos:
  - Firebird  (.fdb / .gdb) via fdb ou firebird-driver
  - SQL Server (.bak / .mdf) via pyodbc + RESTORE DATABASE
  - PostgreSQL (.dump / .sql) via psycopg2 + pg_restore / psql
  - MySQL      (.sql / .dump) via mysql-connector-python

Fluxo:
  1. detect_type(arquivo) → "firebird" | "sqlserver" | "postgresql" | "mysql" | "sql_generico"
  2. DBConnector(config).restaurar(arquivo) → cria banco temporário
  3. DBConnector.listar_tabelas() → [NomeTabela, ...]
  4. DBConnector.ler_tabela(nome) → pd.DataFrame
  5. DBConnector.schema_completo() → dict com tabelas, colunas, PKs, FKs
  6. DBConnector.exportar_para_mysql(config_destino) → executa DDL+DML no MySQL alvo
"""

import os, re, io, logging, subprocess, tempfile, hashlib
from typing import Optional
import pandas as pd

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
#  Detecção de tipo
# ─────────────────────────────────────────────────────────────
# Assinaturas binárias
_MAGIC = {
    b"\xD0\xCF\x11\xE0":       "ole2",          # OLE2 container (MDF, BAK, FDB às vezes)
    b"RIFF":                    "riff",
    b"SQLite format 3":         "sqlite",
    b"\x01\x00\x00\x00":       "firebird_ods",   # Firebird ODS header
}

_SQL_KEYWORDS_MYSQL = [
    "ENGINE=InnoDB", "ENGINE=MyISAM", "AUTO_INCREMENT", "SET NAMES utf8",
    "/*!40101", "SET character_set",
]
_SQL_KEYWORDS_POSTGRES = [
    "COPY ", "pg_dump", "PostgreSQL", "CREATE SEQUENCE", "OWNER TO ",
    "\\\\.", "SET standard_conforming_strings",
]
_SQL_KEYWORDS_MSSQL = [
    "USE [", "GO\n", "NVARCHAR", "IDENTITY(", "NOCOUNT ON",
    "WITH (PAD_INDEX", "CLUSTERED INDEX",
]


# Mapeamento de tipo Velo → nome de tabela MySQL
_VELO_TABELAS_MYSQL = {
    "clientes":         "velo_clientes",
    "fornecedores":     "velo_clientes",
    "produtos_simples": "velo_produtos",
    "produtos_grade":   "velo_produtos_grade",
    "contas_pagar":     "velo_contas_pagar",
    "contas_receber":   "velo_contas_receber",
    "contas_recebidas": "velo_contas_recebidas",
    "a_pagar":          "velo_contas_pagar",
    "a_receber":        "velo_contas_receber",
    "recebida":         "velo_contas_recebidas",
    "paga":             "velo_contas_recebidas",
}


def detect_type(dados: bytes, nome_arquivo: str) -> str:
    ext  = os.path.splitext(nome_arquivo.lower())[1]
    head = dados[:512]

    # Por extensão
    if ext in (".fdb", ".gdb"):
        return "firebird"
    if ext in (".bak", ".mdf", ".ldf"):
        return "sqlserver"
    if ext in (".dump",):
        return "postgresql"

    # Por conteúdo SQL
    if ext in (".sql", ".txt", ""):
        try:
            txt = dados[:65536].decode("utf-8", errors="ignore")
            pg_score  = sum(1 for kw in _SQL_KEYWORDS_POSTGRES if kw in txt)
            my_score  = sum(1 for kw in _SQL_KEYWORDS_MYSQL    if kw in txt)
            ss_score  = sum(1 for kw in _SQL_KEYWORDS_MSSQL    if kw in txt)
            scores    = {"postgresql": pg_score, "mysql": my_score, "sqlserver": ss_score}
            melhor    = max(scores, key=scores.get)
            if scores[melhor] > 0:
                return melhor
        except Exception:
            pass
        return "sql_generico"

    # Por magic bytes
    for magic, tipo in _MAGIC.items():
        if head.startswith(magic):
            if tipo == "firebird_ods":
                return "firebird"
            if tipo == "ole2":
                # Pode ser MDF ou BAK do SQL Server
                return "sqlserver"

    return "desconhecido"


# ─────────────────────────────────────────────────────────────
#  Conector principal
# ─────────────────────────────────────────────────────────────
class DBConnector:
    """
    Abstrai conexão a diferentes SGBDs.
    Uso:
        conn = DBConnector(tipo="mysql", host="localhost", porta=3306,
                           usuario="root", senha="", banco="velo")
        conn.conectar()
        tabelas = conn.listar_tabelas()
        df = conn.ler_tabela("PESSOAS")
        schema = conn.schema_completo()
        conn.fechar()
    """

    def __init__(
        self,
        tipo:    str,
        host:    str  = "localhost",
        porta:   int  = None,
        usuario: str  = "root",
        senha:   str  = "",
        banco:   str  = "",
        arquivo: str  = None,   # Para Firebird / arquivos de backup
    ):
        self.tipo    = tipo.lower()
        self.host    = host
        self.porta   = porta or self._porta_padrao(tipo)
        self.usuario = usuario
        self.senha   = senha
        self.banco   = banco
        self.arquivo = arquivo
        self._conn   = None
        self._engine = None

    def _porta_padrao(self, tipo: str) -> int:
        return {"firebird": 3050, "sqlserver": 1433,
                "postgresql": 5432, "mysql": 3306}.get(tipo.lower(), 3306)

    # ── Conexão ──────────────────────────────────────────────
    def conectar(self):
        if self.tipo == "firebird":
            self._conn = self._conectar_firebird()
        elif self.tipo == "sqlserver":
            self._conn = self._conectar_sqlserver()
        elif self.tipo == "postgresql":
            self._conn = self._conectar_postgresql()
        elif self.tipo == "mysql":
            self._conn = self._conectar_mysql()
        else:
            raise ValueError(f"Tipo de banco não suportado: {self.tipo}")
        logger.info(f"Conectado ao banco {self.tipo}:{self.banco}")

    def _conectar_firebird(self):
        try:
            import fdb
            return fdb.connect(
                dsn=f"{self.host}/{self.porta}:{self.arquivo or self.banco}",
                user=self.usuario, password=self.senha,
                charset="UTF8",
            )
        except ImportError:
            try:
                from firebird.driver import connect
                return connect(
                    database=self.arquivo or f"{self.host}/{self.porta}:{self.banco}",
                    user=self.usuario, password=self.senha,
                )
            except ImportError:
                raise RuntimeError(
                    "Firebird requer: pip install fdb  ou  pip install firebird-driver"
                )

    def _conectar_sqlserver(self):
        try:
            import pyodbc
            drivers = [d for d in pyodbc.drivers() if "SQL Server" in d]
            driver  = drivers[0] if drivers else "SQL Server"
            conn_str = (
                f"DRIVER={{{driver}}};"
                f"SERVER={self.host},{self.porta};"
                f"DATABASE={self.banco};"
                f"UID={self.usuario};PWD={self.senha};"
                "TrustServerCertificate=yes;"
            )
            return pyodbc.connect(conn_str, timeout=30)
        except ImportError:
            raise RuntimeError("SQL Server requer: pip install pyodbc")

    def _conectar_postgresql(self):
        try:
            import psycopg2
            return psycopg2.connect(
                host=self.host, port=self.porta,
                user=self.usuario, password=self.senha,
                dbname=self.banco,
                connect_timeout=30,
            )
        except ImportError:
            raise RuntimeError("PostgreSQL requer: pip install psycopg2-binary")

    def _conectar_mysql(self):
        try:
            import mysql.connector
            return mysql.connector.connect(
                host=self.host, port=self.porta,
                user=self.usuario, password=self.senha,
                database=self.banco if self.banco else None,
                connect_timeout=30,
                charset="utf8mb4",
                use_unicode=True,
                autocommit=True,
            )
        except ImportError:
            raise RuntimeError("MySQL requer: pip install mysql-connector-python")

    def fechar(self):
        if self._conn:
            try: self._conn.close()
            except Exception: pass

    # ── Queries ──────────────────────────────────────────────
    def _query(self, sql: str, params=None) -> pd.DataFrame:
        cursor = self._conn.cursor()
        try:
            cursor.execute(sql, params or [])
            colunas = [desc[0] for desc in cursor.description]
            rows    = cursor.fetchall()
            return pd.DataFrame([list(r) for r in rows], columns=colunas)
        finally:
            cursor.close()

    def _execute(self, sql: str):
        cursor = self._conn.cursor()
        try:
            cursor.execute(sql)
            if self.tipo != "mysql":
                self._conn.commit()
        finally:
            cursor.close()

    # ── Listar tabelas ───────────────────────────────────────
    def listar_tabelas(self) -> list:
        sqls = {
            "firebird":   "SELECT RDB$RELATION_NAME FROM RDB$RELATIONS WHERE RDB$SYSTEM_FLAG=0",
            "sqlserver":  "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE='BASE TABLE'",
            "postgresql": "SELECT tablename FROM pg_tables WHERE schemaname='public'",
            "mysql":      f"SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA='{self.banco}'",
        }
        sql = sqls.get(self.tipo)
        if not sql:
            return []
        df = self._query(sql)
        return [str(r).strip() for r in df.iloc[:, 0].tolist()]

    # ── Ler tabela completa ──────────────────────────────────
    def ler_tabela(self, nome_tabela: str, limit: int = None) -> pd.DataFrame:
        sql = f'SELECT * FROM "{nome_tabela}"'
        if self.tipo == "mysql":
            sql = f"SELECT * FROM `{nome_tabela}`"
        if self.tipo == "sqlserver":
            sql = f"SELECT * FROM [{nome_tabela}]"
        if limit:
            if self.tipo in ("mysql", "postgresql"):
                sql += f" LIMIT {limit}"
            elif self.tipo == "sqlserver":
                sql = sql.replace("SELECT *", f"SELECT TOP {limit} *")
            elif self.tipo == "firebird":
                sql = sql.replace("SELECT *", f"SELECT FIRST {limit} *")
        try:
            return self._query(sql)
        except Exception as e:
            logger.warning(f"Erro ao ler tabela '{nome_tabela}': {e}")
            return pd.DataFrame()

    # ── Schema completo ──────────────────────────────────────
    def schema_completo(self) -> dict:
        """
        Retorna:
        {
          "tabelas": {
            "PESSOAS": {
              "colunas": [{"nome": "ID", "tipo": "INT", "pk": True, "nullable": False}, ...],
              "pks": ["ID"],
              "fks": [{"col": "CIDADE_ID", "ref_tabela": "CIDADES", "ref_col": "ID"}],
              "total_linhas": 8469
            }, ...
          }
        }
        """
        schema = {"tabelas": {}}
        tabelas = self.listar_tabelas()
        for tabela in tabelas:
            try:
                info = {
                    "colunas":      self._colunas_tabela(tabela),
                    "pks":          self._primary_keys(tabela),
                    "fks":          self._foreign_keys(tabela),
                    "total_linhas": self._contar_linhas(tabela),
                }
                schema["tabelas"][tabela] = info
            except Exception as e:
                logger.warning(f"Erro no schema de '{tabela}': {e}")
        return schema

    def _colunas_tabela(self, tabela: str) -> list:
        sqls = {
            "mysql": f"""
                SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE, COLUMN_KEY
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA='{self.banco}' AND TABLE_NAME='{tabela}'
                ORDER BY ORDINAL_POSITION
            """,
            "postgresql": f"""
                SELECT column_name, data_type, is_nullable,
                    CASE WHEN constraint_type='PRIMARY KEY' THEN 'PRI' ELSE '' END as column_key
                FROM information_schema.columns c
                LEFT JOIN (
                    SELECT kcu.column_name, tc.constraint_type
                    FROM information_schema.key_column_usage kcu
                    JOIN information_schema.table_constraints tc
                    ON kcu.constraint_name=tc.constraint_name
                    WHERE kcu.table_name='{tabela}'
                ) pk ON c.column_name=pk.column_name
                WHERE c.table_name='{tabela}'
                ORDER BY ordinal_position
            """,
            "sqlserver": f"""
                SELECT c.COLUMN_NAME, c.DATA_TYPE, c.IS_NULLABLE,
                    CASE WHEN pk.COLUMN_NAME IS NOT NULL THEN 'PRI' ELSE '' END AS COLUMN_KEY
                FROM INFORMATION_SCHEMA.COLUMNS c
                LEFT JOIN (
                    SELECT ku.COLUMN_NAME FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
                    JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE ku ON tc.CONSTRAINT_NAME=ku.CONSTRAINT_NAME
                    WHERE tc.TABLE_NAME='{tabela}' AND tc.CONSTRAINT_TYPE='PRIMARY KEY'
                ) pk ON c.COLUMN_NAME=pk.COLUMN_NAME
                WHERE c.TABLE_NAME='{tabela}'
            """,
            "firebird": f"""
                SELECT r.RDB$FIELD_NAME, f.RDB$FIELD_TYPE,
                    r.RDB$NULL_FLAG, r.RDB$FIELD_POSITION
                FROM RDB$RELATION_FIELDS r
                JOIN RDB$FIELDS f ON r.RDB$FIELD_SOURCE=f.RDB$FIELD_NAME
                WHERE r.RDB$RELATION_NAME='{tabela}'
                ORDER BY r.RDB$FIELD_POSITION
            """,
        }
        sql = sqls.get(self.tipo, "")
        if not sql:
            return []
        df = self._query(sql)
        result = []
        for _, row in df.iterrows():
            result.append({
                "nome":     str(row.iloc[0]).strip(),
                "tipo":     str(row.iloc[1]).strip(),
                "nullable": str(row.iloc[2]).strip().upper() in ("YES", "Y", "1", ""),
                "pk":       str(row.iloc[3]).strip().upper() == "PRI" if len(row) > 3 else False,
            })
        return result

    def _primary_keys(self, tabela: str) -> list:
        return [c["nome"] for c in self._colunas_tabela(tabela) if c.get("pk")]

    def _foreign_keys(self, tabela: str) -> list:
        sqls = {
            "mysql": f"""
                SELECT kcu.COLUMN_NAME, kcu.REFERENCED_TABLE_NAME, kcu.REFERENCED_COLUMN_NAME
                FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE kcu
                JOIN INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
                    ON kcu.CONSTRAINT_NAME=tc.CONSTRAINT_NAME
                WHERE kcu.TABLE_SCHEMA='{self.banco}' AND kcu.TABLE_NAME='{tabela}'
                AND tc.CONSTRAINT_TYPE='FOREIGN KEY'
            """,
            "postgresql": f"""
                SELECT kcu.column_name, ccu.table_name, ccu.column_name
                FROM information_schema.table_constraints tc
                JOIN information_schema.key_column_usage kcu
                    ON tc.constraint_name=kcu.constraint_name
                JOIN information_schema.constraint_column_usage ccu
                    ON tc.constraint_name=ccu.constraint_name
                WHERE tc.table_name='{tabela}' AND tc.constraint_type='FOREIGN KEY'
            """,
            "sqlserver": f"""
                SELECT col.name, OBJECT_NAME(fk.referenced_object_id), rcol.name
                FROM sys.foreign_key_columns fkc
                JOIN sys.foreign_keys fk ON fkc.constraint_object_id=fk.object_id
                JOIN sys.columns col ON fkc.parent_column_id=col.column_id
                    AND fkc.parent_object_id=col.object_id
                JOIN sys.columns rcol ON fkc.referenced_column_id=rcol.column_id
                    AND fkc.referenced_object_id=rcol.object_id
                WHERE OBJECT_NAME(fkc.parent_object_id)='{tabela}'
            """,
        }
        sql = sqls.get(self.tipo, "")
        if not sql:
            return []
        try:
            df = self._query(sql)
            return [
                {"col": str(r.iloc[0]).strip(),
                 "ref_tabela": str(r.iloc[1]).strip(),
                 "ref_col":    str(r.iloc[2]).strip()}
                for _, r in df.iterrows()
            ]
        except Exception:
            return []

    def _contar_linhas(self, tabela: str) -> int:
        if self.tipo == "mysql":
            sql = f"SELECT COUNT(*) FROM `{tabela}`"
        elif self.tipo == "sqlserver":
            sql = f"SELECT COUNT(*) FROM [{tabela}]"
        else:
            sql = f'SELECT COUNT(*) FROM "{tabela}"'
        try:
            df = self._query(sql)
            return int(df.iloc[0, 0])
        except Exception:
            return 0

    # ── Restauração de banco ─────────────────────────────────
    def restaurar_backup(self, dados: bytes, nome_arquivo: str) -> str:
        """
        Restaura/cria banco temporário a partir dos bytes do arquivo.
        Retorna nome do banco criado.
        """
        ext    = os.path.splitext(nome_arquivo.lower())[1]
        tipo   = detect_type(dados, nome_arquivo)
        sufixo = hashlib.md5(dados[:1024]).hexdigest()[:8]
        banco_temp = f"importador_tmp_{sufixo}"

        # Salva em arquivo temporário
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(dados)
            tmp_path = tmp.name

        try:
            if tipo == "firebird":
                return self._restaurar_firebird(tmp_path, banco_temp)
            elif tipo == "sqlserver":
                return self._restaurar_sqlserver(tmp_path, banco_temp)
            elif tipo == "postgresql":
                return self._restaurar_postgresql(tmp_path, banco_temp)
            elif tipo in ("mysql", "sql_generico"):
                return self._restaurar_mysql(tmp_path, banco_temp, dados)
            else:
                raise ValueError(f"Tipo de banco não reconhecido: {tipo}")
        finally:
            os.unlink(tmp_path)

    def _restaurar_mysql(self, path: str, banco: str, dados: bytes) -> str:
        """Executa o SQL diretamente no MySQL via mysql-connector."""
        import mysql.connector
        conn = mysql.connector.connect(
            host=self.host, port=self.porta,
            user=self.usuario, password=self.senha,
            autocommit=True, charset="utf8mb4",
        )
        cursor = conn.cursor()
        try:
            # Cria banco
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{banco}` CHARACTER SET utf8mb4")
            cursor.execute(f"USE `{banco}`")

            # Executa SQL em blocos (ignora erros não fatais)
            sql_text = self._decode_sql(dados)
            statements = self._split_sql(sql_text)
            ok, erros = 0, 0
            for stmt in statements:
                stmt = stmt.strip()
                if not stmt:
                    continue
                try:
                    cursor.execute(stmt)
                    ok += 1
                except Exception as e:
                    erros += 1
                    if erros < 5:
                        logger.debug(f"SQL ignorado: {str(e)[:100]}")

            logger.info(f"MySQL restore '{banco}': {ok} ok, {erros} erros")
            conn.close()
            self.banco = banco
            return banco
        except Exception as e:
            conn.close()
            raise RuntimeError(f"Falha ao restaurar MySQL: {e}")

    def _restaurar_postgresql(self, path: str, banco: str) -> str:
        """Usa pg_restore ou psql via subprocess."""
        import subprocess
        env = os.environ.copy()
        env["PGPASSWORD"] = self.senha

        # Cria banco
        subprocess.run(
            ["createdb", "-h", self.host, "-p", str(self.porta),
             "-U", self.usuario, banco],
            env=env, capture_output=True,
        )

        # Tenta pg_restore (formato custom), fallback psql
        r = subprocess.run(
            ["pg_restore", "-h", self.host, "-p", str(self.porta),
             "-U", self.usuario, "-d", banco, "--no-owner", "-v", path],
            env=env, capture_output=True,
        )
        if r.returncode != 0:
            subprocess.run(
                ["psql", "-h", self.host, "-p", str(self.porta),
                 "-U", self.usuario, "-d", banco, "-f", path],
                env=env, capture_output=True,
            )

        self.banco = banco
        return banco

    def _restaurar_sqlserver(self, path: str, banco: str) -> str:
        """Usa RESTORE DATABASE T-SQL via pyodbc (sem banco inicial)."""
        import pyodbc
        drivers  = [d for d in pyodbc.drivers() if "SQL Server" in d]
        driver   = drivers[0] if drivers else "SQL Server"
        conn_str = (
            f"DRIVER={{{driver}}};"
            f"SERVER={self.host},{self.porta};"
            f"UID={self.usuario};PWD={self.senha};"
            "TrustServerCertificate=yes;"
        )
        conn   = pyodbc.connect(conn_str, autocommit=True)
        cursor = conn.cursor()
        sql_restore = f"""
            RESTORE DATABASE [{banco}]
            FROM DISK = N'{path}'
            WITH MOVE '{banco}' TO N'C:\\SQLData\\{banco}.mdf',
                 MOVE '{banco}_log' TO N'C:\\SQLData\\{banco}_log.ldf',
                 REPLACE, RECOVERY
        """
        cursor.execute(sql_restore)
        conn.close()
        self.banco = banco
        return banco

    def _restaurar_firebird(self, path: str, banco: str) -> str:
        """Usa gbak para restaurar backup Firebird."""
        import shutil

        # Define um destino Windows-friendly
        destino = os.path.join(tempfile.gettempdir(), f"{banco}.fdb")
        
        # Tenta localizar o gbak no PATH
        gbak_path = shutil.which("gbak")
        if not gbak_path:
            # Tenta caminhos comuns no Windows
            caminhos_comuns = [
                r"C:\Program Files\Firebird\Firebird_5_0\gbak.exe",
                r"C:\Program Files\Firebird\Firebird_4_0\gbak.exe",
                r"C:\Program Files\Firebird\Firebird_3_0\gbak.exe",
                r"C:\Program Files\Firebird\Firebird_2_5\bin\gbak.exe",
                r"C:\Program Files (x86)\Firebird\Firebird_2_5\bin\gbak.exe",
            ]
            for c in caminhos_comuns:
                if os.path.exists(c):
                    gbak_path = c
                    break

        if not gbak_path:
            raise RuntimeError(
                "O executável 'gbak' do Firebird não foi encontrado. "
                "Adicione o diretório do Firebird (ex: C:\\Program Files\\Firebird\\Firebird_3_0) ao PATH."
            )

        r = subprocess.run(
            [gbak_path, "-r", "-user", self.usuario, "-password", self.senha,
             path, destino],
            capture_output=True,
        )
        if r.returncode != 0:
            raise RuntimeError(f"gbak falhou: {r.stderr.decode('utf-8', errors='ignore')}")
            
        self.arquivo = destino
        self.banco   = banco
        return banco

    # ── Inserir dados Velo no MySQL ──────────────────────────
    def inserir_dados_velo(self, dados: list, tipo: str) -> dict:
        """
        Cria tabela MySQL (se não existir) e insere registros formatados no padrão Velo.
        tipo: clientes, fornecedores, produtos_simples, contas_pagar, contas_receber, etc.
        Retorna {"inseridos": N, "erros": M, "tabela": nome, "banco": nome_banco}
        """
        if not dados:
            return {"inseridos": 0, "erros": 0, "tabela": "", "banco": self.banco}
        try:
            import mysql.connector
        except ImportError:
            raise RuntimeError("MySQL requer: pip install mysql-connector-python")

        tabela = _VELO_TABELAS_MYSQL.get(tipo, f"velo_{tipo}")
        colunas = list(dados[0].keys())
        banco = self.banco or "velo_importacao"

        conn = mysql.connector.connect(
            host=self.host, port=self.porta,
            user=self.usuario, password=self.senha,
            autocommit=True, charset="utf8mb4",
        )
        cursor = conn.cursor()
        try:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{banco}` "
                f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            cursor.execute(f"USE `{banco}`")

            # Cria tabela com todas as colunas como TEXT
            col_defs = ",\n  ".join(f"`{c}` TEXT" for c in colunas)
            cursor.execute(f"""
                CREATE TABLE IF NOT EXISTS `{tabela}` (
                  `_row_id` INT AUTO_INCREMENT PRIMARY KEY,
                  {col_defs}
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)

            # Adiciona colunas que possam estar faltando (caso tabela já existia)
            cursor.execute(f"DESCRIBE `{tabela}`")
            existentes = {row[0] for row in cursor.fetchall()}
            for col in colunas:
                if col not in existentes:
                    cursor.execute(f"ALTER TABLE `{tabela}` ADD COLUMN `{col}` TEXT")

            # Insere em lotes
            col_str = ", ".join(f"`{c}`" for c in colunas)
            placeholders = ", ".join(["%s"] * len(colunas))
            sql = f"INSERT INTO `{tabela}` ({col_str}) VALUES ({placeholders})"

            inseridos, erros = 0, 0
            lote = 500
            for i in range(0, len(dados), lote):
                chunk = dados[i:i + lote]
                rows = [
                    tuple(
                        None if (r.get(c) is None or str(r.get(c, "")).strip().lower() in ("", "nan", "none"))
                        else str(r[c])
                        for c in colunas
                    )
                    for r in chunk
                ]
                try:
                    cursor.executemany(sql, rows)
                    inseridos += len(chunk)
                except Exception as e:
                    logger.warning(f"Lote {i // lote + 1} falhou ({tabela}): {e}")
                    for row_vals in rows:
                        try:
                            cursor.execute(sql, row_vals)
                            inseridos += 1
                        except Exception:
                            erros += 1

            logger.info(f"Velo→MySQL '{banco}'.'{tabela}': {inseridos} inseridos, {erros} erros")
            return {"inseridos": inseridos, "erros": erros, "tabela": tabela, "banco": banco}
        finally:
            cursor.close()
            conn.close()

    # ── Exportar para MySQL ──────────────────────────────────
    def exportar_para_mysql(
        self,
        config_destino: dict,
        tabelas: list = None,
        schema_map:    dict = None,
    ):
        """
        Copia dados do banco atual para um MySQL de destino.
        schema_map: {"tabela_origem": "tabela_destino", ...}
        """
        import mysql.connector
        dest = mysql.connector.connect(
            host     = config_destino.get("host", "localhost"),
            port     = config_destino.get("porta", 3306),
            user     = config_destino.get("usuario", "root"),
            password = config_destino.get("senha", ""),
            database = config_destino.get("banco", ""),
            autocommit=True, charset="utf8mb4",
        )
        cursor_dest = dest.cursor()

        tabelas = tabelas or self.listar_tabelas()
        total_inserido = 0

        for tabela_orig in tabelas:
            tabela_dest = (schema_map or {}).get(tabela_orig, tabela_orig)
            logger.info(f"Exportando {tabela_orig} → {tabela_dest}")
            try:
                df = self.ler_tabela(tabela_orig)
                if df.empty:
                    continue
                # INSERT em lotes
                colunas    = [f"`{c}`" for c in df.columns]
                col_str    = ", ".join(colunas)
                placeholders = ", ".join(["%s"] * len(df.columns))
                sql_ins    = f"INSERT IGNORE INTO `{tabela_dest}` ({col_str}) VALUES ({placeholders})"
                lote       = 1000
                for i in range(0, len(df), lote):
                    chunk = df.iloc[i:i+lote]
                    rows  = [tuple(None if (v is None or str(v) in ("nan","None","")) else v
                                   for v in r) for r in chunk.itertuples(index=False)]
                    cursor_dest.executemany(sql_ins, rows)
                total_inserido += len(df)
            except Exception as e:
                logger.warning(f"Erro ao exportar {tabela_orig}: {e}")

        dest.close()
        logger.info(f"Exportação concluída: {total_inserido} registros")
        return total_inserido

    # ── Helpers SQL ──────────────────────────────────────────
    def _decode_sql(self, dados: bytes) -> str:
        for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
            try:
                return dados.decode(enc)
            except UnicodeDecodeError:
                continue
        return dados.decode("latin-1", errors="replace")

    def _split_sql(self, sql: str) -> list:
        """Divide SQL em statements individuais, respeitando strings e delimitadores."""
        # Remove comentários de linha
        sql = re.sub(r"--[^\n]*", "", sql)
        sql = re.sub(r"/\*.*?\*/", "", sql, flags=re.DOTALL)
        # Divide por ;
        statements = []
        buf, in_str, str_char = [], False, None
        for char in sql:
            if in_str:
                buf.append(char)
                if char == str_char:
                    in_str = False
            elif char in ("'", '"'):
                in_str   = True
                str_char = char
                buf.append(char)
            elif char == ";":
                stmt = "".join(buf).strip()
                if stmt:
                    statements.append(stmt)
                buf = []
            else:
                buf.append(char)
        remaining = "".join(buf).strip()
        if remaining:
            statements.append(remaining)
        return statements
