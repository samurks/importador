import { useState, useCallback, useRef, useEffect } from "react";

const API       = "http://localhost:8000";
const MAX_ARQ   = 15;
const MAX_BYTES = 5 * 1024 ** 3;

// ─── API ──────────────────────────────────────────────────────
async function reqJson(url, opts = {}) {
  const r = await fetch(API + url, opts);
  const d = await r.json().catch(() => ({ detail: `HTTP ${r.status}` }));
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : d.erros?.join(" | ") || `Erro ${r.status}`);
  return d;
}

// Upload com progresso via XMLHttpRequest
function uploadComProgresso(url, formData, onProgresso) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", API + url);
    xhr.upload.onprogress = e => { if (e.lengthComputable) onProgresso(Math.round(e.loaded / e.total * 100)); };
    xhr.onload = () => {
      try {
        const d = JSON.parse(xhr.responseText);
        if (xhr.status >= 400) reject(new Error(d.detail || `Erro ${xhr.status}`));
        else resolve(d);
      } catch { reject(new Error("Resposta inválida do servidor")); }
    };
    xhr.onerror = () => reject(new Error("Erro de conexão com o servidor"));
    xhr.send(formData);
  });
}

async function apiAnalisar(arquivos, tipo, empresaId, usarGrade, modoCodigo, inicioSeq, somenteEstoque, todosTiposPessoa, onProgresso) {
  const f = new FormData();
  arquivos.forEach(a => f.append("arquivos", a));
  if (tipo)      f.append("tipo", tipo);
  f.append("empresa_id",  empresaId);
  f.append("usar_grade",  usarGrade);
  f.append("modo_codigo", modoCodigo);
  f.append("inicio_seq",  inicioSeq);
  f.append("somente_com_estoque", somenteEstoque);
  f.append("incluir_todos_tipos_pessoa", todosTiposPessoa);
  return uploadComProgresso("/analisar", f, onProgresso);
}

async function apiImportar(arquivos, tipo, mapeamento, empresaId, formatoSaida, usarGrade, modoCodigo, inicioSeq, infoPivot, somenteEstoque, todosTiposPessoa, onProgresso) {
  const f = new FormData();
  arquivos.forEach(a => f.append("arquivos", a));
  f.append("tipo",            tipo);
  f.append("mapeamento_json", JSON.stringify(mapeamento));
  f.append("empresa_id",      empresaId);
  // formato_saida agora é automático (contas=XLS, resto=XLSX)
  f.append("usar_grade",      usarGrade);
  f.append("modo_codigo",     modoCodigo);
  f.append("inicio_seq",      inicioSeq);
  if (infoPivot) f.append("info_pivot_json", JSON.stringify(infoPivot));
  f.append("somente_com_estoque", somenteEstoque);
  f.append("incluir_todos_tipos_pessoa", todosTiposPessoa);
  return uploadComProgresso("/importar", f, onProgresso);
}

async function apiStatus(jobId) { return reqJson(`/importar/${jobId}/status`); }
async function apiOllama()      { try { return await reqJson("/ollama/status"); } catch { return { online: false }; } }

async function apiEnviarMysql(jobId, cfg) {
  const f = new FormData();
  f.append("host",    cfg.host);
  f.append("porta",   cfg.porta);
  f.append("usuario", cfg.usuario);
  f.append("senha",   cfg.senha);
  f.append("banco",   cfg.banco);
  return reqJson(`/importar/${jobId}/enviar_mysql`, { method: "POST", body: f });
}

async function apiDetectarBanco(arquivo) {
  const f = new FormData(); f.append("arquivo", arquivo);
  return reqJson("/banco/detectar", { method:"POST", body:f });
}
async function apiRestaurarBanco(arquivo, cfg) {
  const f = new FormData(); f.append("arquivo", arquivo);
  f.append("host",   cfg.host);   f.append("porta",  cfg.porta);
  f.append("usuario",cfg.usuario);f.append("senha",  cfg.senha);
  f.append("banco_destino", cfg.banco);
  return reqJson("/banco/restaurar", { method:"POST", body:f });
}
async function apiConectarBanco(cfg) {
  const f = new FormData();
  f.append("tipo", cfg.tipo); f.append("host", cfg.host);
  f.append("porta",cfg.porta);f.append("usuario",cfg.usuario);
  f.append("senha",cfg.senha);f.append("banco",cfg.banco);
  return reqJson("/banco/conectar", { method:"POST", body:f });
}
async function apiBancoStatus(jobId) { return reqJson(`/importar/${jobId}/status`); }

// ─── CONSTANTES ───────────────────────────────────────────────
const TIPOS = [
  { value: "clientes",         label: "Clientes / Fornecedores", icon: "👥", saida: "xlsx" },
  { value: "fornecedores",     label: "Fornecedores",            icon: "🏭", saida: "xlsx" },
  { value: "produtos_simples", label: "Produtos",                icon: "📦", saida: "xlsx", suporta_grade: true },
  { value: "contas_pagar",     label: "Contas a Pagar",           icon: "💸", saida: "xls"  },
  { value: "contas_receber",   label: "Contas a Receber",         icon: "💰", saida: "xls"  },
  { value: "banco_dados",      label: "Banco de Dados",           icon: "🗄️", saida: "mysql", is_banco: true },
];

const FORMATOS = [
  { value: "xlsx", label: "XLSX", desc: "Clientes, Produtos, Grade" },
  { value: "xls",  label: "XLS",  desc: "Contas a Pagar/Receber (Velo)" },
];

const MODOS_CODIGO = [
  { value: "sequencial", label: "Sequencial automático",  desc: "Gera 1, 2, 3... automaticamente" },
  { value: "origem",     label: "Usar coluna de origem",  desc: "Usa o código/ID do arquivo original" },
  { value: "barras",     label: "Usar código de barras",  desc: "Usa o EAN/código de barras como ID" },
];

// ─── UTILS ────────────────────────────────────────────────────
const fmtBytes = b => b < 1048576 ? (b/1024).toFixed(1)+" KB" : (b/1048576).toFixed(1)+" MB";
const fmtNum   = n => Number(n||0).toLocaleString("pt-BR");

function totalBytes(arquivos) { return arquivos.reduce((s, a) => s + a.size, 0); }

// ─── COMPONENTES ──────────────────────────────────────────────
function OllamaStatus({ info }) {
  return (
    <div style={{ display:"flex", alignItems:"center", gap:8 }}>
      <span style={{ width:8, height:8, borderRadius:"50%", background: info.online?"#22c55e":"#ef4444", boxShadow:`0 0 0 3px ${info.online?"#22c55e":"#ef4444"}33`, display:"inline-block", animation: info.online?"pulse 2s infinite":"none" }} />
      <span style={{ fontSize:12, color: info.online?"#22c55e":"#ef4444", fontFamily:"monospace" }}>
        Ollama {info.online?"online":"offline"}{info.online && info.modelos?.[0] && ` · ${info.modelos[0]}`}
      </span>
    </div>
  );
}

function Steps({ etapa }) {
  const labels = ["Arquivos","Análise IA","Revisar","Importar","Concluído"];
  return (
    <div style={{ display:"flex", alignItems:"center", marginBottom:40 }}>
      {labels.map((label, i) => (
        <div key={i} style={{ display:"flex", alignItems:"center", flex: i<4?1:"none" }}>
          <div style={{ display:"flex", flexDirection:"column", alignItems:"center", gap:4 }}>
            <div style={{ width:28, height:28, borderRadius:"50%", background: i<etapa?"#6366f1":i===etapa?"#6366f1":"#1e293b", border: i===etapa?"2px solid #818cf8":"none", display:"flex", alignItems:"center", justifyContent:"center", fontSize:11, fontWeight:600, color: i<=etapa?"#fff":"#475569", boxShadow: i===etapa?"0 0 0 4px #6366f120":"none", transition:"all .3s" }}>
              {i<etapa?"✓":i+1}
            </div>
            <span style={{ fontSize:10, color: i<=etapa?"#94a3b8":"#334155", whiteSpace:"nowrap" }}>{label}</span>
          </div>
          {i<4 && <div style={{ flex:1, height:1, background: i<etapa?"#6366f1":"#1e293b", margin:"0 4px", marginBottom:18, transition:"background .3s" }} />}
        </div>
      ))}
    </div>
  );
}

function ProgressBar({ value, status, label }) {
  const cor = { processando:"#6366f1", concluido:"#22c55e", erro:"#ef4444" }[status] || "#6366f1";
  return (
    <div>
      {label && <div style={{ fontSize:12, color:"#64748b", marginBottom:6 }}>{label}</div>}
      <div style={{ height:5, background:"#1e293b", borderRadius:4, overflow:"hidden" }}>
        <div style={{ width:`${value}%`, height:"100%", background:cor, borderRadius:4, transition:"width .3s", boxShadow:`0 0 10px ${cor}80` }} />
      </div>
      <div style={{ marginTop:4, display:"flex", justifyContent:"space-between", fontSize:11, color:"#475569" }}>
        <span style={{ textTransform:"capitalize" }}>{status||"aguardando"}</span>
        <span>{value}%</span>
      </div>
    </div>
  );
}

// Multi-arquivo dropzone
function MultiDropZone({ arquivos, onAdicionar, onRemover }) {
  const [drag, setDrag] = useState(false);
  const ref = useRef();

  const adicionar = useCallback((novos) => {
    const lista = Array.from(novos);
    const total = [...arquivos, ...lista];
    if (total.length > MAX_ARQ) { alert(`Máximo de ${MAX_ARQ} arquivos.`); return; }
    if (totalBytes(total) > MAX_BYTES) { alert("Total de arquivos excede 5 GB."); return; }
    onAdicionar(lista);
  }, [arquivos, onAdicionar]);

  return (
    <div>
      <div
        onClick={() => ref.current.click()}
        onDragOver={e => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={e => { e.preventDefault(); setDrag(false); adicionar(e.dataTransfer.files); }}
        style={{ border: drag?"2px solid #6366f1":"2px dashed #334155", borderRadius:16, padding:"32px 24px", textAlign:"center", cursor:"pointer", background: drag?"#6366f108":"#0f172a", transition:"all .2s" }}
      >
        <input ref={ref} type="file" multiple accept=".csv,.xlsx,.xls,.json"
          style={{ display:"none" }} onChange={e => adicionar(e.target.files)} />
        {arquivos.length === 0 ? (
          <div>
            <div style={{ fontSize:40, marginBottom:10, opacity:.3 }}>⬆</div>
            <div style={{ color:"#94a3b8", fontSize:15 }}>
              Arraste ou <span style={{ color:"#6366f1" }}>clique para selecionar</span>
            </div>
            <div style={{ color:"#475569", fontSize:12, marginTop:6 }}>CSV · XLSX · XLS · JSON — até {MAX_ARQ} arquivos · máx 5 GB total</div>
          </div>
        ) : (
          <div style={{ color:"#64748b", fontSize:13 }}>
            + Arraste ou clique para adicionar mais arquivos
            <span style={{ color:"#475569", fontSize:11, marginLeft:8 }}>({arquivos.length}/{MAX_ARQ})</span>
          </div>
        )}
      </div>

      {/* Lista de arquivos */}
      {arquivos.length > 0 && (
        <div style={{ marginTop:12, display:"flex", flexDirection:"column", gap:6 }}>
          {arquivos.map((arq, i) => (
            <div key={i} style={{ display:"flex", alignItems:"center", gap:10, background:"#0f172a", borderRadius:8, padding:"8px 12px" }}>
              <span style={{ fontSize:18 }}>📄</span>
              <div style={{ flex:1, minWidth:0 }}>
                <div style={{ fontSize:13, color:"#e2e8f0", overflow:"hidden", textOverflow:"ellipsis", whiteSpace:"nowrap" }}>{arq.name}</div>
                <div style={{ fontSize:11, color:"#475569" }}>{fmtBytes(arq.size)}</div>
              </div>
              <button onClick={() => onRemover(i)} style={{ background:"none", border:"none", color:"#475569", cursor:"pointer", fontSize:18, lineHeight:1, padding:"2px 6px" }}>×</button>
            </div>
          ))}
          <div style={{ fontSize:11, color:"#475569", textAlign:"right", marginTop:2 }}>
            Total: {fmtBytes(totalBytes(arquivos))} · {arquivos.length} arquivo(s)
          </div>
        </div>
      )}
    </div>
  );
}

function ModoCodigo({ value, onChange, inicioSeq, onInicioSeq }) {
  return (
    <div>
      <label style={{ fontSize:12, color:"#64748b", display:"block", marginBottom:10 }}>MODO DE GERAÇÃO DE CÓDIGO (ID)</label>
      <div style={{ display:"flex", flexDirection:"column", gap:6 }}>
        {MODOS_CODIGO.map(m => (
          <label key={m.value} style={{ display:"flex", alignItems:"flex-start", gap:10, padding:"10px 14px", background: value===m.value?"#6366f115":"#0f172a", border: `1.5px solid ${value===m.value?"#6366f1":"#1e293b"}`, borderRadius:10, cursor:"pointer", transition:"all .15s" }}>
            <input type="radio" name="modo_codigo" value={m.value} checked={value===m.value} onChange={() => onChange(m.value)}
              style={{ marginTop:3, accentColor:"#6366f1" }} />
            <div>
              <div style={{ fontSize:13, fontWeight:500, color: value===m.value?"#a5b4fc":"#94a3b8" }}>{m.label}</div>
              <div style={{ fontSize:11, color:"#475569", marginTop:2 }}>{m.desc}</div>
            </div>
          </label>
        ))}
      </div>
      {value === "sequencial" && (
        <div style={{ marginTop:10, display:"flex", alignItems:"center", gap:10 }}>
          <label style={{ fontSize:12, color:"#64748b", whiteSpace:"nowrap" }}>Iniciar em:</label>
          <input type="number" min={1} value={inicioSeq} onChange={e => onInicioSeq(Number(e.target.value))}
            style={{ width:90, background:"#0f172a", border:"1px solid #1e293b", borderRadius:8, padding:"7px 12px", color:"#e2e8f0", fontSize:14 }} />
          <span style={{ fontSize:11, color:"#475569" }}>útil quando já há registros no Velo</span>
        </div>
      )}
    </div>
  );
}

function InfoGrade({ info }) {
  if (!info?.disponivel) return null;
  return (
    <div style={{ background:"#0f172a", borderRadius:10, padding:16, marginTop:12 }}>
      <div style={{ fontSize:12, color:"#64748b", marginBottom:10 }}>ANÁLISE DE GRADE DETECTADA</div>
      <div style={{ display:"grid", gridTemplateColumns:"repeat(2,1fr)", gap:8 }}>
        {[
          { label:"Produtos simples",   val: fmtNum(info.produtos_que_viram_simples), cor:"#22c55e" },
          { label:"Produtos com grade", val: fmtNum(info.produtos_que_viram_grade),   cor:"#6366f1" },
          { label:"Linhas com tamanho", val: fmtNum(info.linhas_com_tamanho),         cor:"#a5b4fc" },
          { label:"Total de linhas",    val: fmtNum(info.total_linhas),               cor:"#64748b" },
        ].map(s => (
          <div key={s.label} style={{ background:"#1e293b", borderRadius:8, padding:"10px 12px" }}>
            <div style={{ fontSize:18, fontWeight:700, color:s.cor }}>{s.val}</div>
            <div style={{ fontSize:11, color:"#475569", marginTop:2 }}>{s.label}</div>
          </div>
        ))}
      </div>
      {info.tamanhos_encontrados?.length > 0 && (
        <div style={{ marginTop:10, display:"flex", flexWrap:"wrap", gap:4 }}>
          {info.tamanhos_encontrados.slice(0,25).map(t => (
            <span key={t} style={{ fontSize:10, padding:"2px 8px", background:"#6366f120", color:"#a5b4fc", borderRadius:20, fontFamily:"monospace" }}>{t}</span>
          ))}
        </div>
      )}
    </div>
  );
}

function ArquivosPanel({ arquivos, erros }) {
  if (!arquivos?.length) return null;
  return (
    <div style={{ background:"#0f172a", borderRadius:10, overflow:"hidden", marginBottom:12 }}>
      <div style={{ padding:"8px 14px", fontSize:12, color:"#64748b", borderBottom:"1px solid #1e293b" }}>
        ARQUIVOS PROCESSADOS
      </div>
      {arquivos.map((a, i) => (
        <div key={i} style={{ padding:"8px 14px", display:"flex", alignItems:"center", gap:10, fontSize:12, borderBottom:"1px solid #0f172a" }}>
          <span>{a.ok ? "✓" : "✗"}</span>
          <span style={{ flex:1, color: a.ok?"#94a3b8":"#fca5a5", overflow:"hidden", textOverflow:"ellipsis", whiteSpace:"nowrap" }}>{a.nome}</span>
          {a.ok
            ? <span style={{ color:"#475569" }}>{fmtNum(a.linhas)} linhas</span>
            : <span style={{ color:"#fca5a5", fontSize:11 }}>{a.erro}</span>
          }
        </div>
      ))}
    </div>
  );
}

function MapeamentoEditor({ analise, mapeamento, onChange }) {
  const camposVelo = analise
    ? [...new Set(Object.values(analise.mapeamento_sugerido||{}).filter(Boolean))]
    : [];
  const valoresPadrao = analise?.valores_padrao || {};

  return (
    <div>
      <div style={{ display:"grid", gridTemplateColumns:"1fr 20px 1fr", gap:"6px 8px", fontSize:11, color:"#64748b", marginBottom:8, padding:"0 4px" }}>
        <span>Coluna de origem</span><span /><span>Campo Velo</span>
      </div>
      <div style={{ display:"flex", flexDirection:"column", gap:5, maxHeight:320, overflowY:"auto", paddingRight:4 }}>
        {analise?.colunas_origem?.map(col => {
          const atual = mapeamento[col];
          const ignorar = !atual || atual === "(ignorar)";
          return (
            <div key={col} style={{ display:"grid", gridTemplateColumns:"1fr 20px 1fr", gap:8, alignItems:"center" }}>
              <div style={{ background:"#1e293b", borderRadius:7, padding:"6px 10px", fontSize:11, color:"#94a3b8", fontFamily:"monospace", overflow:"hidden", textOverflow:"ellipsis", whiteSpace:"nowrap" }}>{col}</div>
              <div style={{ textAlign:"center", color:"#334155", fontSize:13 }}>→</div>
              <select value={atual||"(ignorar)"} onChange={e => onChange({ ...mapeamento, [col]: e.target.value==="(ignorar)"?null:e.target.value })}
                style={{ background: ignorar?"#1e293b":"#1a1f3a", border: `1.5px solid ${ignorar?"#1e293b":"#4f46e5"}`, borderRadius:7, padding:"6px 10px", fontSize:11, color: ignorar?"#475569":"#a5b4fc", cursor:"pointer", width:"100%" }}>
                <option value="(ignorar)">(ignorar)</option>
                {camposVelo.map(c => <option key={c} value={c}>{c}</option>)}
                {atual && !camposVelo.includes(atual) && <option value={atual}>{atual}</option>}
              </select>
            </div>
          );
        })}
      </div>

      {Object.keys(valoresPadrao).length > 0 && (
        <div style={{ marginTop:10, padding:"10px 12px", background:"#0f172a", borderRadius:8, fontSize:11 }}>
          <div style={{ color:"#64748b", marginBottom:6 }}>VALORES PADRÃO APLICADOS</div>
          <div style={{ display:"flex", flexWrap:"wrap", gap:4 }}>
            {Object.entries(valoresPadrao).map(([k,v]) => (
              <span key={k} style={{ background:"#14532d20", color:"#86efac", padding:"2px 8px", borderRadius:20, fontFamily:"monospace" }}>{k}={v}</span>
            ))}
          </div>
        </div>
      )}

      {analise?.campos_ausentes?.length > 0 && (
        <div style={{ marginTop:8, padding:"10px 12px", background:"#7f1d1d20", border:"1px solid #7f1d1d", borderRadius:8, fontSize:12 }}>
          <span style={{ color:"#fca5a5", fontWeight:600 }}>⚠ Obrigatórios sem mapeamento: </span>
          <span style={{ color:"#fca5a5" }}>{analise.campos_ausentes.join(", ")}</span>
        </div>
      )}

      {analise?.confianca_ia > 0 && (
        <div style={{ marginTop:8, display:"flex", alignItems:"center", gap:8, fontSize:11, color:"#475569" }}>
          <span>Confiança da IA:</span>
          <div style={{ flex:1, height:4, background:"#1e293b", borderRadius:4, overflow:"hidden" }}>
            <div style={{ width:`${analise.confianca_ia*100}%`, height:"100%", background: analise.confianca_ia>0.7?"#22c55e":analise.confianca_ia>0.4?"#eab308":"#ef4444", borderRadius:4, transition:"width 1s ease" }} />
          </div>
          <span style={{ minWidth:30 }}>{Math.round(analise.confianca_ia*100)}%</span>
        </div>
      )}
    </div>
  );
}

function InfoContas({ info }) {
  if (!info) return null;
  const items = [
    { label: "Contas a Receber", val: info.a_receber || 0, cor: "#22c55e" },
    { label: "Contas Recebidas", val: info.recebida  || 0, cor: "#a5b4fc" },
    { label: "Contas a Pagar",   val: info.a_pagar   || 0, cor: "#ef4444" },
    { label: "Contas Pagas",     val: info.paga      || 0, cor: "#64748b" },
  ].filter(i => i.val > 0);
  return (
    <div style={{ background:"#0f172a", borderRadius:10, padding:16, marginTop:12 }}>
      <div style={{ fontSize:12, color:"#64748b", marginBottom:10 }}>
        🗂 CLASSIFICAÇÃO AUTOMÁTICA DE CONTAS — {fmtNum(info.total)} registros
      </div>
      <div style={{ display:"grid", gridTemplateColumns:`repeat(${items.length},1fr)`, gap:8 }}>
        {items.map(s => (
          <div key={s.label} style={{ background:"#1e293b", borderRadius:8, padding:"10px 12px" }}>
            <div style={{ fontSize:20, fontWeight:700, color:s.cor }}>{fmtNum(s.val)}</div>
            <div style={{ fontSize:11, color:"#475569", marginTop:2 }}>{s.label}</div>
          </div>
        ))}
      </div>
      <div style={{ marginTop:10, fontSize:11, color:"#475569" }}>
        Os arquivos serão gerados separadamente por tipo. Contas grandes serão divididas automaticamente.
      </div>
    </div>
  );
}

function ErrosPanel({ resumo }) {
  const [exp, setExp] = useState(false);
  if (!resumo) return null;
  const { total_erros, total_avisos, detalhes } = resumo;
  if (!total_erros && !total_avisos) return (
    <div style={{ padding:"10px 14px", background:"#14532d20", border:"1px solid #14532d", borderRadius:8, fontSize:13, color:"#86efac" }}>
      ✓ Nenhum problema na amostra
    </div>
  );
  return (
    <div style={{ background:"#1e293b", borderRadius:10, overflow:"hidden" }}>
      <div onClick={() => setExp(!exp)} style={{ padding:"10px 14px", cursor:"pointer", display:"flex", justifyContent:"space-between" }}>
        <span style={{ fontSize:13 }}>
          {total_erros > 0 && <span style={{ color:"#fca5a5" }}>✗ {total_erros} erros  </span>}
          {total_avisos > 0 && <span style={{ color:"#fde68a" }}>⚠ {total_avisos} avisos</span>}
        </span>
        <span style={{ color:"#475569", fontSize:11 }}>{exp?"▲ fechar":"▼ detalhes"}</span>
      </div>
      {exp && detalhes?.slice(0,30).map((e,i) => (
        <div key={i} style={{ borderTop:"1px solid #0f172a", padding:"5px 14px", display:"grid", gridTemplateColumns:"36px 100px 1fr", gap:8, fontSize:11 }}>
          <span style={{ color: e.nivel==="erro"?"#fca5a5":"#fde68a" }}>L{e.linha}</span>
          <span style={{ color:"#64748b", fontFamily:"monospace", overflow:"hidden", textOverflow:"ellipsis" }}>{e.coluna?.slice(0,14)}</span>
          <span style={{ color:"#94a3b8" }}>{e.mensagem}</span>
        </div>
      ))}
    </div>
  );
}

function LogPanel({ logs }) {
  const ref = useRef();
  useEffect(() => { if (ref.current) ref.current.scrollTop = ref.current.scrollHeight; }, [logs]);
  if (!logs?.length) return null;
  return (
    <div ref={ref} style={{ background:"#0f172a", borderRadius:8, padding:"10px 14px", maxHeight:140, overflowY:"auto", marginTop:12 }}>
      {logs.map((l,i) => (
        <div key={i} style={{ fontSize:11, color: l.startsWith("ERRO")?"#fca5a5":"#475569", fontFamily:"monospace", lineHeight:1.9 }}>
          <span style={{ color:"#334155" }}>{String(i+1).padStart(2,"0")} </span>{l}
        </div>
      ))}
    </div>
  );
}

function Toggle({ value, onChange, label, desc }) {
  return (
    <label style={{ display:"flex", alignItems:"flex-start", gap:10, cursor:"pointer", userSelect:"none" }}>
      <div onClick={() => onChange(!value)} style={{ width:40, height:22, borderRadius:11, background: value?"#6366f1":"#1e293b", position:"relative", transition:"background .2s", cursor:"pointer", border:`1px solid ${value?"#818cf8":"#334155"}`, flexShrink:0, marginTop:2 }}>
        <div style={{ width:16, height:16, borderRadius:"50%", background:"#fff", position:"absolute", top:2, left: value?20:2, transition:"left .2s", boxShadow:"0 1px 3px #00000060" }} />
      </div>
      <div>
        <div style={{ fontSize:13, color:"#e2e8f0", fontWeight:500 }}>{label}</div>
        {desc && <div style={{ fontSize:11, color:"#475569", marginTop:2 }}>{desc}</div>}
      </div>
    </label>
  );
}

function ErroBox({ erro, onClose }) {
  if (!erro) return null;
  return (
    <div style={{ padding:"12px 16px", background:"#7f1d1d20", border:"1px solid #991b1b", borderRadius:10, fontSize:13, color:"#fca5a5", display:"flex", justifyContent:"space-between", gap:8 }}>
      <div><span style={{ fontWeight:600 }}>✗ </span>{erro}</div>
      {onClose && <button onClick={onClose} style={{ background:"none", border:"none", color:"#fca5a5", cursor:"pointer", fontSize:16 }}>×</button>}
    </div>
  );
}

// ─── APP ──────────────────────────────────────────────────────

// ─── BANCO DE DADOS PANEL ─────────────────────────────────────
function BancoPanel({ onVoltar }) {
  const [etapa, setEtapa]         = useState(0); // 0=cfg, 1=upload, 2=processando, 3=ok
  const [cfg, setCfg]             = useState({ host:"localhost", porta:"3306", usuario:"root", senha:"", banco:"" });
  const [arquivo, setArquivo]     = useState(null);
  const [tipoBanco, setTipoBanco] = useState(null);
  const [jobId, setJobId]         = useState(null);
  const [jobStatus, setJobStatus] = useState(null);
  const [erro, setErro]           = useState(null);
  const [testeConexao, setTeste]  = useState(null);

  const inputFile = useRef(null);
  const poll = useRef(null);

  function updCfg(k, v) { setCfg(prev => ({...prev, [k]: v})); }

  async function handleArquivo(e) {
    const arq = e.target.files?.[0];
    if (!arq) return;
    setArquivo(arq); setErro(null);
    try {
      const r = await apiDetectarBanco(arq);
      setTipoBanco(r);
    } catch(ex) { setErro(ex.message); }
  }

  async function handleTestar() {
    setTeste(null); setErro(null);
    try {
      const r = await apiConectarBanco({...cfg, tipo:"mysql"});
      setTeste(r);
    } catch(ex) { setErro(ex.message); }
  }

  async function handleRestaurar() {
    if (!arquivo) return;
    setErro(null); setEtapa(2);
    try {
      const r = await apiRestaurarBanco(arquivo, cfg);
      setJobId(r.job_id);
      poll.current = setInterval(async () => {
        const s = await apiBancoStatus(r.job_id);
        setJobStatus(s);
        if (s.status === "concluido" || s.status === "erro") {
          clearInterval(poll.current);
          setEtapa(s.status === "concluido" ? 3 : 0);
          if (s.status === "erro") setErro(s.erro || "Erro desconhecido");
        }
      }, 1500);
    } catch(ex) { setErro(ex.message); setEtapa(0); }
  }

  const iconeTipo = { firebird:"🔵", sqlserver:"🔶", postgresql:"🐘", mysql:"🐬", sql_generico:"📄" };

  return (
    <div style={{ padding:"0 0 32px" }}>
      <button onClick={onVoltar} style={{ background:"none", border:"none", color:"#64748b", cursor:"pointer", fontSize:13, marginBottom:16, display:"flex", alignItems:"center", gap:6 }}>
        ← Voltar
      </button>

      <div style={{ fontSize:20, fontWeight:700, color:"#e2e8f0", marginBottom:4 }}>🗄️ Restaurar Banco de Dados</div>
      <div style={{ fontSize:13, color:"#64748b", marginBottom:24 }}>
        Suporte: Firebird (.fdb/.gdb) · SQL Server (.bak/.mdf) · PostgreSQL (.dump/.sql) · MySQL (.sql)
      </div>

      {/* Conexão MySQL destino */}
      <div style={{ background:"#0f172a", border:"1px solid #1e293b", borderRadius:12, padding:20, marginBottom:16 }}>
        <div style={{ fontSize:12, color:"#64748b", marginBottom:12, fontWeight:600 }}>🐬 CONEXÃO MYSQL DESTINO (seu servidor Velo)</div>
        <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr", gap:10 }}>
          {[
            ["host",    "Host",     "localhost"],
            ["porta",   "Porta",    "3306"],
            ["usuario", "Usuário",  "root"],
            ["senha",   "Senha",    ""],
            ["banco",   "Banco",    "velo_importacao"],
          ].map(([k, label, ph]) => (
            <div key={k} style={{ gridColumn: k==="banco" ? "1/-1" : "auto" }}>
              <div style={{ fontSize:11, color:"#475569", marginBottom:4 }}>{label}</div>
              <input
                type={k==="senha" ? "password" : "text"}
                value={cfg[k] || ""}
                placeholder={ph}
                onChange={e => updCfg(k, e.target.value)}
                style={{ width:"100%", padding:"8px 10px", background:"#1e293b", border:"1px solid #334155", borderRadius:8, color:"#e2e8f0", fontSize:13, boxSizing:"border-box" }}
              />
            </div>
          ))}
        </div>
        <div style={{ display:"flex", gap:8, marginTop:12, alignItems:"center" }}>
          <button onClick={handleTestar} style={{ padding:"8px 16px", background:"#1e293b", border:"1px solid #334155", borderRadius:8, color:"#94a3b8", fontSize:13, cursor:"pointer" }}>
            Testar conexão
          </button>
          {testeConexao && (
            <span style={{ fontSize:12, color: testeConexao.ok ? "#22c55e" : "#ef4444" }}>
              {testeConexao.ok ? `✓ Conectado — ${testeConexao.total} tabelas` : `✗ ${testeConexao.erro}`}
            </span>
          )}
        </div>
      </div>

      {/* Upload do arquivo de backup */}
      <div style={{ background:"#0f172a", border:"1.5px dashed #1e293b", borderRadius:12, padding:24, textAlign:"center", cursor:"pointer", marginBottom:16 }}
        onClick={() => inputFile.current?.click()}>
        <input ref={inputFile} type="file" style={{ display:"none" }}
          accept=".fdb,.gdb,.bak,.mdf,.ldf,.dump,.sql,.dmp"
          onChange={handleArquivo} />
        {arquivo ? (
          <div>
            <div style={{ fontSize:28 }}>{iconeTipo[tipoBanco?.tipo_detectado] || "📄"}</div>
            <div style={{ fontSize:14, color:"#e2e8f0", fontWeight:600, marginTop:8 }}>{arquivo.name}</div>
            <div style={{ fontSize:12, color:"#64748b", marginTop:4 }}>{fmtBytes(arquivo.size)}</div>
            {tipoBanco && (
              <div style={{ marginTop:8, display:"inline-block", padding:"4px 12px", background:"#1e293b", borderRadius:20, fontSize:12, color:"#a5b4fc" }}>
                Tipo detectado: <strong>{tipoBanco.tipo_detectado}</strong>
                {tipoBanco.suportado ? " ✓" : " ⚠ não suportado"}
              </div>
            )}
          </div>
        ) : (
          <div>
            <div style={{ fontSize:36 }}>🗄️</div>
            <div style={{ fontSize:14, color:"#64748b", marginTop:8 }}>Clique para selecionar o arquivo de backup</div>
            <div style={{ fontSize:12, color:"#334155", marginTop:4 }}>.fdb .gdb .bak .mdf .dump .sql</div>
          </div>
        )}
      </div>

      {/* Etapa processando */}
      {etapa === 2 && (
        <div style={{ background:"#0f172a", border:"1px solid #1e293b", borderRadius:12, padding:20, marginBottom:16 }}>
          <div style={{ fontSize:13, color:"#a5b4fc", marginBottom:12 }}>⏳ Restaurando banco de dados...</div>
          {jobStatus?.logs?.slice(-3).map((l, i) => (
            <div key={i} style={{ fontSize:11, color:"#475569", fontFamily:"monospace" }}>{l}</div>
          ))}
        </div>
      )}

      {/* Etapa concluída */}
      {etapa === 3 && jobStatus && (
        <div style={{ background:"#0f172a", border:"1px solid #22c55e33", borderRadius:12, padding:20, marginBottom:16 }}>
          <div style={{ fontSize:14, color:"#22c55e", fontWeight:600, marginBottom:8 }}>✓ Banco restaurado com sucesso</div>
          <div style={{ fontSize:13, color:"#94a3b8" }}>Banco criado: <strong style={{ color:"#e2e8f0" }}>{jobStatus.banco_criado}</strong></div>
          {jobStatus.tabelas?.length > 0 && (
            <div style={{ marginTop:12 }}>
              <div style={{ fontSize:11, color:"#64748b", marginBottom:6 }}>{jobStatus.tabelas.length} TABELAS ENCONTRADAS</div>
              <div style={{ display:"flex", flexWrap:"wrap", gap:6 }}>
                {jobStatus.tabelas.slice(0,20).map(t => (
                  <span key={t} style={{ padding:"2px 8px", background:"#1e293b", borderRadius:6, fontSize:11, color:"#94a3b8" }}>{t}</span>
                ))}
                {jobStatus.tabelas.length > 20 && <span style={{ fontSize:11, color:"#475569" }}>+{jobStatus.tabelas.length-20} mais</span>}
              </div>
            </div>
          )}
        </div>
      )}

      {erro && <div style={{ background:"#ef444410", border:"1px solid #ef4444", borderRadius:8, padding:12, fontSize:12, color:"#fca5a5", marginBottom:12 }}>{erro}</div>}

      {arquivo && tipoBanco?.suportado && etapa !== 2 && etapa !== 3 && (
        <button onClick={handleRestaurar}
          style={{ width:"100%", padding:"14px", background:"linear-gradient(135deg,#6366f1,#8b5cf6)", border:"none", borderRadius:12, color:"#fff", fontSize:15, fontWeight:700, cursor:"pointer" }}>
          🔄 Restaurar banco no MySQL
        </button>
      )}

      {etapa === 3 && (
        <button onClick={() => { setEtapa(0); setArquivo(null); setTipoBanco(null); setJobStatus(null); }}
          style={{ width:"100%", padding:"12px", background:"#1e293b", border:"1px solid #334155", borderRadius:10, color:"#94a3b8", fontSize:14, cursor:"pointer", marginTop:8 }}>
          Restaurar outro banco
        </button>
      )}
    </div>
  );
}

export default function App() {
  const [etapa,        setEtapa]        = useState(0);
  const [arquivos,     setArquivos]     = useState([]);
  const [tipo,         setTipo]         = useState("clientes");
  const [empresaId,    setEmpresaId]    = useState(1);
  const [formatoSaida, setFormatoSaida] = useState("xlsx");
  const [usarGrade,    setUsarGrade]    = useState(false);
  const [modoCodigo,   setModoCodigo]   = useState("sequencial");
  const [inicioSeq,    setInicioSeq]    = useState(1);
  const [analise,      setAnalise]      = useState(null);
  const [mapeamento,   setMapeamento]   = useState({});
  const [loading,      setLoading]      = useState(false);
  const [uploadPct,    setUploadPct]    = useState(null);
  const [erro,         setErro]         = useState(null);
  const [jobId,        setJobId]        = useState(null);
  const [jobStatus,    setJobStatus]    = useState(null);
  const [ollama,       setOllama]       = useState({ online: false });
  const [infoPivot,       setInfoPivot]       = useState(null);
  const [telaBanco,       setTelaBanco]       = useState(false);
  const [somenteEstoque,  setSomenteEstoque]  = useState(false);
  const [todostiposPessoa,setTodosTiposPessoa] = useState(false);
  const [infoContas,      setInfoContas]      = useState(null);
  const [gradeMeta,       setGradeMeta]       = useState([]);
  const [arquivosMeta,    setArquivosMeta]    = useState([]);
  const [mysqlCfg,        setMysqlCfg]        = useState({ host:"localhost", porta:"3306", usuario:"root", senha:"", banco:"velo_importacao" });
  const [mysqlStatus,     setMysqlStatus]     = useState(null);
  const [mysqlResult,     setMysqlResult]     = useState(null);

  useEffect(() => {
    apiOllama().then(setOllama);
    const t = setInterval(() => apiOllama().then(setOllama), 10000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    const t = TIPOS.find(t => t.value === tipo);
    if (t) setFormatoSaida(t.saida);
    if (t && !t.suporta_grade) setUsarGrade(false);
  }, [tipo]);

  useEffect(() => {
    if (!jobId) return;
    const t = setInterval(async () => {
      const s = await apiStatus(jobId).catch(() => null);
      if (!s) return;
      setJobStatus(s);
      if (s.status === "concluido" || s.status === "erro") {
        clearInterval(t);
        if (s.status === "concluido") {
          setArquivosMeta(s.arquivos_meta || []);
          setGradeMeta(s.grade_meta || []);
          setEtapa(4);
        }
      }
    }, 1000);
    return () => clearInterval(t);
  }, [jobId]);

  const adicionarArquivos = useCallback((novos) => {
    setArquivos(prev => [...prev, ...novos]);
    setErro(null);
  }, []);

  const removerArquivo = useCallback((idx) => {
    setArquivos(prev => prev.filter((_, i) => i !== idx));
  }, []);

  const handleAnalisar = async () => {
    if (!arquivos.length) { setErro("Selecione pelo menos um arquivo."); return; }
    setErro(null); setLoading(true); setUploadPct(0);
    try {
      const result = await apiAnalisar(arquivos, tipo, empresaId, usarGrade, modoCodigo, inicioSeq, somenteEstoque, todostiposPessoa, setUploadPct);
      // Se o backend detectou um banco de dados (.fdb, .bak, etc.), redirecionar
      if (result.tipo_arquivo === "banco_dados") {
        setErro(`Arquivo de banco de dados detectado (${result.tipo_banco}). Use a opção "Banco de Dados" no tipo de entidade para restaurar.`);
        setTelaBanco(true);
        return;
      }
      setAnalise(result);
      setMapeamento(result.mapeamento_sugerido || {});
      setInfoPivot(result.info_pivot || null);
      setInfoContas(result.info_contas || null);
      setEtapa(2);
    } catch (e) {
      setErro(e.message);
    } finally {
      setLoading(false); setUploadPct(null);
    }
  };

  const handleImportar = async () => {
    setErro(null); setLoading(true); setUploadPct(0);
    try {
      const { job_id } = await apiImportar(arquivos, tipo, mapeamento, empresaId, formatoSaida, usarGrade, modoCodigo, inicioSeq, infoPivot, somenteEstoque, todostiposPessoa, setUploadPct);
      setJobId(job_id);
      setEtapa(3);
    } catch (e) {
      setErro(e.message);
    } finally {
      setLoading(false); setUploadPct(null);
    }
  };

  const download = (indice = 0, tipo_arq = "principal") =>
    window.open(`${API}/importar/${jobId}/download?indice=${indice}&tipo_arq=${tipo_arq}`, "_blank");
  const downloadGrade = (indice = 0) =>
    window.open(`${API}/importar/${jobId}/download?indice=${indice}&tipo_arq=grade`, "_blank");

  const handleEnviarMysql = async () => {
    setMysqlStatus("loading"); setMysqlResult(null);
    try {
      const res = await apiEnviarMysql(jobId, mysqlCfg);
      setMysqlResult(res); setMysqlStatus("ok");
    } catch (e) {
      setMysqlResult({ erro: e.message }); setMysqlStatus("erro");
    }
  };

  const resetar = () => {
    setEtapa(0); setArquivos([]); setAnalise(null);
    setMapeamento({}); setJobId(null); setJobStatus(null);
    setErro(null); setUploadPct(null); setInfoPivot(null);
    setSomenteEstoque(false); setTodosTiposPessoa(false);
    setInfoContas(null); setGradeMeta([]); setArquivosMeta([]);
    setMysqlStatus(null); setMysqlResult(null);
  };

  const tipoAtual = TIPOS.find(t => t.value === tipo);

  return (
    <div style={{ minHeight:"100vh", background:"#020817", color:"#e2e8f0", fontFamily:"'DM Sans','Segoe UI',sans-serif" }}>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600&family=DM+Mono:wght@400&display=swap');
        *{box-sizing:border-box;margin:0;padding:0}
        body{background:#020817}
        select option{background:#1e293b}
        @keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
        @keyframes fadeIn{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
        @keyframes spin{to{transform:rotate(360deg)}}
        .fade-in{animation:fadeIn .3s ease both}
        ::-webkit-scrollbar{width:5px}
        ::-webkit-scrollbar-track{background:#0f172a}
        ::-webkit-scrollbar-thumb{background:#334155;border-radius:3px}
        input:focus,select:focus{border-color:#6366f1!important;outline:none}
      `}</style>

      <header style={{ borderBottom:"1px solid #1e293b", padding:"14px 28px", display:"flex", justifyContent:"space-between", alignItems:"center", background:"#020817ee", backdropFilter:"blur(12px)", position:"sticky", top:0, zIndex:100 }}>
        <div style={{ display:"flex", alignItems:"center", gap:12 }}>
          <div style={{ width:36, height:36, borderRadius:10, background:"linear-gradient(135deg,#6366f1,#8b5cf6)", display:"flex", alignItems:"center", justifyContent:"center", fontSize:18 }}>⚡</div>
          <div>
            <div style={{ fontWeight:600, fontSize:15 }}>Importador Velo</div>
            <div style={{ fontSize:11, color:"#475569" }}>Automação de migração de dados</div>
          </div>
        </div>
        <OllamaStatus info={ollama} />
      </header>

      <div style={{ maxWidth:780, margin:"0 auto", padding:"32px 24px" }}>
        {telaBanco ? (
          <BancoPanel onVoltar={() => setTelaBanco(false)} />
        ) : (
          <>
            <Steps etapa={etapa} />

        {/* ── ETAPA 0: UPLOAD ── */}
        {etapa === 0 && (
          <div className="fade-in">
            <h2 style={{ fontSize:22, fontWeight:600, marginBottom:6 }}>Selecione os arquivos de origem</h2>
            <p style={{ color:"#64748b", fontSize:14, marginBottom:24 }}>Até {MAX_ARQ} arquivos · máximo 5 GB total · CSV, XLSX, XLS, JSON</p>

            <MultiDropZone arquivos={arquivos} onAdicionar={adicionarArquivos} onRemover={removerArquivo} />

            {/* Barra de upload */}
            {uploadPct !== null && (
              <div style={{ marginTop:12 }}>
                <ProgressBar value={uploadPct} status="processando" label={`Enviando ${arquivos.length} arquivo(s)...`} />
              </div>
            )}

            {/* Tipo de entidade */}
            <div style={{ marginTop:28 }}>
              <label style={{ fontSize:12, color:"#64748b", display:"block", marginBottom:10 }}>TIPO DE ENTIDADE</label>
              <div style={{ display:"grid", gridTemplateColumns:"repeat(3,1fr)", gap:8 }}>
                {TIPOS.map(t => (
                  <button key={t.value} onClick={() => { if (t.is_banco) { setTelaBanco(true); } else { setTipo(t.value); } }} style={{ padding:"12px 8px", border: tipo===t.value?"1.5px solid #6366f1":"1.5px solid #1e293b", borderRadius:10, background: tipo===t.value?"#6366f115":"#0f172a", cursor:"pointer", textAlign:"left", transition:"all .15s" }}>
                    <div style={{ fontSize:20 }}>{t.icon}</div>
                    <div style={{ fontSize:11, marginTop:4, color: tipo===t.value?"#a5b4fc":"#64748b", fontWeight: tipo===t.value?600:400 }}>{t.label}</div>
                  </button>
                ))}
              </div>
            </div>

            {/* Toggle grade */}
            {tipoAtual?.suporta_grade && (
              <div style={{ marginTop:20 }}>
                <Toggle
                  value={usarGrade}
                  onChange={setUsarGrade}
                  label="Usar grade (tamanhos)"
                  desc="Detecta tamanhos no nome (P, M, G, GG, 36, 38...) e gera produto simples + grade automaticamente"
                />
              </div>
            )}

            {/* Filtro estoque — só para produtos */}
            {tipoAtual?.suporta_grade && (
              <div style={{ marginTop:12 }}>
                <Toggle
                  value={somenteEstoque}
                  onChange={setSomenteEstoque}
                  label="Somente produtos com estoque"
                  desc="Remove produtos sem estoque. Para grade: mantém o produto se qualquer tamanho tiver estoque"
                />
              </div>
            )}

            {/* Incluir todos os tipos de pessoa */}
            {(tipo === "clientes" || tipo === "fornecedores") && (
              <div style={{ marginTop:12 }}>
                <Toggle
                  value={todostiposPessoa}
                  onChange={setTodosTiposPessoa}
                  label="Incluir funcionários e vendedores"
                  desc="Por padrão inclui apenas CLIENTE e FORNECEDOR. Ative para incluir todos os tipos"
                />
              </div>
            )}

            {/* Modo de código */}
            <div style={{ marginTop:24 }}>
              <ModoCodigo
                value={modoCodigo}
                onChange={setModoCodigo}
                inicioSeq={inicioSeq}
                onInicioSeq={setInicioSeq}
              />
            </div>

            {/* Config: empresa + formato */}
            <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr", gap:16, marginTop:20 }}>
              <div>
                <label style={{ fontSize:12, color:"#64748b", display:"block", marginBottom:6 }}>CÓDIGO DA EMPRESA NO VELO</label>
                <input type="number" value={empresaId} onChange={e => setEmpresaId(Number(e.target.value))} min={1}
                  style={{ width:"100%", background:"#0f172a", border:"1px solid #1e293b", borderRadius:8, padding:"10px 14px", color:"#e2e8f0", fontSize:14 }} />
              </div>
              <div>
                <label style={{ fontSize:12, color:"#64748b", display:"block", marginBottom:6 }}>FORMATO DE SAÍDA</label>
                <select value={formatoSaida} onChange={e => setFormatoSaida(e.target.value)}
                  style={{ width:"100%", background:"#0f172a", border:"1px solid #1e293b", borderRadius:8, padding:"10px 14px", color:"#e2e8f0", fontSize:14, cursor:"pointer" }}>
                  {FORMATOS.map(f => <option key={f.value} value={f.value}>{f.label} — {f.desc}</option>)}
                </select>
              </div>
            </div>

            {!ollama.online && (
              <div style={{ marginTop:12, padding:"10px 14px", background:"#78350f20", border:"1px solid #78350f", borderRadius:8, fontSize:12, color:"#fde68a" }}>
                ⚠ Ollama offline — rode <code style={{ background:"#00000040", padding:"1px 6px", borderRadius:4 }}>ollama serve</code> para ativar a IA.
              </div>
            )}

            {erro && <div style={{ marginTop:12 }}><ErroBox erro={erro} onClose={() => setErro(null)} /></div>}

            <button onClick={handleAnalisar} disabled={!arquivos.length || loading}
              style={{ marginTop:24, width:"100%", padding:"14px", background: arquivos.length&&!loading?"linear-gradient(135deg,#6366f1,#8b5cf6)":"#1e293b", border:"none", borderRadius:12, color: arquivos.length&&!loading?"#fff":"#334155", fontSize:15, fontWeight:600, cursor: arquivos.length&&!loading?"pointer":"not-allowed", display:"flex", alignItems:"center", justifyContent:"center", gap:8 }}>
              {loading
                ? <><span style={{ animation:"spin 1s linear infinite", display:"inline-block" }}>⟳</span> Analisando...</>
                : `Analisar ${arquivos.length} arquivo(s) →`
              }
            </button>
          </div>
        )}

        {/* ── ETAPA 2: REVISÃO ── */}
        {etapa === 2 && analise && (
          <div className="fade-in">
            <div style={{ display:"flex", justifyContent:"space-between", alignItems:"flex-start", marginBottom:24 }}>
              <div>
                <h2 style={{ fontSize:22, fontWeight:600, marginBottom:4 }}>Revisar mapeamento</h2>
                <p style={{ color:"#64748b", fontSize:14 }}>Confirme o mapeamento antes de importar.</p>
              </div>
              <button onClick={() => setEtapa(0)} style={{ background:"none", border:"1px solid #1e293b", borderRadius:8, padding:"6px 12px", color:"#64748b", fontSize:12, cursor:"pointer" }}>← Voltar</button>
            </div>

            {/* Cards */}
            <div style={{ display:"grid", gridTemplateColumns:"repeat(3,1fr)", gap:12, marginBottom:16 }}>
              {[
                { icon:"📂", label:"Arquivos",       val: (analise.arquivos?.length || 0) + " arquivo(s)" },
                { icon:"📊", label:"Total de linhas", val: fmtNum(analise.job_info.total_linhas) },
                { icon:"🔑", label:"Modo de código",  val: MODOS_CODIGO.find(m=>m.value===analise.job_info.modo_codigo)?.label || analise.job_info.modo_codigo },
              ].map(c => (
                <div key={c.label} style={{ background:"#0f172a", borderRadius:10, padding:14 }}>
                  <div style={{ fontSize:18, marginBottom:4 }}>{c.icon}</div>
                  <div style={{ fontSize:11, color:"#475569", marginBottom:2 }}>{c.label}</div>
                  <div style={{ fontSize:12, fontWeight:500, color:"#94a3b8", overflow:"hidden", textOverflow:"ellipsis", whiteSpace:"nowrap" }}>{c.val}</div>
                </div>
              ))}
            </div>

            <ArquivosPanel arquivos={analise.arquivos} />
            {analise.info_grade && <InfoGrade info={analise.info_grade} />}
            {analise.info_contas && <InfoContas info={analise.info_contas} />}
            {analise.info_pivot?.tem_pivot && (
              <div style={{ padding:"10px 14px", background:"#78350f20", border:"1px solid #d97706", borderRadius:8, fontSize:12, color:"#fde68a", marginTop:8 }}>
                🔀 <b>Pivot detectado:</b> Marcas e Grupos extraídos automaticamente de
                <code style={{fontFamily:"monospace",marginLeft:4}}>{analise.info_pivot?.col_tipo_cat}</code> /
                <code style={{fontFamily:"monospace",marginLeft:4}}>{analise.info_pivot?.col_valor_cat}</code>
              </div>
            )}

            <div style={{ margin:"16px 0" }}>
              <ErrosPanel resumo={analise.erros_amostra} />
            </div>

            {/* Mapeamento */}
            <div style={{ background:"#0f172a", borderRadius:12, padding:20, marginBottom:16 }}>
              <div style={{ fontSize:12, color:"#64748b", marginBottom:14 }}>MAPEAMENTO DE COLUNAS</div>
              <MapeamentoEditor analise={analise} mapeamento={mapeamento} onChange={setMapeamento} />
            </div>

            {/* Formato saída */}
            <div style={{ marginBottom:20 }}>
              <div style={{ fontSize:12, color:"#64748b", marginBottom:10 }}>FORMATO DE SAÍDA</div>
              <div style={{ display:"flex", gap:8 }}>
                {FORMATOS.map(f => (
                  <button key={f.value} onClick={() => setFormatoSaida(f.value)} style={{ flex:1, padding:"10px", background: formatoSaida===f.value?"#6366f115":"#0f172a", border:`1.5px solid ${formatoSaida===f.value?"#6366f1":"#1e293b"}`, borderRadius:10, cursor:"pointer", textAlign:"left" }}>
                    <div style={{ fontSize:12, fontWeight:600, color: formatoSaida===f.value?"#a5b4fc":"#64748b" }}>{f.label}</div>
                    <div style={{ fontSize:10, color:"#475569", marginTop:2 }}>{f.desc}</div>
                  </button>
                ))}
              </div>
            </div>

            {uploadPct !== null && <ProgressBar value={uploadPct} status="processando" label="Enviando dados..." />}
            {erro && <div style={{ marginBottom:12 }}><ErroBox erro={erro} onClose={() => setErro(null)} /></div>}

            <button onClick={handleImportar} disabled={loading} style={{ width:"100%", padding:"14px", background:"linear-gradient(135deg,#6366f1,#8b5cf6)", border:"none", borderRadius:12, color:"#fff", fontSize:15, fontWeight:600, cursor: loading?"not-allowed":"pointer", display:"flex", alignItems:"center", justifyContent:"center", gap:8 }}>
              {loading
                ? <><span style={{ animation:"spin 1s linear infinite", display:"inline-block" }}>⟳</span> Enviando...</>
                : `Importar ${fmtNum(analise.job_info.total_linhas)} registros →`
              }
            </button>
          </div>
        )}

        {/* ── ETAPA 3: PROCESSANDO ── */}
        {etapa === 3 && (
          <div className="fade-in">
            <h2 style={{ fontSize:22, fontWeight:600, marginBottom:6 }}>Processando importação</h2>
            <p style={{ color:"#64748b", fontSize:14, marginBottom:32 }}>Os dados estão sendo validados e transformados em background.</p>
            <div style={{ background:"#0f172a", borderRadius:16, padding:32 }}>
              <div style={{ fontSize:44, textAlign:"center", marginBottom:20 }}>
                {jobStatus?.status==="erro"?"❌":"⚙️"}
              </div>
              {jobStatus && <ProgressBar value={jobStatus.progresso||0} status={jobStatus.status||"processando"} />}
              <div style={{ display:"flex", justifyContent:"center", flexWrap:"wrap", gap:20, fontSize:12, color:"#475569", marginTop:12 }}>
                {jobStatus?.total_linhas  > 0 && <span><span style={{ color:"#94a3b8" }}>{fmtNum(jobStatus.total_linhas)}</span> linhas</span>}
                {jobStatus?.linhas_validas > 0 && <span><span style={{ color:"#22c55e" }}>{fmtNum(jobStatus.linhas_validas)}</span> válidas</span>}
                {jobStatus?.linhas_grade  > 0 && <span><span style={{ color:"#a5b4fc" }}>{fmtNum(jobStatus.linhas_grade)}</span> grade</span>}
              </div>
              {jobStatus?.erro_fatal && <div style={{ marginTop:16, padding:10, background:"#7f1d1d20", borderRadius:8, fontSize:12, color:"#fca5a5" }}>{jobStatus.erro_fatal}</div>}
              <LogPanel logs={jobStatus?.logs} />
            </div>
          </div>
        )}

        {/* ── ETAPA 4: CONCLUÍDO ── */}
        {etapa === 4 && jobStatus && (
          <div className="fade-in" style={{ textAlign:"center" }}>
            <div style={{ width:80, height:80, borderRadius:"50%", background:"linear-gradient(135deg,#22c55e,#16a34a)", display:"flex", alignItems:"center", justifyContent:"center", fontSize:36, margin:"0 auto 24px", boxShadow:"0 0 40px #22c55e40" }}>✓</div>
            <h2 style={{ fontSize:24, fontWeight:600, marginBottom:8 }}>Importação concluída!</h2>
            <p style={{ color:"#64748b", fontSize:14, marginBottom:32 }}>Arquivo pronto para importar no sistema Velo</p>

            <div style={{ display:"grid", gridTemplateColumns:"repeat(3,1fr)", gap:12, marginBottom:24, textAlign:"left" }}>
              {[
                { label:"Exportados",  val: fmtNum(jobStatus.linhas_exportadas), cor:"#22c55e" },
                { label:"Grade",       val: fmtNum(jobStatus.linhas_grade||0),   cor:"#a5b4fc" },
                { label:"Erros",       val: jobStatus.erros?.total_erros||0,      cor: (jobStatus.erros?.total_erros||0)>0?"#ef4444":"#22c55e" },
              ].map(s => (
                <div key={s.label} style={{ background:"#0f172a", borderRadius:12, padding:16 }}>
                  <div style={{ fontSize:24, fontWeight:700, color:s.cor }}>{s.val}</div>
                  <div style={{ fontSize:11, color:"#475569", marginTop:4 }}>{s.label}</div>
                </div>
              ))}
            </div>

            {(jobStatus.erros?.total_erros||0) > 0 && (
              <div style={{ marginBottom:20, textAlign:"left" }}><ErrosPanel resumo={jobStatus.erros} /></div>
            )}

            <LogPanel logs={jobStatus.logs} />

            {/* Downloads principais */}
            <div style={{ display:"flex", flexDirection:"column", gap:8, marginTop:24 }}>
              {arquivosMeta.length > 0 ? arquivosMeta.map((arq, i) => (
                <button key={i} onClick={() => download(arq.indice, "principal")}
                  style={{ width:"100%", padding:"12px 16px", background:"linear-gradient(135deg,#6366f1,#8b5cf6)", border:"none", borderRadius:10, color:"#fff", fontSize:14, fontWeight:600, cursor:"pointer", display:"flex", justifyContent:"space-between", alignItems:"center" }}>
                  <span>⬇ {arq.label}</span>
                  <span style={{ fontSize:11, opacity:.8 }}>{fmtNum(arq.linhas)} registros</span>
                </button>
              )) : (
                <button onClick={() => download(0, "principal")}
                  style={{ width:"100%", padding:"14px", background:"linear-gradient(135deg,#6366f1,#8b5cf6)", border:"none", borderRadius:12, color:"#fff", fontSize:15, fontWeight:600, cursor:"pointer" }}>
                  ⬇ {usarGrade ? "Baixar Produtos Simples" : "Baixar arquivo"}
                </button>
              )}
              {/* Grade em chunks */}
              {gradeMeta.length > 0 && (
                <div style={{ marginTop:4 }}>
                  <div style={{ fontSize:11, color:"#64748b", marginBottom:6 }}>ARQUIVOS DE GRADE</div>
                  {gradeMeta.map((g, i) => (
                    <button key={i} onClick={() => downloadGrade(g.indice)}
                      style={{ width:"100%", padding:"10px 16px", background:"#0f172a", border:"1.5px solid #6366f1", borderRadius:10, color:"#a5b4fc", fontSize:13, fontWeight:600, cursor:"pointer", display:"flex", justifyContent:"space-between", marginBottom:4 }}>
                      <span>⬇ {g.nome}</span>
                      <span style={{ fontSize:11, opacity:.7 }}>{fmtNum(g.linhas)} itens</span>
                    </button>
                  ))}
                </div>
              )}
              <button onClick={resetar} style={{ padding:"14px 24px", background:"#0f172a", border:"1px solid #1e293b", borderRadius:12, color:"#64748b", fontSize:14, cursor:"pointer" }}>Nova importação</button>
            </div>

            {/* ── Exportar para MySQL ── */}
            <div style={{ marginTop:32, textAlign:"left" }}>
              <div style={{ fontSize:12, color:"#64748b", marginBottom:12, letterSpacing:1 }}>EXPORTAR DIRETO PARA MYSQL</div>
              <div style={{ background:"#0f172a", border:"1px solid #1e293b", borderRadius:12, padding:20 }}>
                <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr", gap:10, marginBottom:12 }}>
                  {[
                    ["host",    "Host",     "localhost"],
                    ["porta",   "Porta",    "3306"],
                    ["usuario", "Usuário",  "root"],
                    ["senha",   "Senha",    ""],
                    ["banco",   "Banco",    "velo_importacao"],
                  ].map(([k, label, ph]) => (
                    <div key={k} style={{ gridColumn: k==="banco" ? "1/-1" : "auto" }}>
                      <div style={{ fontSize:11, color:"#475569", marginBottom:4 }}>{label}</div>
                      <input
                        type={k==="senha" ? "password" : "text"}
                        value={mysqlCfg[k] || ""}
                        placeholder={ph}
                        onChange={e => setMysqlCfg(prev => ({...prev, [k]: e.target.value}))}
                        style={{ width:"100%", padding:"8px 10px", background:"#1e293b", border:"1px solid #334155", borderRadius:8, color:"#e2e8f0", fontSize:13, boxSizing:"border-box" }}
                      />
                    </div>
                  ))}
                </div>
                <button
                  onClick={handleEnviarMysql}
                  disabled={mysqlStatus === "loading"}
                  style={{ width:"100%", padding:"11px", background: mysqlStatus==="loading"?"#1e293b":"linear-gradient(135deg,#0ea5e9,#0284c7)", border:"none", borderRadius:10, color: mysqlStatus==="loading"?"#334155":"#fff", fontSize:14, fontWeight:600, cursor: mysqlStatus==="loading"?"not-allowed":"pointer", display:"flex", alignItems:"center", justifyContent:"center", gap:8 }}
                >
                  {mysqlStatus === "loading"
                    ? <><span style={{ animation:"spin 1s linear infinite", display:"inline-block" }}>⟳</span> Exportando...</>
                    : "🐬 Exportar para MySQL"
                  }
                </button>
                {mysqlStatus === "ok" && mysqlResult && (
                  <div style={{ marginTop:12, padding:"12px 14px", background:"#14532d20", border:"1px solid #14532d", borderRadius:8, fontSize:13 }}>
                    <div style={{ color:"#86efac", fontWeight:600, marginBottom:6 }}>✓ Exportado com sucesso — banco: <strong>{mysqlResult.banco}</strong></div>
                    <div style={{ display:"flex", gap:16, fontSize:12, color:"#94a3b8" }}>
                      <span>Inseridos: <strong style={{ color:"#22c55e" }}>{fmtNum(mysqlResult.total_inseridos)}</strong></span>
                      {mysqlResult.total_erros > 0 && <span>Erros: <strong style={{ color:"#fca5a5" }}>{mysqlResult.total_erros}</strong></span>}
                    </div>
                    {mysqlResult.detalhes?.length > 0 && (
                      <div style={{ marginTop:8, display:"flex", flexDirection:"column", gap:4 }}>
                        {mysqlResult.detalhes.map((d, i) => (
                          <div key={i} style={{ fontSize:11, color:"#475569", fontFamily:"monospace" }}>
                            {d.tabela}: {fmtNum(d.inseridos)} registros
                            {d.erros > 0 && <span style={{ color:"#fca5a5" }}> ({d.erros} erros)</span>}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
                {mysqlStatus === "erro" && mysqlResult && (
                  <div style={{ marginTop:12, padding:"10px 14px", background:"#7f1d1d20", border:"1px solid #991b1b", borderRadius:8, fontSize:13, color:"#fca5a5" }}>
                    ✗ {mysqlResult.erro}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
          </>
        )}
      </div>
    </div>
  );
}