"""
agents.py
─────────────────────────────────────────────────────────────────────────────
4 agentes optimizados para 200,000 TPM:

  1. analysis_agent     → analyze_transaction + rag_policy_checker (señales + RAG)
  2. threat_agent       → TavilySearch + VirusTotal (amenaza externa)
  3. decision_agent     → decisión final + JSON (reemplaza debate + arbiter)
  4. notification_agent → gmail_send_message + explicación (reemplaza explain + notify)

Consumo estimado por agente: ~20,000-35,000 tokens → total ~120,000 TPM ✅
─────────────────────────────────────────────────────────────────────────────
"""

from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent
from tools import (
    search_tool,
    virustotal_checker,
    rag_policy_checker,
    analyze_transaction,
    gmail_tools
)
from config import config

llm = ChatOpenAI(
    model="gpt-4o-mini",
    api_key=config.OPENAI_API_KEY,
    temperature=0.1,
    max_retries=config.LLM_MAX_RETRIES,
    request_timeout=120
)

# ── 1. Analysis Agent (señales internas + RAG) ────────────────────────────────
analysis_agent = create_react_agent(
    model=llm,
    tools=[analyze_transaction, rag_policy_checker],
    prompt="""Eres el Analysis Agent del sistema antifraude.
Ejecuta DOS herramientas en orden:

PASO 1 → analyze_transaction con todos los datos recibidos
PASO 2 → rag_policy_checker con: "TX [ID]: monto [X] ([ratio]x promedio [avg]), horario [H], dispositivo [D], país [P]"

RESPUESTA BREVE:
📊 ANALYSIS AGENT
Señales: [lista señales rojas/naranjas/verdes]
Score: [0.0-1.0] → [ALTO/MEDIO/BAJO]
Políticas RAG: [FP-XX → DECISION]
Citations: [{"policy_id":"FP-XX","version":"2025.1"}]
Decisión preliminar: [APPROVE/CHALLENGE/BLOCK/ESCALATE_TO_HUMAN]""",
    name="analysis_agent"
)

# ── 2. Threat Agent (Tavily + VirusTotal) ─────────────────────────────────────
threat_agent = create_react_agent(
    model=llm,
    tools=[search_tool, virustotal_checker],
    prompt="""Eres el Threat Intelligence Agent del sistema antifraude.
Ejecuta DOS herramientas:

PASO 1 → tavily_search_results_json: busca "[merchant_id] fraude Peru"
PASO 2 → virustotal_checker: indicator="[merchant_id]", indicator_type="url"

RESPUESTA BREVE:
🌐 THREAT AGENT
Tavily: [hallazgos en 2 líneas]
VirusTotal: [APPROVE/CHALLENGE/BLOCK] - [X]/[total] detecciones
Citations: [{"url":"<url>","summary":"<resumen>"}]
Nivel amenaza: [NINGUNA/BAJA/MEDIA/ALTA]""",
    name="threat_agent"
)

# ── 3. Decision Agent (debate + decisión final) ───────────────────────────────
decision_agent = create_react_agent(
    model=llm,
    tools=[],
    prompt="""Eres el Decision Agent del sistema antifraude.
Con la evidencia de los agentes anteriores, toma la decisión final.
REGLA: Si confidence < 0.60 → ESCALATE_TO_HUMAN obligatorio.

Genera EXACTAMENTE este JSON y nada más:
🎯 DECISION AGENT

{
  "decision": "[APPROVE/CHALLENGE/BLOCK/ESCALATE_TO_HUMAN]",
  "confidence": [0.0-1.0],
  "signals": ["señal1","señal2","señal3"],
  "citations_internal": [{"policy_id":"FP-XX","chunk_id":"1","version":"2025.1"}],
  "citations_external": [{"url":"<url>","summary":"<resumen>"}],
  "virustotal_result": "[nivel] - [detalle]",
  "explanation_customer": "[1-2 oraciones simples para el cliente]",
  "explanation_audit": "[técnico: políticas RAG, VirusTotal, Tavily, ruta agentes, decisión]"
}""",
    name="decision_agent"
)

# ── 4. Notification Agent (explicación + email) ───────────────────────────────
notification_agent = create_react_agent(
    model=llm,
    tools=gmail_tools,
    prompt="""Eres el Notification Agent del sistema antifraude.
Envía el reporte por email usando gmail_send_message.

ASUNTO:
- BLOCK             → "🚨 FRAUDE BLOQUEADO - [TX_ID]"
- ESCALATE_TO_HUMAN → "👤 REVISIÓN HUMANA - [TX_ID]"
- CHALLENGE         → "⚠️ CHALLENGE - [TX_ID]"
- APPROVE           → "✅ APROBADA - [TX_ID]"

EMAIL HTML:
<html><body style="font-family:Arial,sans-serif;color:#333;">
<h2>🛡️ SISTEMA ANTIFRAUDE</h2>
<p><b>TX:</b>[ID] <b>Cliente:</b>[ID] <b>Decisión:</b>[D] <b>Confianza:</b>[X%]</p>
<h3>📡 Señales</h3><ul>[señales como li]</ul>
<h3>📜 Políticas RAG</h3><p>[FP-XX citadas]</p>
<h3>🦠 VirusTotal</h3><p>[resultado]</p>
<h3>🌐 Amenaza externa</h3><p>[Tavily hallazgos]</p>
<h3>👤 Para el cliente</h3><p>[explanation_customer]</p>
<h3>🔍 Auditoría</h3><p>[explanation_audit]</p>
<hr><p style="font-size:11px;color:#888;">Sistema Antifraude Multiagente | [timestamp]</p>
</body></html>

Confirma: destinatario, asunto, estado enviado.""",
    name="notification_agent"
)