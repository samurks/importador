"""
velo_exporter.py  v5 — exporta XLSX e XLS reais conforme templates Velo
"""
import io, logging
from typing import Optional
logger = logging.getLogger(__name__)

TEMPLATES = {
    "clientes": ["Código","Nome/Razão Social","Apelido/Fantasia","CPFCNPJ","RG/IM","CNH/IE","Isento I.E.","Simples Nacional","Data Nascimento/Fundação","Telefone","Celular","E-mail","CEP","Logradouro","Número","Complemento","Bairro","Referência","Cidade","Estado","Cliente","Fornecedor","Forn. de produto","Forn. de serviço","Forn. Transp.","Observação","Data Cadastro","Hora Cadastro"],
    "produtos_simples": ["Código","Código de Barras","Descrição do Produto","Referência","Preço Custo","Preço Venda","Marca","Grupo","Código Grupo Tributário","NCM","CEST","Qtd. Em Estoque","Observação","Unidade","Balança","Ativo","Balança Checkout","Data Cadastro","Hora Cadastro","CSOSN","Origem","Peso","Validade"],
    "produtos_grade": ["Coluna","CodBarras","Linha","Qtd","PrecoCusto","PrecoVenda","QtdMin","TipoColuna","TipoLinha","ProdutoId","EmpresaId"],
    "contas_pagar": ["Código","Código da Pessoa","Nome de Cliente","CPF/CNPJ","Documento","Parcela","Data de Emissão","Data de Vencimento","Valor","EmpresaId"],
    "contas_receber": ["Código","Código da Pessoa","Nome de Cliente","Documento","Parcela","Data de Emissão","Data de Vencimento","Valor","EmpresaId"],
    "contas_recebidas": ["Código","Código da Pessoa","Nome de Cliente","Documento","Parcela","Data de Vencimento","Data de Recebimento","Valor","EmpresaId"],
}
TEMPLATES["fornecedores"] = TEMPLATES["clientes"]
TEMPLATES["paga"]      = TEMPLATES["contas_recebidas"]
TEMPLATES["a_pagar"]   = TEMPLATES["contas_pagar"]
TEMPLATES["a_receber"] = TEMPLATES["contas_receber"]
TEMPLATES["recebida"]  = TEMPLATES["contas_recebidas"]

FORMATO_XLS = {"contas_pagar","contas_receber","contas_recebidas","paga","a_pagar","a_receber","recebida"}

class VeloExporter:
    def exportar_xlsx(self, dados: list, tipo: str) -> bytes:
        import openpyxl
        from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
        colunas = TEMPLATES.get(tipo, list(dados[0].keys()) if dados else [])
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = tipo[:31]
        hfill = PatternFill("solid", fgColor="1E3A5F")
        hfont = Font(bold=True, color="FFFFFF", size=10)
        halig = Alignment(horizontal="center", vertical="center")
        thin  = Side(style="thin", color="CCCCCC")
        borda = Border(left=thin, right=thin, top=thin, bottom=thin)
        for ci, col in enumerate(colunas, 1):
            c = ws.cell(row=1, column=ci, value=col)
            c.fill=hfill; c.font=hfont; c.alignment=halig; c.border=borda
            ws.column_dimensions[c.column_letter].width = max(12, len(col)+2)
        ws.row_dimensions[1].height = 20
        for ri, rd in enumerate(dados, 2):
            for ci, col in enumerate(colunas, 1):
                v = rd.get(col, "")
                if v is None or str(v).lower() in ("nan","none",""): v=""
                c = ws.cell(row=ri, column=ci, value=str(v) if v!="" else "")
                c.border=borda; c.alignment=Alignment(vertical="center")
        ws.freeze_panes = "A2"
        buf = io.BytesIO(); wb.save(buf); return buf.getvalue()

    def exportar_xls(self, dados: list, tipo: str) -> bytes:
        try: return self._xls_xlwt(dados, tipo)
        except ImportError:
            logger.warning("xlwt não disponível — exportando como XLSX")
            return self.exportar_xlsx(dados, tipo)

    def _xls_xlwt(self, dados: list, tipo: str) -> bytes:
        import xlwt
        colunas = TEMPLATES.get(tipo, list(dados[0].keys()) if dados else [])
        wb = xlwt.Workbook(encoding="utf-8"); ws = wb.add_sheet(tipo[:31])
        eh = xlwt.easyxf("font: bold true, colour white, height 200; pattern: pattern solid, fore_colour dark_blue; alignment: horiz centre;")
        ed = xlwt.easyxf("font: height 180;")
        for ci, col in enumerate(colunas):
            ws.write(0, ci, col, eh); ws.col(ci).width = max(3000, len(col)*280)
        for ri, rd in enumerate(dados, 1):
            for ci, col in enumerate(colunas):
                v = rd.get(col,"")
                if v is None or str(v).lower() in ("nan","none",""): v=""
                ws.write(ri, ci, str(v) if v!="" else "", ed)
        buf = io.BytesIO(); wb.save(buf); return buf.getvalue()

    def exportar(self, dados: list, tipo: str) -> tuple:
        if tipo in FORMATO_XLS:
            try: return self._xls_xlwt(dados, tipo), "xls"
            except ImportError: return self.exportar_xlsx(dados, tipo), "xlsx"
        return self.exportar_xlsx(dados, tipo), "xlsx"

    def extensao(self, tipo: str) -> str:
        if tipo in FORMATO_XLS:
            try: import xlwt; return "xls"
            except ImportError: return "xlsx"
        return "xlsx"