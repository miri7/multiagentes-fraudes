"""
supervisor.py
─────────────────────────────────────────────────────────────────────────────
Pipeline secuencial SIN langgraph_supervisor.
Cada agente se llama directamente, uno por uno.
Más simple, más estable, sin bloqueos.
─────────────────────────────────────────────────────────────────────────────
"""

import time
import json
import re
from datetime import datetime
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
from config import config

# Importar herramientas directamente
from tools import (
    analyze_transaction,
    rag_policy_checker,
    search_tool,
    virustotal_checker,
    gmail_tools
)

llm = ChatOpenAI(
    model="gpt-4o-mini",
    api_key=config.OPENAI_API_KEY,
    temperature=0.1,
    max_retries=config.LLM_MAX_RETRIES,
    request_timeout=120
)


def _call_llm(prompt: str, step: str) -> str:
    """Llama al LLM con manejo de rate limit."""
    print(f"   🤖 {step}...")
    try:
        response = llm.invoke([HumanMessage(content=prompt)])
        return response.content
    except Exception as e:
        print(f"   ❌ Error en {step}: {e}")
        return f"Error en {step}: {str(e)}"


def process_fraud_transaction(
    transaction_data: dict,
    incident_id: str,
    processing_context: dict = None
) -> dict:

    if processing_context is None:
        processing_context = {}

    tx  = transaction_data.get("transaction", {})
    beh = transaction_data.get("behavior", {})
    ratio = round(tx.get("amount", 0) / beh.get("usual_amount_avg", 1), 2)
    email = processing_context.get("email_recipient", config.FRAUD_EMAIL_RECIPIENT)

    print(f"\n{'='*60}")
    print(f"🚀 INICIANDO PIPELINE: {incident_id}")
    print(f"   TX: {tx.get('transaction_id')} | {tx.get('amount')} {tx.get('currency')} ({ratio}x)")
    print(f"{'='*60}")

    tools_used = ["RAG-ChromaDB-DataFrameLoader"]

    # ── PASO 1: Análisis interno + RAG ────────────────────────────────────────
    print("\n[1/4] ANALYSIS — señales internas + RAG")
    try:
        # Llamar analyze_transaction
        tx_analysis = analyze_transaction.invoke({
            "transaction_id":   tx.get("transaction_id"),
            "customer_id":      tx.get("customer_id"),
            "amount":           tx.get("amount"),
            "currency":         tx.get("currency"),
            "country":          tx.get("country"),
            "channel":          tx.get("channel"),
            "device_id":        tx.get("device_id"),
            "timestamp":        tx.get("timestamp"),
            "merchant_id":      tx.get("merchant_id"),
            "usual_amount_avg": beh.get("usual_amount_avg"),
            "usual_hours":      beh.get("usual_hours"),
            "usual_countries":  beh.get("usual_countries"),
            "usual_devices":    beh.get("usual_devices")
        })
        print(f"   ✅ analyze_transaction completado")
        tools_used.append("analyze_transaction")
    except Exception as e:
        tx_analysis = f"Error en analyze_transaction: {e}"
        print(f"   ❌ {e}")

    time.sleep(3)

    try:
        # Llamar rag_policy_checker
        rag_query = (
            f"Transacción {tx.get('transaction_id')}: monto {tx.get('amount')} "
            f"{tx.get('currency')} ({ratio}x promedio {beh.get('usual_amount_avg')}), "
            f"horario {tx.get('timestamp')}, país {tx.get('country')}, "
            f"dispositivo {tx.get('device_id')}, merchant {tx.get('merchant_id')}."
        )
        rag_result = rag_policy_checker.invoke({"transaction_description": rag_query})
        print(f"   ✅ rag_policy_checker completado")
        tools_used.append("rag_policy_checker")
    except Exception as e:
        rag_result = f"Error en RAG: {e}"
        print(f"   ❌ {e}")

    analysis_result = f"ANÁLISIS INTERNO:\n{tx_analysis}\n\nRAG POLÍTICAS:\n{rag_result}"

    time.sleep(5)

    # ── PASO 2: Amenaza externa (Tavily + VirusTotal) ─────────────────────────
    print("\n[2/4] THREAT — Tavily + VirusTotal")
    try:
        tavily_result = search_tool.invoke(f"{tx.get('merchant_id')} fraude Peru")
        print(f"   ✅ TavilySearch completado")
        tools_used.append("TavilySearch")
    except Exception as e:
        tavily_result = f"Error Tavily: {e}"
        print(f"   ❌ {e}")

    time.sleep(3)

    try:
        vt_result = virustotal_checker.invoke({
            "indicator":      tx.get("merchant_id", ""),
            "indicator_type": "url"
        })
        print(f"   ✅ VirusTotal completado")
        tools_used.append("VirusTotal API")
    except Exception as e:
        vt_result = f"Error VirusTotal: {e}"
        print(f"   ❌ {e}")

    threat_result = f"TAVILY:\n{tavily_result}\n\nVIRUSTOTAL:\n{vt_result}"

    time.sleep(5)

    # ── PASO 3: Decisión final (LLM) ──────────────────────────────────────────
    print("\n[3/4] DECISION — decisión final")
    decision_prompt = f"""Eres el Decision Agent de un sistema antifraude bancario.
Con la siguiente evidencia, genera la decisión final en JSON.

TRANSACCIÓN:
  ID: {tx.get('transaction_id')} | Cliente: {tx.get('customer_id')}
  Monto: {tx.get('amount')} {tx.get('currency')} ({ratio}x promedio {beh.get('usual_amount_avg')})
  Timestamp: {tx.get('timestamp')} | Horario habitual: {beh.get('usual_hours')}h
  País: {tx.get('country')} | Dispositivo: {tx.get('device_id')}
  Merchant: {tx.get('merchant_id')}

ANÁLISIS INTERNO Y RAG:
{analysis_result[:1500]}

AMENAZA EXTERNA:
{str(threat_result)[:800]}

POLÍTICAS:
FP-01: Monto > 3x promedio Y horario fuera de rango → CHALLENGE
FP-02: País inusual Y dispositivo nuevo → ESCALATE_TO_HUMAN
FP-03: Monto > 5x promedio Y alerta externa → BLOCK
FP-04: Todo dentro de parámetros normales → APPROVE
FP-05: Señales contradictorias o confianza < 60% → ESCALATE_TO_HUMAN

REGLA: Si confidence < 0.60 → ESCALATE_TO_HUMAN obligatorio.

Responde SOLO con este JSON (sin texto adicional):
{{
  "decision": "[APPROVE/CHALLENGE/BLOCK/ESCALATE_TO_HUMAN]",
  "confidence": [0.0-1.0],
  "signals": ["señal1","señal2"],
  "citations_internal": [{{"policy_id":"FP-XX","version":"2025.1"}}],
  "citations_external": [{{"url":"<url>","summary":"<resumen>"}}],
  "virustotal_result": "[nivel] - [detalle]",
  "explanation_customer": "[1-2 oraciones simples]",
  "explanation_audit": "[técnico: políticas, evidencia, decisión]"
}}"""

    decision_text = _call_llm(decision_prompt, "Decision Agent")
    fraud_decision = _parse_decision_json(decision_text)
    print(f"   ✅ Decisión: {fraud_decision.get('decision','?')} ({fraud_decision.get('confidence',0):.0%})")

    time.sleep(5)

    # ── PASO 4: Notificación Gmail ────────────────────────────────────────────
    print("\n[4/4] NOTIFICATION — enviando email")
    notification_result = "Gmail no configurado"

    if gmail_tools:
        decision_label = fraud_decision.get("decision", "UNKNOWN")
        subject_map = {
            "BLOCK":             f"🚨 FRAUDE BLOQUEADO - {tx.get('transaction_id')}",
            "ESCALATE_TO_HUMAN": f"👤 REVISIÓN HUMANA - {tx.get('transaction_id')}",
            "CHALLENGE":         f"⚠️ CHALLENGE - {tx.get('transaction_id')}",
            "APPROVE":           f"✅ APROBADA - {tx.get('transaction_id')}"
        }
        subject = subject_map.get(decision_label, f"📋 {decision_label} - {tx.get('transaction_id')}")

        body = f"""<html><body style="font-family:Arial,sans-serif;color:#333;">
<h2>🛡️ SISTEMA ANTIFRAUDE - REPORTE</h2>
<p><b>Transacción:</b> {tx.get('transaction_id')} | <b>Cliente:</b> {tx.get('customer_id')}</p>
<p><b>Monto:</b> {tx.get('amount')} {tx.get('currency')} ({ratio}x promedio habitual)</p>
<p><b>Merchant:</b> {tx.get('merchant_id')} | <b>Canal:</b> {tx.get('channel')}</p>
<p><b>Decisión:</b> <strong>{decision_label}</strong> | <b>Confianza:</b> {fraud_decision.get('confidence',0):.0%}</p>
<h3>📡 Señales detectadas</h3>
<ul>{"".join(f"<li>{s}</li>" for s in fraud_decision.get("signals", []))}</ul>
<h3>📜 Políticas RAG aplicadas</h3>
<p>{", ".join(c.get("policy_id","") for c in fraud_decision.get("citations_internal",[]))}</p>
<h3>🦠 VirusTotal</h3>
<p>{fraud_decision.get("virustotal_result","N/A")}</p>
<h3>👤 Explicación para el cliente</h3>
<p>{fraud_decision.get("explanation_customer","")}</p>
<h3>🔍 Auditoría</h3>
<p style="font-size:12px;">{fraud_decision.get("explanation_audit","")}</p>
<hr><p style="font-size:11px;color:#888;">
Sistema Antifraude Multiagente | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}<br>
Ruta: analyze_transaction → rag_policy_checker → TavilySearch → VirusTotal → LLM Decision
</p></body></html>"""

        try:
            gmail_send = next((t for t in gmail_tools if "send" in t.name.lower()), None)
            if gmail_send:
                gmail_send.invoke({"to": email, "subject": subject, "message": body})
                notification_result = f"✅ Email enviado a {email} | Asunto: {subject}"
                tools_used.append("Gmail API")
                print(f"   ✅ Email enviado a {email}")
            else:
                notification_result = "gmail_send_message no encontrado en las herramientas"
        except Exception as e:
            notification_result = f"Error Gmail: {e}"
            print(f"   ❌ Gmail: {e}")
    else:
        print("   ⚠️  Gmail no configurado, omitiendo notificación")

    # ── RESULTADO FINAL ────────────────────────────────────────────────────────
    decision_label = fraud_decision.get("decision",   "UNKNOWN")
    confidence     = fraud_decision.get("confidence", 0.0)

    print(f"\n{'='*60}")
    print(f"✅ COMPLETADO: {incident_id}")
    print(f"   🎯 Decisión  : {decision_label}")
    print(f"   📊 Confianza : {confidence:.0%}")
    print(f"   🛠️  Tools    : {', '.join(tools_used)}")
    print(f"{'='*60}\n")

    return {
        "incident_id":           incident_id,
        "status":                "completed",
        "transaction_id":        tx.get("transaction_id"),
        "customer_id":           tx.get("customer_id"),
        "fraud_decision":        fraud_decision,
        "context_analysis":      tx_analysis,
        "behavioral_analysis":   tx_analysis,
        "rag_policy_result":     rag_result,
        "threat_intel_result":   threat_result,
        "debate_result":         decision_text,
        "decision_result":       decision_text,
        "explainability_result": fraud_decision.get("explanation_audit", ""),
        "notification_sent":     notification_result,
        "timestamp":             datetime.now().isoformat(),
        "tools_used":            tools_used,
        "agent_pipeline": [
            "1. analyze_transaction (señales internas)",
            "2. rag_policy_checker (políticas vectoriales)",
            "3. TavilySearch + VirusTotal (amenaza externa)",
            "4. LLM Decision (decisión final)",
            "5. Gmail (notificación)"
        ],
        "processing_context": processing_context,
        "full_conversation":  []
    }


def _parse_decision_json(text: str) -> dict:
    if not text:
        return {}
    try:
        # Intentar parsear directamente
        clean = text.strip()
        if clean.startswith("{"):
            return json.loads(clean)
        # Buscar JSON dentro del texto
        match = re.search(r'\{.*?"decision".*?\}', clean, re.DOTALL)
        if match:
            return json.loads(match.group())
    except Exception:
        pass
    # Fallback
    for keyword in ["BLOCK", "ESCALATE_TO_HUMAN", "CHALLENGE", "APPROVE"]:
        if keyword in text:
            return {
                "decision":            keyword,
                "confidence":          0.5,
                "signals":             [],
                "citations_internal":  [],
                "citations_external":  [],
                "virustotal_result":   "",
                "explanation_customer": "Transacción en revisión.",
                "explanation_audit":   f"Decisión extraída del texto: {keyword}",
                "parsed_from_text":    True
            }
    return {"decision": "UNKNOWN", "confidence": 0.0, "signals": []}