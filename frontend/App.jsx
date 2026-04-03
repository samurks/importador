import { useState, useCallback, useRef, useEffect } from "react";

// ─── API ──────────────────────────────────────────────────────────────────────
const API = "http://localhost:8000";

async function apiAnalisar(arquivo, tipo, empresaId) {
  const form = new FormData();
  form.append("arquivo", arquivo);
  if (tipo) form.append("tipo", tipo);
  form.append("empresa_id", empresaId);
  const r = await fetch(`${API}/analisar`, { method: "POST", body: form });
  if (!r.ok) {
    let msg = "Erro ao analisar";
    try { const j = await r.json(); msg = j.detail || msg; } catch { msg = `Erro ${r.status}: ${r.statusText}`; }
    throw new Error(msg);
  }
  return r.json();
}

async function apiImportar(arquivo, tipo, mapeamento, empresaId, formatoSaida) {
  const form = new FormData();
  form.append("arquivo", arquivo);
  form.append("tipo", tipo);
  form.append("mapeamento_json", JSON.stringify(mapeamento));
  form.append("empresa_id", empresaId);
  form.append("formato_saida", formatoSaida);
  const r = await fetch(`${API}/importar`, { method: "POST", body: form });
  if (!r.ok) {
    let msg = "Erro ao importar";
    try { const j = await r.json(); msg = j.detail || msg; } catch { msg = `Erro ${r.status}: ${r.statusText}`; }
    throw new Error(msg);
  }
  return r.json();
}

async function apiStatus(jobId) {
  const r = await fetch(`${API}/importar/${jobId}/status`);
  return r.json();
}

async function apiOllamaStatus() {
  try {
    const r = await fetch(`${API}/ollama/status`);
    return r.json();
  } catch { return { online: false }; }
}

// ─── CONSTANTES ───────────────────────────────────────────────────────────────
const TIPOS = [
  { value: "clientes",         label: "Clientes / Fornecedores", icon: "👥", saida: "xlsx" },
  { value: "fornecedores",     label: "Fornecedores",            icon: "🏭", saida: "xlsx" },
  { value: "produtos_simples", label: "Produtos Simples",        icon: "📦", saida: "xlsx" },
  { value: "produtos_grade",   label: "Produtos de Grade",       icon: "🏷️", saida: "xlsx" },
  { value: "contas_pagar",     label: "Contas a Pagar",          icon: "💸", saida: "csv"  },
  { value: "contas_receber",   label: "Contas a Receber",        icon: "💰", saida: "csv"  },
];

const FORMATOS = [
  { value: "xlsx", label: "XLSX — Sistema Web",    desc: "Upload direto no Velo Web" },
  { value: "csv",  label: "CSV — Sistema Web",     desc: "Contas a pagar/receber" },
  { value: "sql",  label: "SQL — Banco MySQL",     desc: "INSERT direto no desktop" },
];

// ─── UTILS ────────────────────────────────────────────────────────────────────
function cls(...args) { return args.filter(Boolean).join(" "); }

function formatBytes(b) {
  if (b < 1024) return b + " B";
  if (b < 1048576) return (b / 1024).toFixed(1) + " KB";
  return (b / 1048576).toFixed(1) + " MB";
}

// ─── COMPONENTS ───────────────────────────────────────────────────────────────

function StatusBadge({ online, modelos }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <span style={{
        width: 8, height: 8, borderRadius: "50%",
        background: online ? "#22c55e" : "#ef4444",
        boxShadow: online ? "0 0 0 3px #22c55e33" : "0 0 0 3px #ef444433",
        display: "inline-block",
        animation: online ? "pulse 2s infinite" : "none"
      }} />
      <span style={{ fontSize: 12, color: online ? "#22c55e" : "#ef4444", fontFamily: "monospace" }}>
        Ollama {online ? "online" : "offline"}
        {online && modelos?.length > 0 && ` · ${modelos[0]}`}
      </span>
    </div>
  );
}

function DropZone({ onFile, arquivo }) {
  const [drag, setDrag] = useState(false);
  const inputRef = useRef();

  const handle = useCallback((file) => {
    if (!file) return;
    onFile(file);
  }, [onFile]);

  const onDrop = (e) => {
    e.preventDefault();
    setDrag(false);
    handle(e.dataTransfer.files[0]);
  };

  return (
    <div
      onClick={() => inputRef.current.click()}
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)}
      onDrop={onDrop}
      style={{
        border: drag ? "2px solid #6366f1" : "2px dashed #334155",
        borderRadius: 16,
        padding: "48px 32px",
        textAlign: "center",
        cursor: "pointer",
        background: drag ? "#6366f108" : "#0f172a",
        transition: "all .2s",
        position: "relative",
        overflow: "hidden",
      }}
    >
      <div style={{
        position: "absolute", inset: 0,
        background: drag
          ? "radial-gradient(ellipse at 50% 50%, #6366f115 0%, transparent 70%)"
          : "none",
        pointerEvents: "none"
      }} />
      <input
        ref={inputRef}
        type="file"
        accept=".csv,.xlsx,.xls,.json,.sql"
        style={{ display: "none" }}
        onChange={(e) => handle(e.target.files[0])}
      />
      {arquivo ? (
        <div>
          <div style={{ fontSize: 40, marginBottom: 8 }}>📄</div>
          <div style={{ color: "#e2e8f0", fontWeight: 600, fontSize: 15 }}>{arquivo.name}</div>
          <div style={{ color: "#64748b", fontSize: 13, marginTop: 4 }}>{formatBytes(arquivo.size)}</div>
          <div style={{
            marginTop: 12, display: "inline-block",
            fontSize: 11, color: "#6366f1",
            background: "#6366f120", borderRadius: 6, padding: "3px 10px"
          }}>
            Clique para trocar
          </div>
        </div>
      ) : (
        <div>
          <div style={{ fontSize: 48, marginBottom: 12, opacity: 0.4 }}>⬆</div>
          <div style={{ color: "#94a3b8", fontSize: 15 }}>
            Arraste seu arquivo aqui ou <span style={{ color: "#6366f1" }}>clique para selecionar</span>
          </div>
          <div style={{ color: "#475569", fontSize: 12, marginTop: 8 }}>
            CSV · XLSX · XLS · JSON · SQL
          </div>
        </div>
      )}
    </div>
  );
}

function TipoSelector({ value, onChange }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8 }}>
      {TIPOS.map((t) => (
        <button
          key={t.value}
          onClick={() => onChange(t.value)}
          style={{
            padding: "12px 8px",
            border: value === t.value ? "1.5px solid #6366f1" : "1.5px solid #1e293b",
            borderRadius: 10,
            background: value === t.value ? "#6366f115" : "#0f172a",
            cursor: "pointer",
            textAlign: "left",
            transition: "all .15s",
          }}
        >
          <div style={{ fontSize: 20 }}>{t.icon}</div>
          <div style={{
            fontSize: 11, marginTop: 4,
            color: value === t.value ? "#a5b4fc" : "#64748b",
            fontWeight: value === t.value ? 600 : 400,
          }}>
            {t.label}
          </div>
        </button>
      ))}
    </div>
  );
}

function MapeamentoEditor({ analise, mapeamento, onChange, tipo }) {
  const camposVelo = analise
    ? Object.keys(analise.mapeamento_sugerido).length > 0
      ? [...new Set(Object.values(analise.mapeamento_sugerido).filter(Boolean))]
      : []
    : [];

  // Opções de campos velo disponíveis (baseadas no tipo)
  const opcoesVelo = analise?.colunas_origem
    ? ["(ignorar)", ...camposVelo]
    : ["(ignorar)"];

  return (
    <div>
      <div style={{
        display: "grid",
        gridTemplateColumns: "1fr 32px 1fr",
        gap: "6px 8px",
        alignItems: "center",
        fontSize: 12,
        color: "#64748b",
        marginBottom: 8,
        padding: "0 4px",
      }}>
        <span>Coluna de origem</span>
        <span />
        <span>Campo Velo</span>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        {analise?.colunas_origem?.map((col) => {
          const atual = mapeamento[col];
          const sugerido = analise.mapeamento_sugerido?.[col];
          const ausente = !atual || atual === "(ignorar)";
          return (
            <div
              key={col}
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 32px 1fr",
                gap: 8,
                alignItems: "center",
              }}
            >
              <div style={{
                background: "#1e293b",
                borderRadius: 8,
                padding: "8px 12px",
                fontSize: 12,
                color: "#94a3b8",
                fontFamily: "monospace",
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
              }}>
                {col}
              </div>
              <div style={{ textAlign: "center", color: "#334155", fontSize: 16 }}>→</div>
              <select
                value={atual || "(ignorar)"}
                onChange={(e) => onChange({ ...mapeamento, [col]: e.target.value === "(ignorar)" ? null : e.target.value })}
                style={{
                  background: ausente ? "#1e293b" : "#1a1f3a",
                  border: ausente ? "1px solid #1e293b" : "1px solid #4f46e5",
                  borderRadius: 8,
                  padding: "8px 10px",
                  fontSize: 12,
                  color: ausente ? "#475569" : "#a5b4fc",
                  cursor: "pointer",
                  width: "100%",
                }}
              >
                <option value="(ignorar)">(ignorar)</option>
                {camposVelo.map((campo) => (
                  <option key={campo} value={campo}>{campo}</option>
                ))}
                {/* permite digitar campo manualmente */}
                {atual && !camposVelo.includes(atual) && (
                  <option value={atual}>{atual}</option>
                )}
              </select>
            </div>
          );
        })}
      </div>

      {analise?.campos_ausentes?.length > 0 && (
        <div style={{
          marginTop: 12, padding: "10px 14px",
          background: "#7f1d1d20", border: "1px solid #7f1d1d",
          borderRadius: 8, fontSize: 12,
        }}>
          <span style={{ color: "#fca5a5", fontWeight: 600 }}>⚠ Campos obrigatórios ausentes: </span>
          <span style={{ color: "#fca5a5" }}>{analise.campos_ausentes.join(", ")}</span>
        </div>
      )}

      {analise?.confianca_ia > 0 && (
        <div style={{
          marginTop: 8, display: "flex", alignItems: "center", gap: 8,
          fontSize: 11, color: "#475569",
        }}>
          <span>Confiança da IA:</span>
          <div style={{
            flex: 1, height: 4, background: "#1e293b", borderRadius: 4, overflow: "hidden",
          }}>
            <div style={{
              width: `${analise.confianca_ia * 100}%`,
              height: "100%",
              background: analise.confianca_ia > 0.7 ? "#22c55e" : analise.confianca_ia > 0.4 ? "#eab308" : "#ef4444",
              borderRadius: 4,
              transition: "width 1s ease",
            }} />
          </div>
          <span style={{ minWidth: 30 }}>{Math.round(analise.confianca_ia * 100)}%</span>
        </div>
      )}
    </div>
  );
}

function ErrosPanel({ resumo }) {
  const [expandido, setExpandido] = useState(false);
  if (!resumo) return null;
  const { total_erros, total_avisos, detalhes } = resumo;
  if (total_erros === 0 && total_avisos === 0) return (
    <div style={{
      padding: "10px 14px", background: "#14532d20",
      border: "1px solid #14532d", borderRadius: 8, fontSize: 13,
      color: "#86efac",
    }}>
      ✓ Nenhum erro encontrado na amostra
    </div>
  );

  return (
    <div style={{ background: "#1e293b", borderRadius: 10, overflow: "hidden" }}>
      <div
        onClick={() => setExpandido(!expandido)}
        style={{
          padding: "10px 14px", cursor: "pointer",
          display: "flex", justifyContent: "space-between", alignItems: "center",
        }}
      >
        <span style={{ fontSize: 13 }}>
          {total_erros > 0 && <span style={{ color: "#fca5a5" }}>✗ {total_erros} erros  </span>}
          {total_avisos > 0 && <span style={{ color: "#fde68a" }}>⚠ {total_avisos} avisos</span>}
        </span>
        <span style={{ color: "#475569", fontSize: 11 }}>{expandido ? "▲ fechar" : "▼ ver detalhes"}</span>
      </div>
      {expandido && detalhes?.slice(0, 20).map((e, i) => (
        <div key={i} style={{
          borderTop: "1px solid #0f172a",
          padding: "8px 14px",
          display: "grid",
          gridTemplateColumns: "40px 60px 1fr",
          gap: 8,
          fontSize: 11,
        }}>
          <span style={{ color: e.nivel === "erro" ? "#fca5a5" : "#fde68a" }}>
            L{e.linha}
          </span>
          <span style={{ color: "#64748b", fontFamily: "monospace", overflow: "hidden", textOverflow: "ellipsis" }}>
            {e.coluna.slice(0, 10)}
          </span>
          <span style={{ color: "#94a3b8" }}>{e.mensagem}</span>
        </div>
      ))}
    </div>
  );
}

function ProgressBar({ value, status }) {
  const colors = {
    processando: "#6366f1",
    concluido: "#22c55e",
    erro: "#ef4444",
  };
  return (
    <div>
      <div style={{
        height: 6, background: "#1e293b", borderRadius: 4, overflow: "hidden",
      }}>
        <div style={{
          width: `${value}%`,
          height: "100%",
          background: colors[status] || "#6366f1",
          borderRadius: 4,
          transition: "width .4s ease",
          boxShadow: `0 0 12px ${colors[status] || "#6366f1"}80`,
        }} />
      </div>
      <div style={{
        marginTop: 6, display: "flex", justifyContent: "space-between",
        fontSize: 11, color: "#475569",
      }}>
        <span style={{ textTransform: "capitalize" }}>{status}</span>
        <span>{value}%</span>
      </div>
    </div>
  );
}

function Chip({ label, cor }) {
  return (
    <span style={{
      fontSize: 10, padding: "2px 8px", borderRadius: 20,
      background: cor + "22", color: cor,
      fontWeight: 600, letterSpacing: 0.5,
    }}>
      {label}
    </span>
  );
}

// ─── APP PRINCIPAL ────────────────────────────────────────────────────────────
export default function App() {

  // estado global do wizard
  const [etapa, setEtapa] = useState(0); // 0=upload, 1=analise, 2=revisao, 3=importando, 4=concluido
  const [arquivo, setArquivo] = useState(null);
  const [tipo, setTipo] = useState("clientes");
  const [empresaId, setEmpresaId] = useState(1);
  const [formatoSaida, setFormatoSaida] = useState("xlsx");
  const [analise, setAnalise] = useState(null);
  const [mapeamento, setMapeamento] = useState({});
  const [loading, setLoading] = useState(false);
  const [erro, setErro] = useState(null);
  const [jobId, setJobId] = useState(null);
  const [jobStatus, setJobStatus] = useState(null);
  const [ollamaInfo, setOllamaInfo] = useState({ online: false });

  // polling do ollama status
  useEffect(() => {
    apiOllamaStatus().then(setOllamaInfo);
    const t = setInterval(() => apiOllamaStatus().then(setOllamaInfo), 10000);
    return () => clearInterval(t);
  }, []);

  // polling do job
  useEffect(() => {
    if (!jobId) return;
    const t = setInterval(async () => {
      const s = await apiStatus(jobId);
      setJobStatus(s);
      if (s.status === "concluido" || s.status === "erro") {
        clearInterval(t);
        if (s.status === "concluido") setEtapa(4);
      }
    }, 1000);
    return () => clearInterval(t);
  }, [jobId]);

  // ao trocar tipo, ajusta formato de saída padrão
  useEffect(() => {
    const t = TIPOS.find((t) => t.value === tipo);
    if (t) setFormatoSaida(t.saida);
  }, [tipo]);

  const handleAnalisar = async () => {
    if (!arquivo) { setErro("Selecione um arquivo."); return; }
    setErro(null);
    setLoading(true);
    try {
      const result = await apiAnalisar(arquivo, tipo, empresaId);
      setAnalise(result);
      // inicializa mapeamento com sugestão da IA
      setMapeamento(result.mapeamento_sugerido || {});
      setEtapa(2);
    } catch (e) {
      setErro(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleImportar = async () => {
    setErro(null);
    setLoading(true);
    try {
      const { job_id } = await apiImportar(
        arquivo, tipo, mapeamento, empresaId, formatoSaida
      );
      setJobId(job_id);
      setEtapa(3);
    } catch (e) {
      setErro(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleDownload = () => {
    window.open(`${API}/importar/${jobId}/download`, "_blank");
  };

  const resetar = () => {
    setEtapa(0); setArquivo(null); setAnalise(null);
    setMapeamento({}); setJobId(null); setJobStatus(null);
    setErro(null);
  };

  // ─── RENDER ────────────────────────────────────────────────────────────────
  return (
    <div style={{
      minHeight: "100vh",
      background: "#020817",
      color: "#e2e8f0",
      fontFamily: "'DM Sans', 'Segoe UI', sans-serif",
    }}>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600&family=DM+Mono:wght@400;500&display=swap');
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { background: #020817; }
        select option { background: #1e293b; }
        @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.4} }
        @keyframes spin { to { transform: rotate(360deg) } }
        @keyframes fadeIn { from{opacity:0;transform:translateY(16px)} to{opacity:1;transform:none} }
        @keyframes shimmer {
          0% { background-position: -200% 0; }
          100% { background-position: 200% 0; }
        }
        .fade-in { animation: fadeIn .35s ease both; }
        ::-webkit-scrollbar { width: 6px; }
        ::-webkit-scrollbar-track { background: #0f172a; }
        ::-webkit-scrollbar-thumb { background: #334155; border-radius: 3px; }
      `}</style>

      {/* ── HEADER ── */}
      <header style={{
        borderBottom: "1px solid #1e293b",
        padding: "16px 32px",
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        position: "sticky",
        top: 0,
        background: "#020817ee",
        backdropFilter: "blur(12px)",
        zIndex: 100,
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{
            width: 36, height: 36, borderRadius: 10,
            background: "linear-gradient(135deg, #6366f1, #8b5cf6)",
            display: "flex", alignItems: "center", justifyContent: "center",
            fontSize: 18,
          }}>⚡</div>
          <div>
            <div style={{ fontWeight: 600, fontSize: 15, letterSpacing: -0.3 }}>Importador Velo</div>
            <div style={{ fontSize: 11, color: "#475569" }}>Automação de migração de dados</div>
          </div>
        </div>
        <StatusBadge online={ollamaInfo.online} modelos={ollamaInfo.modelos} />
      </header>

      {/* ── STEPS ── */}
      <div style={{ maxWidth: 760, margin: "0 auto", padding: "32px 24px" }}>
        
        {/* Indicador de etapa */}
        <div style={{
          display: "flex", alignItems: "center", gap: 0,
          marginBottom: 40,
        }}>
          {["Arquivo", "Análise IA", "Revisar", "Importar", "Concluído"].map((label, i) => (
            <div key={i} style={{ display: "flex", alignItems: "center", flex: i < 4 ? 1 : "none" }}>
              <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
                <div style={{
                  width: 28, height: 28, borderRadius: "50%",
                  background: i < etapa ? "#6366f1" : i === etapa ? "#6366f1" : "#1e293b",
                  border: i === etapa ? "2px solid #818cf8" : "none",
                  display: "flex", alignItems: "center", justifyContent: "center",
                  fontSize: 11, fontWeight: 600,
                  color: i <= etapa ? "#fff" : "#475569",
                  boxShadow: i === etapa ? "0 0 0 4px #6366f120" : "none",
                  transition: "all .3s",
                }}>
                  {i < etapa ? "✓" : i + 1}
                </div>
                <span style={{ fontSize: 10, color: i <= etapa ? "#94a3b8" : "#334155", whiteSpace: "nowrap" }}>
                  {label}
                </span>
              </div>
              {i < 4 && (
                <div style={{
                  flex: 1, height: 1,
                  background: i < etapa ? "#6366f1" : "#1e293b",
                  margin: "0 4px", marginBottom: 18,
                  transition: "background .3s",
                }} />
              )}
            </div>
          ))}
        </div>

        {/* ── ETAPA 0: UPLOAD ── */}
        {etapa === 0 && (
          <div className="fade-in">
            <h2 style={{ fontSize: 22, fontWeight: 600, marginBottom: 6 }}>
              Selecione o arquivo de origem
            </h2>
            <p style={{ color: "#64748b", fontSize: 14, marginBottom: 24 }}>
              CSV, XLSX, XLS ou JSON do sistema legado do cliente
            </p>

            <DropZone arquivo={arquivo} onFile={setArquivo} />

            <div style={{ marginTop: 28 }}>
              <label style={{ fontSize: 12, color: "#64748b", display: "block", marginBottom: 10 }}>
                TIPO DE ENTIDADE A IMPORTAR
              </label>
              <TipoSelector value={tipo} onChange={setTipo} />
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, marginTop: 20 }}>
              <div>
                <label style={{ fontSize: 12, color: "#64748b", display: "block", marginBottom: 6 }}>
                  CÓDIGO DA EMPRESA NO VELO
                </label>
                <input
                  type="number"
                  value={empresaId}
                  onChange={(e) => setEmpresaId(Number(e.target.value))}
                  min={1}
                  style={{
                    width: "100%", background: "#0f172a",
                    border: "1px solid #1e293b", borderRadius: 8,
                    padding: "10px 14px", color: "#e2e8f0", fontSize: 14,
                  }}
                />
              </div>
              <div>
                <label style={{ fontSize: 12, color: "#64748b", display: "block", marginBottom: 6 }}>
                  FORMATO DE SAÍDA
                </label>
                <select
                  value={formatoSaida}
                  onChange={(e) => setFormatoSaida(e.target.value)}
                  style={{
                    width: "100%", background: "#0f172a",
                    border: "1px solid #1e293b", borderRadius: 8,
                    padding: "10px 14px", color: "#e2e8f0", fontSize: 14, cursor: "pointer",
                  }}
                >
                  {FORMATOS.map((f) => (
                    <option key={f.value} value={f.value}>{f.label}</option>
                  ))}
                </select>
              </div>
            </div>

            {erro && (
              <div style={{
                marginTop: 16, padding: "10px 14px",
                background: "#7f1d1d20", border: "1px solid #7f1d1d",
                borderRadius: 8, fontSize: 13, color: "#fca5a5",
              }}>
                {erro}
              </div>
            )}

            {!ollamaInfo.online && (
              <div style={{
                marginTop: 12, padding: "10px 14px",
                background: "#78350f20", border: "1px solid #78350f",
                borderRadius: 8, fontSize: 12, color: "#fde68a",
              }}>
                ⚠ Ollama offline. Rode <code style={{ fontFamily: "monospace", background: "#00000040", padding: "1px 6px", borderRadius: 4 }}>ollama serve</code> e certifique que o modelo qwen2.5:7b está instalado.
              </div>
            )}

            <button
              onClick={handleAnalisar}
              disabled={!arquivo || loading}
              style={{
                marginTop: 24,
                width: "100%",
                padding: "14px",
                background: arquivo && !loading
                  ? "linear-gradient(135deg, #6366f1, #8b5cf6)"
                  : "#1e293b",
                border: "none", borderRadius: 12,
                color: arquivo && !loading ? "#fff" : "#334155",
                fontSize: 15, fontWeight: 600,
                cursor: arquivo && !loading ? "pointer" : "not-allowed",
                transition: "all .2s",
                display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
              }}
            >
              {loading ? (
                <>
                  <span style={{ display: "inline-block", animation: "spin 1s linear infinite" }}>⟳</span>
                  Analisando com IA...
                </>
              ) : "Analisar arquivo →"}
            </button>
          </div>
        )}

        {/* ── ETAPA 2: REVISÃO ── */}
        {etapa === 2 && analise && (
          <div className="fade-in">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 24 }}>
              <div>
                <h2 style={{ fontSize: 22, fontWeight: 600, marginBottom: 4 }}>
                  Revisar mapeamento
                </h2>
                <p style={{ color: "#64748b", fontSize: 14 }}>
                  A IA sugeriu o mapeamento abaixo. Ajuste se necessário antes de importar.
                </p>
              </div>
              <button onClick={() => setEtapa(0)} style={{
                background: "none", border: "1px solid #1e293b",
                borderRadius: 8, padding: "6px 12px",
                color: "#64748b", fontSize: 12, cursor: "pointer",
              }}>
                ← Voltar
              </button>
            </div>

            {/* Info do arquivo */}
            <div style={{
              display: "grid", gridTemplateColumns: "repeat(3, 1fr)",
              gap: 12, marginBottom: 20,
            }}>
              {[
                { label: "Arquivo", valor: analise.job_info.arquivo, icone: "📄" },
                { label: "Total de linhas", valor: analise.job_info.total_linhas.toLocaleString("pt-BR"), icone: "📊" },
                { label: "Colunas detectadas", valor: analise.colunas_origem.length, icone: "🔬" },
              ].map((item) => (
                <div key={item.label} style={{
                  background: "#0f172a", borderRadius: 10, padding: "14px",
                }}>
                  <div style={{ fontSize: 18, marginBottom: 4 }}>{item.icone}</div>
                  <div style={{ fontSize: 11, color: "#475569", marginBottom: 2 }}>{item.label}</div>
                  <div style={{
                    fontSize: 13, fontWeight: 500, color: "#94a3b8",
                    overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
                  }}>{item.valor}</div>
                </div>
              ))}
            </div>

            {/* Erros da amostra */}
            <div style={{ marginBottom: 16 }}>
              <ErrosPanel resumo={analise.erros_amostra} />
            </div>

            {/* Editor de mapeamento */}
            <div style={{
              background: "#0f172a", borderRadius: 12, padding: "20px",
              marginBottom: 20,
            }}>
              <div style={{ fontSize: 12, color: "#64748b", marginBottom: 14 }}>
                MAPEAMENTO DE COLUNAS
              </div>
              <MapeamentoEditor
                analise={analise}
                mapeamento={mapeamento}
                onChange={setMapeamento}
                tipo={tipo}
              />
            </div>

            {/* Formato de saída */}
            <div style={{ marginBottom: 20 }}>
              <div style={{ fontSize: 12, color: "#64748b", marginBottom: 10 }}>
                FORMATO DO ARQUIVO DE SAÍDA
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                {FORMATOS.map((f) => (
                  <button
                    key={f.value}
                    onClick={() => setFormatoSaida(f.value)}
                    style={{
                      flex: 1, padding: "10px",
                      background: formatoSaida === f.value ? "#6366f115" : "#0f172a",
                      border: formatoSaida === f.value ? "1.5px solid #6366f1" : "1.5px solid #1e293b",
                      borderRadius: 10, cursor: "pointer", textAlign: "left",
                    }}
                  >
                    <div style={{ fontSize: 12, fontWeight: 600, color: formatoSaida === f.value ? "#a5b4fc" : "#64748b" }}>
                      {f.label}
                    </div>
                    <div style={{ fontSize: 10, color: "#475569", marginTop: 2 }}>{f.desc}</div>
                  </button>
                ))}
              </div>
            </div>

            {erro && (
              <div style={{
                marginBottom: 12, padding: "10px 14px",
                background: "#7f1d1d20", border: "1px solid #7f1d1d",
                borderRadius: 8, fontSize: 13, color: "#fca5a5",
              }}>
                {erro}
              </div>
            )}

            <button
              onClick={handleImportar}
              disabled={loading}
              style={{
                width: "100%", padding: "14px",
                background: "linear-gradient(135deg, #6366f1, #8b5cf6)",
                border: "none", borderRadius: 12,
                color: "#fff", fontSize: 15, fontWeight: 600,
                cursor: loading ? "not-allowed" : "pointer",
                display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
              }}
            >
              {loading
                ? <><span style={{ animation: "spin 1s linear infinite", display: "inline-block" }}>⟳</span> Iniciando...</>
                : `Importar ${analise.job_info.total_linhas.toLocaleString("pt-BR")} registros →`
              }
            </button>
          </div>
        )}

        {/* ── ETAPA 3: PROGRESSO ── */}
        {etapa === 3 && (
          <div className="fade-in">
            <h2 style={{ fontSize: 22, fontWeight: 600, marginBottom: 6 }}>
              Processando importação
            </h2>
            <p style={{ color: "#64748b", fontSize: 14, marginBottom: 32 }}>
              Os dados estão sendo validados e transformados em background.
            </p>

            <div style={{
              background: "#0f172a", borderRadius: 16, padding: "32px",
              textAlign: "center",
            }}>
              <div style={{ fontSize: 48, marginBottom: 16 }}>
                {jobStatus?.status === "erro" ? "❌" : "⚙️"}
              </div>

              {jobStatus && (
                <div style={{ marginBottom: 24 }}>
                  <ProgressBar
                    value={jobStatus.progresso || 0}
                    status={jobStatus.status || "processando"}
                  />
                </div>
              )}

              <div style={{ display: "flex", justifyContent: "center", gap: 24, fontSize: 12, color: "#475569" }}>
                {jobStatus?.total_linhas > 0 && (
                  <span>
                    <span style={{ color: "#94a3b8", fontWeight: 500 }}>
                      {jobStatus.total_linhas?.toLocaleString("pt-BR")}
                    </span> linhas
                  </span>
                )}
                {jobStatus?.linhas_validas > 0 && (
                  <span>
                    <span style={{ color: "#22c55e", fontWeight: 500 }}>
                      {jobStatus.linhas_validas?.toLocaleString("pt-BR")}
                    </span> válidas
                  </span>
                )}
              </div>

              {jobStatus?.erro_fatal && (
                <div style={{
                  marginTop: 16, padding: "10px", background: "#7f1d1d20",
                  borderRadius: 8, fontSize: 12, color: "#fca5a5",
                }}>
                  {jobStatus.erro_fatal}
                </div>
              )}
            </div>
          </div>
        )}

        {/* ── ETAPA 4: CONCLUÍDO ── */}
        {etapa === 4 && jobStatus && (
          <div className="fade-in" style={{ textAlign: "center" }}>
            <div style={{
              width: 80, height: 80, borderRadius: "50%",
              background: "linear-gradient(135deg, #22c55e, #16a34a)",
              display: "flex", alignItems: "center", justifyContent: "center",
              fontSize: 36, margin: "0 auto 24px",
              boxShadow: "0 0 40px #22c55e40",
            }}>✓</div>

            <h2 style={{ fontSize: 24, fontWeight: 600, marginBottom: 8 }}>
              Importação concluída!
            </h2>
            <p style={{ color: "#64748b", fontSize: 14, marginBottom: 32 }}>
              Arquivo pronto para importar no sistema Velo
            </p>

            {/* Stats */}
            <div style={{
              display: "grid", gridTemplateColumns: "repeat(3, 1fr)",
              gap: 12, marginBottom: 32, textAlign: "left",
            }}>
              {[
                {
                  label: "Registros exportados",
                  valor: jobStatus.linhas_exportadas?.toLocaleString("pt-BR") || "—",
                  cor: "#22c55e",
                },
                {
                  label: "Erros encontrados",
                  valor: jobStatus.erros?.total_erros || 0,
                  cor: jobStatus.erros?.total_erros > 0 ? "#ef4444" : "#22c55e",
                },
                {
                  label: "Avisos",
                  valor: jobStatus.erros?.total_avisos || 0,
                  cor: jobStatus.erros?.total_avisos > 0 ? "#eab308" : "#22c55e",
                },
              ].map((s) => (
                <div key={s.label} style={{
                  background: "#0f172a", borderRadius: 12, padding: "16px",
                }}>
                  <div style={{ fontSize: 24, fontWeight: 700, color: s.cor }}>{s.valor}</div>
                  <div style={{ fontSize: 11, color: "#475569", marginTop: 4 }}>{s.label}</div>
                </div>
              ))}
            </div>

            {jobStatus.erros?.total_erros > 0 && (
              <div style={{ marginBottom: 20, textAlign: "left" }}>
                <ErrosPanel resumo={jobStatus.erros} />
              </div>
            )}

            <div style={{ display: "flex", gap: 12 }}>
              <button
                onClick={handleDownload}
                style={{
                  flex: 1, padding: "14px",
                  background: "linear-gradient(135deg, #6366f1, #8b5cf6)",
                  border: "none", borderRadius: 12,
                  color: "#fff", fontSize: 15, fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                ⬇ Baixar arquivo
              </button>
              <button
                onClick={resetar}
                style={{
                  padding: "14px 24px",
                  background: "#0f172a",
                  border: "1px solid #1e293b", borderRadius: 12,
                  color: "#64748b", fontSize: 14,
                  cursor: "pointer",
                }}
              >
                Nova importação
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}