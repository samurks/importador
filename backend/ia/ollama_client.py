"""
ollama_client.py v3
- Sem limite de timeout (o modelo decide quando terminar)
- Temperatura muito baixa para determinismo
- Parse JSON robusto com múltiplas estratégias
- Fallback por similaridade de string quando IA falha
- Benchmark de performance
"""

import json
import time
import re
import httpx
from typing import Optional
from difflib import SequenceMatcher

from ia.prompts import (
    prompt_mapear_colunas,
    prompt_limpar_valor,
    prompt_detectar_tipo_entidade,
    SINONIMOS_CAMPOS,
)

OLLAMA_URL    = "http://localhost:11434/api/generate"
MODELO_PADRAO = "qwen2.5:7b"


class OllamaClient:

    def __init__(self, modelo: str = MODELO_PADRAO, url: str = OLLAMA_URL):
        self.modelo = modelo
        self.url    = url
        self.historico_tempos: list[float] = []

    # ── Chamada base — sem timeout ────────────────────────────
    def _chamar(self, prompt: str, tentativas: int = 3) -> Optional[str]:
        payload = {
            "model":  self.modelo,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature":  0.05,   # quase determinístico
                "num_predict":  2048,   # sem limite de tokens
                "top_p":        0.9,
                "repeat_penalty": 1.1,
            },
        }
        for tentativa in range(tentativas):
            inicio = time.perf_counter()
            try:
                # Sem timeout — o modelo termina quando quiser
                resp = httpx.post(
                    self.url, json=payload,
                    timeout=None,   # <── removido timeout
                )
                resp.raise_for_status()
                data    = resp.json()
                elapsed = time.perf_counter() - inicio
                self.historico_tempos.append(elapsed)
                tokens  = data.get("eval_count", 0)
                texto   = data.get("response", "")
                print(f"[Ollama] {elapsed:.1f}s | {tokens} tokens | tentativa {tentativa+1} | chars: {len(texto)}")
                return texto
            except Exception as e:
                print(f"[Ollama] Erro tentativa {tentativa+1}: {e}")
                if tentativa < tentativas - 1:
                    time.sleep(2 ** tentativa)
        return None

    # ── Parse JSON robusto ────────────────────────────────────
    def _parse_json(self, texto: str) -> Optional[dict]:
        if not texto:
            return None
        # Remove markdown
        texto = re.sub(r"```(?:json)?", "", texto).strip().rstrip("`")
        # Tenta parse direto
        try:
            return json.loads(texto)
        except json.JSONDecodeError:
            pass
        # Procura bloco JSON na resposta
        for match in re.finditer(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", texto, re.DOTALL):
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                continue
        # Última tentativa: extrai apenas o objeto mais externo
        inicio = texto.find("{")
        fim    = texto.rfind("}")
        if inicio != -1 and fim != -1:
            try:
                return json.loads(texto[inicio:fim+1])
            except json.JSONDecodeError:
                pass
        return None

    # ── Mapeamento principal ──────────────────────────────────
    def mapear_colunas(
        self,
        tipo: str,
        colunas_origem: list[str],
        amostra: list[dict],
        empresa_id: int = 1,
        info_pivot: dict = None,
    ) -> dict:
        prompt   = prompt_mapear_colunas(tipo, colunas_origem, amostra, empresa_id, info_pivot)
        resposta = self._chamar(prompt)
        resultado = self._parse_json(resposta) if resposta else None

        if resultado and "mapeamento" in resultado:
            confianca = resultado.get("confianca", 0)
            print(f"[Ollama] Confiança: {confianca:.0%} | campos mapeados: {sum(1 for v in resultado['mapeamento'].values() if v)}/{len(colunas_origem)}")
            # Preenche campos não mapeados via fallback de similaridade
            resultado = self._completar_mapeamento(resultado, tipo, colunas_origem)
            return resultado

        print("[Ollama] Usando fallback por similaridade.")
        return self._fallback_similaridade(tipo, colunas_origem)

    def _completar_mapeamento(self, resultado: dict, tipo: str, colunas_origem: list[str]) -> dict:
        """
        Para colunas que ficaram null no mapeamento da IA,
        tenta encontrar correspondência por similaridade.
        """
        mapeamento = resultado.get("mapeamento", {})
        ja_mapeados = set(v for v in mapeamento.values() if v)

        from models.schemas import (
            SCHEMA_CLIENTES_FORNECEDORES, SCHEMA_PRODUTOS_SIMPLES,
            SCHEMA_CONTAS_PAGAR, SCHEMA_CONTAS_RECEBER,
        )
        schemas = {
            "clientes": SCHEMA_CLIENTES_FORNECEDORES,
            "fornecedores": SCHEMA_CLIENTES_FORNECEDORES,
            "produtos_simples": SCHEMA_PRODUTOS_SIMPLES,
            "contas_pagar": SCHEMA_CONTAS_PAGAR,
            "contas_receber": SCHEMA_CONTAS_RECEBER,
        }
        campos_destino = list(schemas.get(tipo, {}).keys())

        for col in colunas_origem:
            if mapeamento.get(col):
                continue
            melhor = self._melhor_match_sinonimo(col, campos_destino, ja_mapeados)
            if melhor:
                mapeamento[col] = melhor
                ja_mapeados.add(melhor)

        resultado["mapeamento"] = mapeamento
        return resultado

    def _melhor_match_sinonimo(
        self, col_origem: str, campos_destino: list[str], ja_usados: set
    ) -> Optional[str]:
        col_lower = col_origem.lower().strip()

        # 1. Verifica sinonimos exatos
        for campo, sinonimos in SINONIMOS_CAMPOS.items():
            if campo in ja_usados:
                continue
            if col_lower in [s.lower() for s in sinonimos]:
                return campo

        # 2. Similaridade de string
        melhor_campo = None
        melhor_score = 0.0
        for campo in campos_destino:
            if campo in ja_usados:
                continue
            score = SequenceMatcher(None, col_lower.replace("_"," "), campo.lower()).ratio()
            # Bonus para sinônimos parciais
            for sin in SINONIMOS_CAMPOS.get(campo, []):
                score = max(score, SequenceMatcher(None, col_lower, sin.lower()).ratio())
            if score > melhor_score:
                melhor_score = score
                melhor_campo = campo

        return melhor_campo if melhor_score > 0.45 else None

    def detectar_tipo(self, colunas: list[str], amostra: list[dict]) -> Optional[str]:
        prompt   = prompt_detectar_tipo_entidade(colunas, amostra)
        resposta = self._chamar(prompt)
        resultado = self._parse_json(resposta) if resposta else None
        if resultado:
            tipo = resultado.get("tipo")
            print(f"[Ollama] Tipo detectado: {tipo} ({resultado.get('confianca', 0):.0%})")
            return tipo
        return None

    def limpar_valor(self, campo: str, valor: str, descricao: str) -> Optional[str]:
        prompt   = prompt_limpar_valor(campo, valor, descricao)
        resposta = self._chamar(prompt)
        if resposta:
            v = resposta.strip().strip('"').strip("'")
            return None if v.lower() == "null" else v
        return None

    # ── Fallback por similaridade ─────────────────────────────
    def _fallback_similaridade(self, tipo: str, colunas_origem: list[str]) -> dict:
        from models.schemas import (
            SCHEMA_CLIENTES_FORNECEDORES, SCHEMA_PRODUTOS_SIMPLES,
            SCHEMA_CONTAS_PAGAR, SCHEMA_CONTAS_RECEBER,
        )
        schemas = {
            "clientes":         SCHEMA_CLIENTES_FORNECEDORES,
            "fornecedores":     SCHEMA_CLIENTES_FORNECEDORES,
            "produtos_simples": SCHEMA_PRODUTOS_SIMPLES,
            "contas_pagar":     SCHEMA_CONTAS_PAGAR,
            "contas_receber":   SCHEMA_CONTAS_RECEBER,
        }
        campos_destino = list(schemas.get(tipo, {}).keys())
        usados: set    = set()
        mapeamento     = {}

        for col in colunas_origem:
            melhor = self._melhor_match_sinonimo(col, campos_destino, usados)
            if melhor:
                mapeamento[col] = melhor
                usados.add(melhor)
            else:
                mapeamento[col] = None

        return {
            "mapeamento":      mapeamento,
            "transformacoes":  {},
            "campos_ausentes": [],
            "valores_padrao":  {},
            "confianca":       0.0,
            "fonte":           "fallback_similaridade",
        }

    # ── Benchmark ─────────────────────────────────────────────
    def relatorio_performance(self) -> dict:
        if not self.historico_tempos:
            return {"status": "Nenhuma chamada realizada."}
        return {
            "total_chamadas":  len(self.historico_tempos),
            "tempo_medio_s":   round(sum(self.historico_tempos) / len(self.historico_tempos), 2),
            "tempo_min_s":     round(min(self.historico_tempos), 2),
            "tempo_max_s":     round(max(self.historico_tempos), 2),
            "tempo_total_s":   round(sum(self.historico_tempos), 2),
        }