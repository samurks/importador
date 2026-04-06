"""main.py v5 — Importador Velo API completa"""
import io,json,uuid,logging
from datetime import datetime
from typing import Optional,List
import pandas as pd
from fastapi import FastAPI,UploadFile,File,Form,HTTPException,BackgroundTasks,Request
from fastapi.responses import StreamingResponse,JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from parsers.universal_parser import UniversalParser
from parsers.data_transformer import (
    detectar_estrutura_categorias,aplicar_transformacoes_velo,
    pivotar_categorias,aplicar_modo_codigo,grade_wide_to_long,
    filtrar_produtos_com_estoque,interpretar_tipo_pessoa,
    deve_importar_pessoa,separar_cidade_uf,separar_endereco,limpar_string,
)
from parsers.account_classifier import (
    classificar_df_contas,separar_contas,enriquecer_com_pessoas,
    detectar_arquivo_pessoas,estimar_linhas_max,dividir_em_chunks,LABELS_CONTA,
)
from exporters.velo_exporter import VeloExporter,TEMPLATES
from ia.ollama_client import OllamaClient
from db.db_connector import DBConnector,detect_type as detectar_tipo_banco

logger=logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO,format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
app=FastAPI(title="Importador Velo",version="5.0.0")
app.add_middleware(CORSMiddleware,allow_origins=["*"],allow_methods=["*"],allow_headers=["*"])
parser=UniversalParser(); exporter=VeloExporter(); ollama=OllamaClient()
JOBS:dict={}
MAX_BYTES=5*1024**3; MAX_ARQS=20
DB_EXT={".fdb",".gdb",".bak",".mdf",".ldf",".dump",".sql",".dmp"}
_VAZIOS_COALESCE={"","nan","none","null","n/a","na","'","\"","''",'""'}

@app.exception_handler(RequestValidationError)
async def _val(req,exc):
    return JSONResponse(422,{"detail":[f"{e['loc']}: {e['msg']}" for e in exc.errors()]})

@app.get("/health")
def health():
    return {"status":"ok","timestamp":datetime.now().isoformat(),"versao":"5.0.0"}

@app.get("/ollama/status")
def ollama_status():
    import httpx
    try:
        r=httpx.get("http://localhost:11434/api/tags",timeout=5)
        return {"online":True,"modelos":[m["name"] for m in r.json().get("models",[])]}
    except Exception as e:
        return {"online":False,"erro":str(e)}

@app.post("/banco/detectar")
async def detectar_banco(arquivo:UploadFile=File(...)):
    dados=await arquivo.read()
    tipo=detectar_tipo_banco(dados,arquivo.filename)
    return {"nome":arquivo.filename,"tipo_detectado":tipo,"bytes":len(dados),
            "suportado":tipo in("firebird","sqlserver","postgresql","mysql","sql_generico")}

@app.post("/banco/restaurar")
async def restaurar_banco(
    background_tasks:BackgroundTasks,arquivo:UploadFile=File(...),
    host:str=Form("localhost"),porta:int=Form(3306),usuario:str=Form("root"),
    senha:str=Form(""),banco_destino:str=Form(""),
):
    dados=await arquivo.read()
    tipo=detectar_tipo_banco(dados,arquivo.filename)
    job_id=str(uuid.uuid4())
    JOBS[job_id]={"status":"processando","tipo_banco":tipo,"arquivo":arquivo.filename,
                  "inicio":datetime.now().isoformat(),"banco_criado":None,"tabelas":[],"erro":None,"logs":[]}
    async def _bg():
        job=JOBS[job_id]
        try:
            conn=DBConnector(tipo="mysql",host=host,porta=porta,usuario=usuario,senha=senha,banco=banco_destino)
            nome=conn.restaurar_backup(dados,arquivo.filename)
            job["banco_criado"]=nome; conn.conectar(); job["tabelas"]=conn.listar_tabelas(); conn.fechar()
            job["status"]="concluido"
        except Exception as e:
            job["status"]="erro"; job["erro"]=f"{type(e).__name__}: {e}"; logger.exception("Restore")
    background_tasks.add_task(_bg)
    return {"job_id":job_id,"status":"iniciado","tipo_detectado":tipo}

@app.post("/banco/conectar")
async def testar_conexao(tipo:str=Form(...),host:str=Form("localhost"),porta:int=Form(3306),
    usuario:str=Form("root"),senha:str=Form(""),banco:str=Form("")):
    try:
        conn=DBConnector(tipo=tipo,host=host,porta=porta,usuario=usuario,senha=senha,banco=banco)
        conn.conectar(); tabelas=conn.listar_tabelas(); conn.fechar()
        return {"ok":True,"tabelas":tabelas,"total":len(tabelas)}
    except Exception as e:
        return {"ok":False,"erro":str(e)}

@app.post("/banco/schema")
async def schema_banco(tipo:str=Form(...),host:str=Form("localhost"),porta:int=Form(3306),
    usuario:str=Form("root"),senha:str=Form(""),banco:str=Form("")):
    try:
        conn=DBConnector(tipo=tipo,host=host,porta=porta,usuario=usuario,senha=senha,banco=banco)
        conn.conectar(); schema=conn.schema_completo(); conn.fechar()
        return schema
    except Exception as e:
        raise HTTPException(500,f"Erro: {e}")

@app.post("/banco/importar")
async def importar_banco(background_tasks:BackgroundTasks,
    tipo_origem:str=Form(...),host_origem:str=Form("localhost"),porta_origem:int=Form(3306),
    usuario_origem:str=Form("root"),senha_origem:str=Form(""),banco_origem:str=Form(""),
    host_destino:str=Form("localhost"),porta_destino:int=Form(3306),
    usuario_destino:str=Form("root"),senha_destino:str=Form(""),banco_destino:str=Form("")):
    job_id=str(uuid.uuid4())
    JOBS[job_id]={"status":"processando","progresso":0,"registros_migrados":0,"erro":None,"logs":[]}
    async def _bg():
        job=JOBS[job_id]
        try:
            o=DBConnector(tipo=tipo_origem,host=host_origem,porta=porta_origem,
                          usuario=usuario_origem,senha=senha_origem,banco=banco_origem)
            o.conectar()
            total=o.exportar_para_mysql({"host":host_destino,"porta":porta_destino,
                "usuario":usuario_destino,"senha":senha_destino,"banco":banco_destino})
            o.fechar(); job["registros_migrados"]=total; job["status"]="concluido"
        except Exception as e:
            job["status"]="erro"; job["erro"]=str(e); logger.exception("Migração")
    background_tasks.add_task(_bg)
    return {"job_id":job_id}

@app.post("/analisar")
async def analisar(arquivos:List[UploadFile]=File(...),tipo:Optional[str]=Form(None),
    empresa_id:int=Form(1),usar_grade:bool=Form(False),modo_codigo:str=Form("sequencial"),
    inicio_seq:int=Form(1),somente_com_estoque:bool=Form(False),
    incluir_todos_tipos_pessoa:bool=Form(False)):
    if len(arquivos)>MAX_ARQS: raise HTTPException(400,f"Máx {MAX_ARQS}")
    conteudos,total_bytes=[],0
    for arq in arquivos:
        d=await arq.read(); total_bytes+=len(d)
        if total_bytes>MAX_BYTES: raise HTTPException(413)
        conteudos.append((arq.filename,d))
    arqs_banco=[(n,d) for n,d in conteudos if any(n.lower().endswith(e) for e in DB_EXT)]
    arqs_plani=[(n,d) for n,d in conteudos if not any(n.lower().endswith(e) for e in DB_EXT)]
    if arqs_banco and not arqs_plani:
        tipo_b=detectar_tipo_banco(arqs_banco[0][1],arqs_banco[0][0])
        return {"tipo_arquivo":"banco_dados","tipo_banco":tipo_b,"arquivo":arqs_banco[0][0],
                "mensagem":f"Banco {tipo_b} detectado. Use /banco/restaurar."}
    dfs,erros,resumos=[],[],[]
    for nome,dados in arqs_plani:
        try:
            df=parser.parse(dados,nome); dfs.append(df)
            resumos.append({"nome":nome,"linhas":len(df),"colunas":list(df.columns),"ok":True})
        except Exception as e:
            erros.append({"nome":nome,"erro":str(e)})
            resumos.append({"nome":nome,"ok":False,"erro":str(e)})
    if not dfs: raise HTTPException(400,f"Nenhum arquivo lido: {erros}")
    df_pess,dfs2=detectar_arquivo_pessoas(dfs)
    df=_mesclar(dfs2 if df_pess is not None else dfs)
    colunas=list(df.columns); amostra=parser.amostra(df)
    if not tipo:
        tipo=_detectar_tipo(df,colunas)
        if not tipo:
            try: tipo=ollama.detectar_tipo(colunas,amostra)
            except: tipo=None
        if not tipo: raise HTTPException(422,"Tipo não detectado")
    info_pivot=detectar_estrutura_categorias(df,colunas)
    info_contas=None
    if tipo in("contas_pagar","contas_receber"):
        d2=classificar_df_contas(df); dist=d2["_tipo_conta"].value_counts().to_dict()
        info_contas={"distribuicao":dist,"total":len(df),**dist}
    try: res=ollama.mapear_colunas(tipo,colunas,amostra,empresa_id,info_pivot)
    except Exception as e:
        logger.warning(f"Ollama: {e}"); res={"mapeamento":{},"campos_ausentes":[],"confianca":0}
    return {"job_info":{"tipo":tipo,"total_linhas":len(df),"empresa_id":empresa_id,
        "usar_grade":usar_grade,"modo_codigo":modo_codigo,"inicio_seq":inicio_seq,
        "somente_com_estoque":somente_com_estoque,"incluir_todos_tipos_pessoa":incluir_todos_tipos_pessoa,
        "tem_arquivo_pessoas_extra":df_pess is not None},
        "arquivos":resumos,"erros_parse":erros,"colunas_origem":colunas,
        "mapeamento_sugerido":res.get("mapeamento",{}),"campos_ausentes":res.get("campos_ausentes",[]),
        "confianca_ia":res.get("confianca",0),"amostra_dados":amostra[:4],
        "info_pivot":info_pivot,"info_contas":info_contas}

@app.post("/importar")
async def importar(background_tasks:BackgroundTasks,arquivos:List[UploadFile]=File(...),
    tipo:str=Form(...),mapeamento_json:str=Form(...),empresa_id:int=Form(1),
    usar_grade:bool=Form(False),modo_codigo:str=Form("sequencial"),inicio_seq:int=Form(1),
    info_pivot_json:Optional[str]=Form(None),somente_com_estoque:bool=Form(False),
    incluir_todos_tipos_pessoa:bool=Form(False)):
    if len(arquivos)>MAX_ARQS: raise HTTPException(400)
    try: mapeamento=json.loads(mapeamento_json)
    except Exception as e: raise HTTPException(400,f"mapeamento_json inválido: {e}")
    info_pivot=None
    if info_pivot_json:
        try: info_pivot=json.loads(info_pivot_json)
        except: pass
    conteudos,total_bytes=[],0
    for arq in arquivos:
        d=await arq.read(); total_bytes+=len(d)
        if total_bytes>MAX_BYTES: raise HTTPException(413)
        conteudos.append((arq.filename,d))
    job_id=str(uuid.uuid4())
    JOBS[job_id]={"status":"aguardando","progresso":0,"total_linhas":0,"linhas_validas":0,
        "linhas_exportadas":0,"arquivos_resultado":[],"arquivos_meta":[],"grade_meta":[],"grade_chunks":[],
        "inicio":datetime.now().isoformat(),"fim":None,"erro_fatal":None,"logs":[]}
    background_tasks.add_task(_bg_importar,job_id,conteudos,tipo,mapeamento,empresa_id,
        usar_grade,modo_codigo,inicio_seq,info_pivot,somente_com_estoque,incluir_todos_tipos_pessoa)
    return {"job_id":job_id,"status":"iniciado"}

@app.get("/importar/{job_id}/status")
def status_job(job_id:str):
    job=JOBS.get(job_id)
    if not job: raise HTTPException(404)
    return {k:v for k,v in job.items() if k not in{"arquivos_resultado","grade_chunks"}}

@app.get("/importar/{job_id}/download")
def download(job_id:str,indice:int=0,tipo_arq:str="principal"):
    job=JOBS.get(job_id)
    if not job: raise HTTPException(404)
    if job["status"]!="concluido": raise HTTPException(400,"Job não concluído")
    if tipo_arq=="grade":
        chunks=job.get("grade_chunks",[])
        if indice>=len(chunks): raise HTTPException(404)
        bytes_arq=chunks[indice]["dados"]; nome_arq=chunks[indice]["nome"]; ext="xlsx"
    else:
        arqs=job.get("arquivos_resultado",[])
        if indice>=len(arqs): raise HTTPException(404)
        bytes_arq=arqs[indice]["dados"]; nome_arq=arqs[indice]["nome"]; ext=arqs[indice].get("ext","xlsx")
    mimes={"xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","xls":"application/vnd.ms-excel"}
    return StreamingResponse(io.BytesIO(bytes_arq),media_type=mimes.get(ext,"application/octet-stream"),
        headers={"Content-Disposition":f'attachment; filename="{nome_arq}"'})

@app.post("/importar/{job_id}/enviar_mysql")
async def enviar_mysql(
    job_id:str,
    host:str=Form("localhost"),porta:int=Form(3306),
    usuario:str=Form("root"),senha:str=Form(""),
    banco:str=Form("velo_importacao"),
):
    """Exporta os dados processados diretamente para tabelas MySQL no formato Velo."""
    job=JOBS.get(job_id)
    if not job: raise HTTPException(404,"Job não encontrado")
    if job["status"]!="concluido": raise HTTPException(400,"Job não concluído. Aguarde antes de exportar.")
    arquivos=job.get("arquivos_resultado",[])
    chunks=job.get("grade_chunks",[])
    if not arquivos and not chunks: raise HTTPException(400,"Nenhum dado disponível para exportar")
    resultados=[]; total_inseridos=0; total_erros=0
    try:
        conn=DBConnector(tipo="mysql",host=host,porta=porta,usuario=usuario,senha=senha,banco=banco)
        for arq in arquivos:
            registros=arq.get("registros"); tipo_velo=arq.get("tipo_velo")
            if not registros or not tipo_velo: continue
            res=conn.inserir_dados_velo(registros,tipo_velo)
            total_inseridos+=res["inseridos"]; total_erros+=res["erros"]
            resultados.append({"arquivo":arq["nome"],"tabela":res["tabela"],"inseridos":res["inseridos"],"erros":res["erros"]})
        for chunk in chunks:
            registros=chunk.get("registros")
            if not registros: continue
            res=conn.inserir_dados_velo(registros,"produtos_grade")
            total_inseridos+=res["inseridos"]; total_erros+=res["erros"]
            resultados.append({"arquivo":chunk["nome"],"tabela":res["tabela"],"inseridos":res["inseridos"],"erros":res["erros"]})
        return {"ok":True,"banco":banco,"total_inseridos":total_inseridos,"total_erros":total_erros,"detalhes":resultados}
    except Exception as e:
        logger.exception("Erro ao exportar para MySQL")
        raise HTTPException(500,f"Erro ao exportar para MySQL: {e}")

async def _bg_importar(job_id,conteudos,tipo,mapeamento,empresa_id,usar_grade,modo_codigo,inicio_seq,
    info_pivot,somente_com_estoque,incluir_todos_tipos_pessoa):
    job=JOBS[job_id]; logs=job["logs"]; job["status"]="processando"
    def log(m): logger.info(f"[{job_id[:8]}] {m}"); logs.append(m)
    try:
        dfs=[]
        for nome,dados in conteudos:
            log(f"Lendo '{nome}' ({len(dados):,} bytes)")
            df=parser.parse(dados,nome); dfs.append(df)
            log(f"  → {len(df)} linhas x {len(df.columns)} colunas")
        df_pess,dfs2=detectar_arquivo_pessoas(dfs)
        if df_pess is not None:
            log(f"Arquivo de pessoas: {len(df_pess)} registros"); dfs=dfs2
        df=_mesclar(dfs); job["total_linhas"]=len(df); job["progresso"]=10
        log(f"Total: {len(df)} linhas")
        if info_pivot and info_pivot.get("tem_pivot"):
            cp=info_pivot.get("col_produto"); ct=info_pivot.get("col_tipo_cat"); cv=info_pivot.get("col_valor_cat")
            if cp and ct and cv:
                log("Pivot de categorias..."); df=pivotar_categorias(df,cp,ct,cv)
                log(f"Pivot OK: {len(df)} produtos")
        job["progresso"]=20
        df_grade=pd.DataFrame()
        if usar_grade and tipo in("produtos_simples","produtos_grade"):
            t_cols=[c for c in df.columns if c.lower().startswith("t") and c[1:].isdigit()]
            if t_cols:
                log("Grade wide→long...")
                col_id=_col(df,["codigo","cod","id"]); col_pv=_col(df,["preco","preco_venda","valor_venda"])
                col_pc=_col(df,["custo","preco_custo"])
                df_grade=grade_wide_to_long(df,col_produto_id=col_id or "codigo",
                    col_preco_venda=col_pv,col_preco_custo=col_pc,empresa_id=empresa_id)
                log(f"Grade: {len(df_grade)} itens")
        job["progresso"]=30
        mc={k:v for k,v in mapeamento.items() if v and v!="(ignorar)" and k in df.columns}
        df=df.rename(columns=mc)
        df=_consolidar_colunas_duplicadas(df,log)
        for campo in("Código da Empresa","EmpresaId"):
            if campo not in df.columns: df[campo]=str(empresa_id)
        job["progresso"]=40
        if tipo in("clientes","fornecedores"):
            col_tp=_col(df,["tipo_pessoa","tipos","tipo","perfil"])
            if col_tp:
                log(f"Tipo pessoa: '{col_tp}'")
                flags=df[col_tp].astype(str).apply(interpretar_tipo_pessoa)
                for campo in["Cliente","Fornecedor","Forn. de produto","Forn. de serviço","Forn. Transp."]:
                    df.loc[:,campo]=flags.apply(lambda x:x.get(campo,"0"))
                if not incluir_todos_tipos_pessoa:
                    antes=len(df)
                    df=df[df[col_tp].astype(str).apply(deve_importar_pessoa)].reset_index(drop=True)
                    log(f"Filtro tipo: {antes}→{len(df)}")
            _processar_endereco(df,log)
        _aplicar_padrao(df,tipo,empresa_id); job["progresso"]=50
        log("Transformações..."); df=aplicar_transformacoes_velo(df,tipo); job["progresso"]=60
        if tipo in("produtos_simples","produtos_grade"):
            df=aplicar_modo_codigo(df,modo_codigo,inicio_seq)
            log(f"Códigos ({modo_codigo}, início={inicio_seq})")
        if somente_com_estoque and tipo in("produtos_simples","produtos_grade"):
            antes=len(df); df,df_grade=filtrar_produtos_com_estoque(df,df_grade)
            log(f"Filtro estoque: {antes}→{len(df)}")
        job["progresso"]=70
        if tipo in("contas_pagar","contas_receber"):
            log("Classificando contas...")
            if df_pess is not None:
                col_ic=_col(df,["Código da Pessoa","codpessoa","pessoa"])
                col_ip=_col(df_pess,["pessoa","id","codigo"])
                col_np=_col(df_pess,["razao_social","nome"])
                col_cp=_col(df_pess,["cnpj","cpf","cpfcnpj"])
                if col_ic and col_ip and col_np:
                    df=enriquecer_com_pessoas(df,df_pess,col_ic,col_ip,col_np,col_cp)
                    log("Nomes adicionados às contas")
            grupos=separar_contas(df); arqs_res,arqs_meta=[],[]
            for tipo_c,df_t in grupos.items():
                label=LABELS_CONTA[tipo_c]; df_t=aplicar_transformacoes_velo(df_t,tipo_c)
                max_l=estimar_linhas_max(df_t,10*1024*1024); chs=dividir_em_chunks(df_t,max_l)
                for i,ch in enumerate(chs):
                    suf=f"_parte{i+1}" if len(chs)>1 else ""
                    recs=ch.to_dict(orient="records")
                    bd,ext=exporter.exportar(recs,tipo_c)
                    nm=f"{label}{suf}.{ext}"
                    arqs_res.append({"nome":nm,"ext":ext,"dados":bd,"label":f"{label.replace('_',' ')}{suf}","linhas":len(ch),"tipo_velo":tipo_c,"registros":recs})
                    arqs_meta.append({"nome":nm,"label":arqs_res[-1]["label"],"linhas":len(ch),"indice":len(arqs_res)-1})
                    log(f"{label}{suf}: {len(ch)} → {nm}")
            job["arquivos_resultado"]=arqs_res; job["arquivos_meta"]=arqs_meta
            job["linhas_exportadas"]=sum(a["linhas"] for a in arqs_res)
            job["progresso"]=100; job["status"]="concluido"; job["fim"]=datetime.now().isoformat()
            log(f"Concluído: {job['linhas_exportadas']} em {len(arqs_res)} arquivo(s)"); return
        job["progresso"]=80
        dados_l=df.to_dict(orient="records")
        log(f"Exportando {len(dados_l)} registros...")
        bd,ext=exporter.exportar(dados_l,tipo); nm=f"importacao_{job_id[:8]}.{ext}"
        arqs_res=[{"nome":nm,"ext":ext,"dados":bd,"label":tipo,"linhas":len(dados_l),"tipo_velo":tipo,"registros":dados_l}]
        arqs_meta=[{"nome":nm,"label":tipo,"linhas":len(dados_l),"indice":0}]
        grade_chunks,grade_meta=[],[]
        if not df_grade.empty:
            max_g=estimar_linhas_max(df_grade,5*1024*1024); chs=dividir_em_chunks(df_grade,max_g)
            for i,ch in enumerate(chs):
                nm_g=f"grade_parte{i+1}_de{len(chs)}.xlsx"
                recs_g=ch.to_dict(orient="records")
                bg=exporter.exportar_xlsx(recs_g,"produtos_grade")
                grade_chunks.append({"nome":nm_g,"dados":bg,"linhas":len(ch),"registros":recs_g})
                grade_meta.append({"nome":nm_g,"linhas":len(ch),"indice":i})
                log(f"Grade {i+1}/{len(chs)}: {len(ch)} → {nm_g}")
        job["arquivos_resultado"]=arqs_res; job["arquivos_meta"]=arqs_meta
        job["grade_chunks"]=grade_chunks; job["grade_meta"]=grade_meta
        job["linhas_exportadas"]=len(dados_l); job["linhas_validas"]=len(dados_l)
        job["progresso"]=100; job["status"]="concluido"; job["fim"]=datetime.now().isoformat()
        log(f"Concluído: {len(dados_l)} registros")
    except Exception as e:
        job["status"]="erro"; job["erro_fatal"]=f"{type(e).__name__}: {e}"
        job["fim"]=datetime.now().isoformat(); logger.exception(f"[{job_id[:8]}]"); logs.append(f"ERRO: {e}")

def _mesclar(dfs):
    if not dfs: return pd.DataFrame()
    if len(dfs)==1: return dfs[0]
    cs=[set(df.columns) for df in dfs]
    if all(c==cs[0] for c in cs): return pd.concat(dfs,ignore_index=True)
    base=dfs[0]
    for df in dfs[1:]:
        comuns=list(set(base.columns)&set(df.columns))
        if comuns: base=base.merge(df.drop_duplicates(subset=comuns[:1]),on=comuns[:1],how="left")
        else: base=pd.concat([base,df],ignore_index=True)
    return base

def _col(df,candidatos):
    lo={c.lower():c for c in df.columns}
    for c in candidatos:
        if c.lower() in lo: return lo[c.lower()]
    return None

def _consolidar_colunas_duplicadas(df,log=None):
    if df.empty or not df.columns.duplicated().any():
        return df

    duplicadas=[str(c) for c in pd.unique(df.columns[df.columns.duplicated(keep=False)])]
    out=pd.DataFrame(index=df.index)

    for col in pd.unique(df.columns):
        bloco=df.loc[:,df.columns==col]
        if bloco.shape[1]==1:
            out[col]=bloco.iloc[:,0]
            continue

        bloco=bloco.copy()
        for i in range(bloco.shape[1]):
            s=bloco.iloc[:,i]
            vazio=s.isna() | s.astype(str).str.strip().str.lower().isin(_VAZIOS_COALESCE)
            bloco.iloc[:,i]=s.mask(vazio)

        out[col]=bloco.bfill(axis=1).iloc[:,0].fillna("")

    if log:
        prev=", ".join(duplicadas[:6]); suf="..." if len(duplicadas)>6 else ""
        log(f"Colunas duplicadas consolidadas: {prev}{suf}")

    return out

def _detectar_tipo(df,colunas):
    lo={c.lower() for c in colunas}
    if any(c in lo for c in["vencimento","vencimento_parcela","data_vencimento"]):
        if any(c in lo for c in["valor","valor_conta","valor_total"]): return "contas_receber"
    if any(c in lo for c in["cpfcnpj","cpf","cnpj"]):
        if any(c in lo for c in["nome","razao_social","fantasia"]): return "clientes"
    if any(c in lo for c in["ncm","ncm_id","codigo_barras","ean"]):
        return "produtos_simples"
    if any(c in lo for c in["preco","preco_venda"]):
        if any(c in lo for c in["nome","descricao"]): return "produtos_simples"
    return None

def _aplicar_padrao(df,tipo,empresa_id):
    p={"clientes":{"Isento I.E.":"1","Simples Nacional":"1","Cliente":"1","Ativo":"1"},
       "fornecedores":{"Isento I.E.":"1","Simples Nacional":"1","Fornecedor":"1","Ativo":"1"},
       "produtos_simples":{"Ativo":"1","Balança":"0","Balança Checkout":"0","Unidade":"UN"}}.get(tipo,{})
    for campo,valor in p.items():
        if campo not in df.columns: df[campo]=valor
        else: df.loc[df[campo].fillna("").eq(""),campo]=valor

def _processar_endereco(df,log):
    if "Cidade" in df.columns:
        cuf=df["Cidade"].apply(separar_cidade_uf)
        df.loc[:,"Cidade"]=cuf.apply(lambda x:limpar_string(x[0],50))
        if "Estado" not in df.columns or df["Estado"].fillna("").eq("").all():
            df.loc[:,"Estado"]=cuf.apply(lambda x:x[1]); log("Cidade+UF separados")
    col_end=_col(df,["endereco","endereço","logradouro_completo","end"])
    if col_end and "Logradouro" not in df.columns:
        pts=df[col_end].apply(separar_endereco)
        df.loc[:,"Logradouro"]=pts.apply(lambda x:limpar_string(x["logradouro"],100))
        if "Número" not in df.columns: df.loc[:,"Número"]=pts.apply(lambda x:x["numero"])
        if "Bairro" not in df.columns: df.loc[:,"Bairro"]=pts.apply(lambda x:limpar_string(x["bairro"],50))
        if "CEP" not in df.columns: df.loc[:,"CEP"]=pts.apply(lambda x:x["cep"])
        log(f"Endereço separado: {col_end}")