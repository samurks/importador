# Importador Velo — Sistema de Automação de Importação de Dados

Sistema para automatizar a migração de dados de clientes legados para o 
sistema de gestão **Velo** (web e desktop), com uso de IA local via Ollama.

---

## Arquitetura

```
importador/
├── backend/
│   ├── api/
│   │   └── main.py              # API FastAPI (todas as rotas)
│   ├── parsers/
│   │   └── universal_parser.py  # Lê CSV, XLSX, XLS, JSON
│   ├── ia/
│   │   ├── ollama_client.py     # Cliente Ollama com fallback
│   │   └── prompts.py           # Prompts para mapeamento de colunas
│   ├── validators/
│   │   └── velo_validator.py    # Validação com as regras reais do Velo
│   ├── exporters/
│   │   └── velo_exporter.py     # Gera XLSX, CSV e SQL INSERT
│   ├── models/
│   │   └── schemas.py           # Schemas e mapeamentos MySQL→Velo
│   └── requirements.txt
└── frontend/                    # (próxima fase — React)
```

---

## Pré-requisitos

- Python 3.11+
- LibreOffice (para converter arquivos .xls legados)
- Ollama instalado e rodando

---

## Passo 1 — Instalar o Ollama

```powershell
# Baixe o instalador em https://ollama.com/download/windows
# Após instalar, abra um terminal e baixe o modelo recomendado:

ollama pull qwen2.5:7b
```

> **Por que qwen2.5:7b?**  
> Melhor desempenho em dados estruturados/tabulares com ~5GB de RAM.  
> Roda em CPU com seus 32GB de RAM a ~18–22 tokens/segundo.

---

## Passo 2 — Instalar dependências Python

```powershell
cd importador/backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

---

## Passo 3 — Rodar a API

```powershell
# Certifique-se que o Ollama está rodando (fica em background automaticamente)
# Em outro terminal, rode a API:

cd importador/backend
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

A API estará disponível em `http://localhost:8000`  
Documentação interativa: `http://localhost:8000/docs`

---

## Como usar

### Fluxo completo de importação

**1. Verificar status do Ollama:**
```
GET /ollama/status
```

**2. Analisar o arquivo (IA mapeia as colunas):**
```
POST /analisar
  arquivo: [seu arquivo CSV/XLSX/XLS/JSON]
  tipo: clientes | fornecedores | produtos_simples | contas_pagar | contas_receber
  empresa_id: 1
```
Retorna o mapeamento sugerido para revisão.

**3. Confirmar mapeamento e importar:**
```
POST /importar
  arquivo: [mesmo arquivo]
  tipo: clientes
  mapeamento_json: {"coluna_origem": "Coluna Velo", ...}
  empresa_id: 1
  formato_saida: xlsx | csv | sql
```
Retorna um `job_id`.

**4. Acompanhar progresso:**
```
GET /importar/{job_id}/status
```

**5. Baixar arquivo gerado:**
```
GET /importar/{job_id}/download
```

---

## Entidades suportadas

| Tipo | Formato saída | Destino |
|---|---|---|
| `clientes` | XLSX | Upload no Velo Web |
| `fornecedores` | XLSX | Upload no Velo Web |
| `produtos_simples` | XLSX | Upload no Velo Web |
| `produtos_grade` | XLSX | Upload no Velo Web |
| `contas_pagar` | CSV | Upload no Velo Web |
| `contas_receber` | CSV | Upload no Velo Web |
| `clientes` | SQL | INSERT direto no MySQL desktop |
| `contas_pagar` | SQL | INSERT na tabela `contaspagarreceberparcela` |
| `contas_receber` | SQL | INSERT na tabela `contaspagarreceberparcela` |

---

## Campos obrigatórios por entidade

### Clientes / Fornecedores
- Código (até 11 dígitos numéricos, único)
- Nome/Razão Social (até 60 chars)
- Isento I.E. (0 ou 1)
- Simples Nacional (0 ou 1)

### Produtos Simples
- Código (até 11 dígitos)
- Descrição do Produto (até 60 chars)
- Preço Venda (decimal, sem R$)
- Ativo (0 ou 1)

### Contas a Pagar
- Código da Pessoa
- Código da Empresa
- Valor

### Contas a Receber
- Código da Pessoa
- Código da Empresa
- Valor em Aberto

---

## Testes de desempenho

Após rodar algumas importações, consulte:
```
GET /ollama/benchmark
```
Retorna: total de chamadas, tempo médio, mínimo e máximo por chamada da IA.

Para testar com arquivos grandes:
- 1.000 linhas: ~10–15s total (parse + IA + validação + exportação)
- 10.000 linhas: ~40–60s
- 100.000 linhas: ~5–8 min (a IA só analisa amostra das primeiras 5 linhas)

> O Ollama só recebe uma amostra (5–10 linhas) para mapear as colunas.
> O processamento em volume é feito 100% em Python, sem IA.

---

## Próxima fase — Frontend React

O frontend será uma aplicação React que:
- Upload com drag-and-drop e barra de progresso
- Tela de revisão do mapeamento (editar sugestões da IA)
- Preview dos dados antes de importar
- Seleção de quais entidades importar
- Download automático do arquivo gerado

---

## Troubleshooting

**Ollama não responde:**
```powershell
ollama serve   # inicia o servidor manualmente
```

**Erro "xlrd não encontrado" em arquivos .xls:**  
O sistema usa LibreOffice para converter automaticamente. Instale em:  
https://www.libreoffice.org/download/

**CPF/CNPJ com dígito verificador inválido:**  
Esses são marcados como `aviso` (não bloqueiam a importação).  
O campo continua sendo importado — o sistema apenas alerta.

**Tempo de resposta do Ollama alto:**  
Considere usar `mistral:7b` que é ~20% mais rápido, com leve redução de precisão.  
Troque em `ia/ollama_client.py`: `MODELO_PADRAO = "mistral:7b"`
