"""
Validador de dados para importação no sistema Velo.
Aplica exatamente as regras descritas nos templates oficiais.
"""

import re
from datetime import datetime
from typing import Any, Dict, List, Tuple
from dataclasses import dataclass

from models.schemas import (
    SCHEMA_CLIENTES_FORNECEDORES, SCHEMA_PRODUTOS_SIMPLES,
    SCHEMA_PRODUTOS_GRADE, SCHEMA_CONTAS_PAGAR, SCHEMA_CONTAS_RECEBER,
    CampoSchema
)


@dataclass
class ErroValidacao:
    linha: int
    coluna: str
    valor: Any
    mensagem: str
    nivel: str  # "erro" | "aviso"


class VeloValidator:

    SCHEMAS = {
        "clientes":         SCHEMA_CLIENTES_FORNECEDORES,
        "fornecedores":     SCHEMA_CLIENTES_FORNECEDORES,
        "produtos_simples": SCHEMA_PRODUTOS_SIMPLES,
        "produtos_grade":   SCHEMA_PRODUTOS_GRADE,
        "contas_pagar":     SCHEMA_CONTAS_PAGAR,
        "contas_receber":   SCHEMA_CONTAS_RECEBER,
    }

    def validar_dataframe(
        self,
        df,
        tipo: str,
        empresa_id: int = 1
    ) -> Tuple[List[ErroValidacao], int]:
        """
        Valida um DataFrame completo contra o schema do tipo informado.
        Retorna (lista_de_erros, qtd_linhas_validas).
        """
        schema = self.SCHEMAS.get(tipo)
        if not schema:
            raise ValueError(f"Tipo desconhecido: {tipo}")

        erros: List[ErroValidacao] = []
        linhas_validas = 0

        for idx, row in df.iterrows():
            linha_num = idx + 1
            linha_tem_erro_critico = False

            for campo, regra in schema.items():
                valor = row.get(campo)

                # Obrigatório
                if regra.obrigatorio and self._vazio(valor):
                    erros.append(ErroValidacao(
                        linha=linha_num, coluna=campo, valor=valor,
                        mensagem=f"Campo obrigatório vazio.",
                        nivel="erro"
                    ))
                    linha_tem_erro_critico = True
                    continue

                if self._vazio(valor):
                    continue

                # Validações por tipo
                campo_erros = self._validar_campo(linha_num, campo, valor, regra)
                erros.extend(campo_erros)
                if any(e.nivel == "erro" for e in campo_erros):
                    linha_tem_erro_critico = True

            # Validações cruzadas por tipo de entidade
            erros_cruzados = self._validar_regras_cruzadas(linha_num, row, tipo)
            erros.extend(erros_cruzados)
            if any(e.nivel == "erro" for e in erros_cruzados):
                linha_tem_erro_critico = True

            if not linha_tem_erro_critico:
                linhas_validas += 1

        return erros, linhas_validas

    def _validar_campo(
        self, linha: int, campo: str, valor: Any, regra: CampoSchema
    ) -> List[ErroValidacao]:
        erros = []

        if regra.tipo == "binary":
            try:
                v = int(float(str(valor)))
                if v not in (0, 1):
                    erros.append(ErroValidacao(linha, campo, valor,
                        "Valor binário deve ser 0 ou 1.", "erro"))
            except (ValueError, TypeError):
                erros.append(ErroValidacao(linha, campo, valor,
                    "Valor binário inválido (esperado 0 ou 1).", "erro"))

        elif regra.tipo == "int":
            try:
                v = int(float(str(valor).replace(",", ".")))
                s = str(v)
                if regra.max_chars and len(s) > regra.max_chars:
                    erros.append(ErroValidacao(linha, campo, valor,
                        f"Excede {regra.max_chars} caracteres.", "erro"))
            except (ValueError, TypeError):
                erros.append(ErroValidacao(linha, campo, valor,
                    "Deve ser um número inteiro.", "erro"))

        elif regra.tipo == "float":
            try:
                s = str(valor).replace("R$", "").replace(" ", "").replace(",", ".")
                v = float(s)
                partes = s.split(".")
                inteiro = partes[0].lstrip("-")
                if regra.max_chars and len(inteiro) > regra.max_chars:
                    erros.append(ErroValidacao(linha, campo, valor,
                        f"Parte inteira excede {regra.max_chars} dígitos.", "aviso"))
                if regra.max_decimais and len(partes) > 1 and len(partes[1]) > regra.max_decimais:
                    erros.append(ErroValidacao(linha, campo, valor,
                        f"Mais de {regra.max_decimais} casas decimais.", "aviso"))
            except (ValueError, TypeError):
                erros.append(ErroValidacao(linha, campo, valor,
                    "Valor monetário inválido.", "erro"))

        elif regra.tipo == "str":
            s = str(valor)
            if regra.max_chars and len(s) > regra.max_chars:
                erros.append(ErroValidacao(linha, campo, valor,
                    f"Excede {regra.max_chars} caracteres (atual: {len(s)}).", "aviso"))

        elif regra.tipo == "date":
            erros.extend(self._validar_data(linha, campo, valor))

        elif regra.tipo == "time":
            erros.extend(self._validar_hora(linha, campo, valor))

        return erros

    def _validar_data(self, linha: int, campo: str, valor: Any) -> List[ErroValidacao]:
        erros = []
        if isinstance(valor, datetime):
            return erros
        s = str(valor).strip()
        formatos = ["%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"]
        for fmt in formatos:
            try:
                datetime.strptime(s, fmt)
                return erros
            except ValueError:
                continue
        erros.append(ErroValidacao(linha, campo, valor,
            "Data inválida. Use o formato AAAA-MM-DD.", "erro"))
        return erros

    def _validar_hora(self, linha: int, campo: str, valor: Any) -> List[ErroValidacao]:
        erros = []
        s = str(valor).strip()
        if not re.match(r"^\d{2}:\d{2}(:\d{2})?$", s):
            erros.append(ErroValidacao(linha, campo, valor,
                "Hora inválida. Use HH:MM:SS.", "aviso"))
        return erros

    def _validar_regras_cruzadas(
        self, linha: int, row: Dict, tipo: str
    ) -> List[ErroValidacao]:
        erros = []

        if tipo in ("clientes", "fornecedores"):
            cliente = row.get("Cliente", 0)
            fornecedor = row.get("Fornecedor", 0)
            try:
                if int(float(str(cliente or 0))) == 0 and int(float(str(fornecedor or 0))) == 0:
                    erros.append(ErroValidacao(linha, "Cliente/Fornecedor", None,
                        "Pelo menos um dos campos 'Cliente' ou 'Fornecedor' deve ser 1.", "aviso"))
            except (ValueError, TypeError):
                pass

            cpf = str(row.get("CPF/CNPJ", "") or "")
            if cpf and not cpf.startswith("CPF"):
                digits = re.sub(r"\D", "", cpf)
                if len(digits) == 11:
                    if not self._validar_cpf(digits):
                        erros.append(ErroValidacao(linha, "CPF/CNPJ", cpf,
                            "CPF com dígito verificador inválido.", "aviso"))
                elif len(digits) == 14:
                    if not self._validar_cnpj(digits):
                        erros.append(ErroValidacao(linha, "CPF/CNPJ", cpf,
                            "CNPJ com dígito verificador inválido.", "aviso"))

        if tipo == "contas_receber":
            data_rec = row.get("Data de Recebimento")
            valor_quitado = row.get("Valor Quitado")
            if not self._vazio(data_rec) and self._vazio(valor_quitado):
                erros.append(ErroValidacao(linha, "Valor Quitado", None,
                    "Data de recebimento informada mas Valor Quitado está vazio.", "aviso"))

        if tipo == "produtos_grade":
            tipo_col = row.get("TipoColuna")
            coluna = row.get("Coluna")
            if not self._vazio(tipo_col) and self._vazio(coluna):
                erros.append(ErroValidacao(linha, "Coluna", None,
                    "TipoColuna preenchido exige que Coluna também seja preenchido.", "erro"))
            tipo_lin = row.get("TipoLinha")
            linha_v = row.get("Linha")
            if not self._vazio(tipo_lin) and self._vazio(linha_v):
                erros.append(ErroValidacao(linha, "Linha", None,
                    "TipoLinha preenchido exige que Linha também seja preenchida.", "erro"))

        return erros

    def _vazio(self, valor: Any) -> bool:
        if valor is None:
            return True
        if isinstance(valor, str) and valor.strip() == "":
            return True
        return False

    def _validar_cpf(self, cpf: str) -> bool:
        if len(set(cpf)) == 1:
            return False
        soma = sum(int(cpf[i]) * (10 - i) for i in range(9))
        d1 = (soma * 10 % 11) % 10
        soma = sum(int(cpf[i]) * (11 - i) for i in range(10))
        d2 = (soma * 10 % 11) % 10
        return cpf[-2:] == f"{d1}{d2}"

    def _validar_cnpj(self, cnpj: str) -> bool:
        pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        pesos2 = [6] + pesos1
        def calc_dig(n, pesos):
            r = sum(int(n[i]) * pesos[i] for i in range(len(pesos))) % 11
            return 0 if r < 2 else 11 - r
        d1 = calc_dig(cnpj, pesos1)
        d2 = calc_dig(cnpj, pesos2)
        return cnpj[-2:] == f"{d1}{d2}"

    def resumo_erros(self, erros: List[ErroValidacao]) -> Dict:
        criticos = [e for e in erros if e.nivel == "erro"]
        avisos   = [e for e in erros if e.nivel == "aviso"]
        return {
            "total_erros":  len(criticos),
            "total_avisos": len(avisos),
            "por_coluna": {
                col: len([e for e in erros if e.coluna == col])
                for col in set(e.coluna for e in erros)
            },
            "detalhes": [
                {"linha": e.linha, "coluna": e.coluna, "valor": str(e.valor),
                 "mensagem": e.mensagem, "nivel": e.nivel}
                for e in erros[:200]  # limita para não explodir a resposta
            ]
        }
