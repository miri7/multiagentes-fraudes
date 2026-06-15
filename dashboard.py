"""
dashboard.py
─────────────────────────────────────────────────────────────────────────────
Dashboard Streamlit del Sistema Antifraude Multiagente.

Secciones:
  1. KPIs y estado del sistema
  2. Formulario con casos T-1001 y T-1002 precargados
  3. Cola HITL con resolución de analista
  4. Historial de incidentes con detalle completo por agente
─────────────────────────────────────────────────────────────────────────────
"""

import streamlit as st
import requests
import json
from datetime import datetime, timedelta

st.set_page_config(
    page_title="🛡️ Fraud Detection Dashboard",
    page_icon="🛡️",
    layout="wide"
)

BASE_URL = "http://localhost:8000"

# ── Session State ──────────────────────────────────────────────────────────────
for key, default in {
    "last_refresh": datetime.now(),
    "auto_refresh": False
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

# ── Helpers ───────────────────────────────────────────────────────────────────
def get_health():
    try:
        r = requests.get(f"{BASE_URL}/health", timeout=15)
        return r.ok, r.json() if r.ok else None
    except:
        return False, None

def get_incidents():
    try:
        r = requests.get(f"{BASE_URL}/incidents", timeout=15)
        return r.json().get("incidents", []) if r.ok else []
    except:
        return []

def get_hitl_queue():
    try:
        r = requests.get(f"{BASE_URL}/hitl/queue", timeout=15)
        return r.json().get("queue", []) if r.ok else []
    except:
        return []

def badge(decision):
    return {"BLOCK": "🔴 BLOCK", "ESCALATE_TO_HUMAN": "👤 ESCALATE",
            "CHALLENGE": "🟠 CHALLENGE", "APPROVE": "🟢 APPROVE"}.get(decision, f"❓ {decision}")

def fmt_ts(ts):
    try:
        return datetime.fromisoformat(ts).strftime("%d/%m/%Y %H:%M:%S")
    except:
        return ts

# ══════════════════════════════════════════════════════════════════════════════
# HEADER
# ══════════════════════════════════════════════════════════════════════════════
st.title("🛡️ Fraud Detection – Sistema Antifraude Multiagente")
st.markdown("**RAG + VirusTotal + Tavily + Debate Agents + HITL + Gmail**")

c1, c2, c3 = st.columns([3, 1, 1])
with c1:
    st.caption(f"Última actualización: {st.session_state.last_refresh.strftime('%H:%M:%S')}")
with c2:
    if st.button("🔄 Actualizar"):
        st.session_state.last_refresh = datetime.now()
        st.rerun()
with c3:
    st.session_state.auto_refresh = st.toggle("Auto-refresh", value=st.session_state.auto_refresh)

st.divider()

# ══════════════════════════════════════════════════════════════════════════════
# KPIs Y ESTADO
# ══════════════════════════════════════════════════════════════════════════════
st.subheader("🌐 Estado del Sistema")
online, health = get_health()
incidents = get_incidents()
hitl_q    = get_hitl_queue()

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("🖥️ Servidor",       "ONLINE" if online else "OFFLINE")
c2.metric("📊 Total",          len(incidents))
c3.metric("🔴 BLOCK",          len([i for i in incidents if i.get("fraud_decision", {}).get("decision") == "BLOCK"]))
c4.metric("🟠 CHALLENGE",      len([i for i in incidents if i.get("fraud_decision", {}).get("decision") == "CHALLENGE"]))
c5.metric("🟢 APPROVE",        len([i for i in incidents if i.get("fraud_decision", {}).get("decision") == "APPROVE"]))
c6.metric("👤 HITL pendientes", len(hitl_q))

if health:
    with st.expander("📋 Estado detallado del sistema"):
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**APIs configuradas:**")
            for api, status in health.get("api_configuration", {}).items():
                st.write(f"- {api}: {status}")
        with c2:
            st.markdown("**Pipeline de agentes:**")
            for step in health.get("agent_pipeline", []):
                st.write(f"- {step}")

st.divider()

# ══════════════════════════════════════════════════════════════════════════════
# FORMULARIO DE TRANSACCIÓN
# ══════════════════════════════════════════════════════════════════════════════
st.subheader("💳 Analizar Transacción")

preset = st.selectbox("⚡ Cargar caso de ejemplo del ejercicio", [
    "Manual",
    "T-1001 — CU-001 | 1800 PEN | 03:15h | D-01 → esperado: CHALLENGE (3.6x, horario inusual)",
    "T-1002 — CU-002 | 9500 PEN | 23:44h | D-02 → esperado: BLOCK (7.9x, horario inusual)"
])

presets = {
    "Manual": dict(
        transaction_id="T-1003", customer_id="CU-003", amount=300.0,
        currency="PEN", country="PE", channel="Web", device_id="D-03",
        merchant_id="M-003", timestamp=datetime.now().isoformat()[:16],
        usual_amount_avg=500.0, usual_hours="08-20",
        usual_countries="PE", usual_devices="D-03", email_recipient=""
    ),
    "T-1001 — CU-001 | 1800 PEN | 03:15h | D-01 → esperado: CHALLENGE (3.6x, horario inusual)": dict(
        transaction_id="T-1001", customer_id="CU-001", amount=1800.0,
        currency="PEN", country="PE", channel="Web", device_id="D-01",
        merchant_id="M-001", timestamp="2025-12-17T03:15",
        usual_amount_avg=500.0, usual_hours="08-20",
        usual_countries="PE", usual_devices="D-01", email_recipient=""
    ),
    "T-1002 — CU-002 | 9500 PEN | 23:44h | D-02 → esperado: BLOCK (7.9x, horario inusual)": dict(
        transaction_id="T-1002", customer_id="CU-002", amount=9500.0,
        currency="PEN", country="PE", channel="movil", device_id="D-02",
        merchant_id="M-002", timestamp="2025-12-17T23:44",
        usual_amount_avg=1200.0, usual_hours="09-22",
        usual_countries="PE", usual_devices="D-02", email_recipient=""
    ),
}
d = presets[preset]

with st.form("tx_form", clear_on_submit=True):
    st.markdown("**📋 Datos de la Transacción (tabla TRANSACTIONS)**")
    c1, c2, c3 = st.columns(3)
    transaction_id = c1.text_input("Transaction ID", value=d["transaction_id"])
    customer_id    = c2.text_input("Customer ID",    value=d["customer_id"])
    merchant_id    = c3.text_input("Merchant ID",    value=d["merchant_id"])

    c1, c2, c3, c4 = st.columns(4)
    amount    = c1.number_input("Monto",    value=float(d["amount"]),  min_value=0.01, step=0.01)
    currency  = c2.text_input("Moneda",    value=d["currency"])
    country   = c3.text_input("País",      value=d["country"])
    channels  = ["Web", "movil", "ATM", "POS"]
    channel   = c4.selectbox("Canal", channels,
                              index=channels.index(d["channel"]) if d["channel"] in channels else 0)

    c1, c2 = st.columns(2)
    device_id = c1.text_input("Device ID",       value=d["device_id"])
    timestamp = c2.text_input("Timestamp (ISO)", value=d["timestamp"])

    st.markdown("**🧠 Comportamiento Habitual del Cliente (tabla CUSTOMER_BEHAVIOR)**")
    c1, c2, c3, c4 = st.columns(4)
    usual_amount_avg = c1.number_input("Monto promedio habitual", value=float(d["usual_amount_avg"]), min_value=0.01, step=0.01)
    usual_hours      = c2.text_input("Horario habitual (HH-HH)", value=d["usual_hours"])
    usual_countries  = c3.text_input("Países habituales",        value=d["usual_countries"])
    usual_devices    = c4.text_input("Dispositivos habituales",  value=d["usual_devices"])

    email_recipient = st.text_input(
        "📧 Email de notificación",
        value=d["email_recipient"],
        placeholder="fraud-team@empresa.com"
    )

    submitted = st.form_submit_button(
        "🚀 Iniciar Análisis Antifraude (RAG + VirusTotal + Tavily + Gmail)",
        use_container_width=True,
        type="primary"
    )

    if submitted:
        payload = {
            "transaction_id": transaction_id, "customer_id": customer_id,
            "amount": amount, "currency": currency, "country": country,
            "channel": channel, "device_id": device_id,
            "timestamp": timestamp or datetime.now().isoformat(),
            "merchant_id": merchant_id,
            "usual_amount_avg": usual_amount_avg, "usual_hours": usual_hours,
            "usual_countries": usual_countries, "usual_devices": usual_devices,
            "email_recipient": email_recipient or None
        }

        with st.spinner("🤖 Pipeline ejecutándose: context→behavioral→rag→threat(tavily+virustotal)→debate→decision→explain→gmail... (90-150 seg)"):
            try:
                r = requests.post(f"{BASE_URL}/webhook/transaction", json=payload, timeout=300)
                if r.ok:
                    res      = r.json()
                    iid      = res["incident_id"]
                    decision = res.get("decision", "UNKNOWN")
                    conf     = res.get("confidence", 0.0)
                    is_hitl  = res.get("hitl", False)

                    if decision == "BLOCK":
                        st.error(f"🔴 **BLOCK** | ID: {iid} | Confianza: {conf:.0%}")
                    elif decision == "ESCALATE_TO_HUMAN":
                        st.warning(f"👤 **ESCALATE_TO_HUMAN** | ID: {iid} | Confianza: {conf:.0%}")
                    elif decision == "CHALLENGE":
                        st.warning(f"🟠 **CHALLENGE** | ID: {iid} | Confianza: {conf:.0%}")
                    else:
                        st.success(f"🟢 **APPROVE** | ID: {iid} | Confianza: {conf:.0%}")

                    tools = res.get("tools_used", [])
                    st.info(f"🛠️ Herramientas usadas: {', '.join(tools)}")

                    if is_hitl:
                        st.warning("👤 Caso enviado a la **cola de revisión humana (HITL)**")
                else:
                    st.error(f"❌ Error del servidor: {r.text}")

            except requests.exceptions.Timeout:
                st.warning("⏱️ El análisis está tardando más de lo esperado. Revisa el historial en unos minutos.")
            except requests.exceptions.ConnectionError:
                st.error("🔌 No se puede conectar. Asegúrate de que `python webhook_server.py` esté corriendo.")
            except Exception as e:
                st.error(f"❌ Error inesperado: {e}")

st.divider()

# ══════════════════════════════════════════════════════════════════════════════
# COLA HITL
# ══════════════════════════════════════════════════════════════════════════════
st.subheader("👤 Cola de Revisión Humana (HITL)")

hitl_cases = get_hitl_queue()
if hitl_cases:
    st.warning(f"**{len(hitl_cases)} caso(s) pendiente(s) de revisión humana**")
    for case in hitl_cases:
        with st.expander(
            f"👤 {case['incident_id']} | TX: {case['transaction_id']} | "
            f"Cliente: {case['customer_id']} | Confianza: {case.get('confidence', 0):.0%}"
        ):
            c1, c2 = st.columns(2)
            c1.write(f"**Monto:** {case.get('amount')} {case.get('currency')}")
            c1.write(f"**Señales:** {', '.join(case.get('signals', []))}")
            c2.write(f"**Recibido:** {fmt_ts(case.get('timestamp', ''))}")
            c2.write(f"**Estado:** {case.get('status', 'pending').upper()}")

            with st.form(f"hitl_{case['incident_id']}"):
                resolution    = st.radio("Decisión del analista", ["APPROVE", "BLOCK"], horizontal=True)
                analyst_notes = st.text_area("Notas del analista", placeholder="Motivo de la resolución...")
                analyst_id    = st.text_input("ID Analista", placeholder="analista@empresa.com")
                if st.form_submit_button("✅ Resolver y registrar en Audit Trail"):
                    try:
                        r = requests.post(
                            f"{BASE_URL}/hitl/resolve/{case['incident_id']}",
                            json={"resolution": resolution, "analyst_notes": analyst_notes, "analyst_id": analyst_id},
                            timeout=10
                        )
                        if r.ok:
                            st.success(f"✅ Caso resuelto como **{resolution}**")
                            st.rerun()
                        else:
                            st.error(f"Error: {r.text}")
                    except Exception as e:
                        st.error(f"Error: {e}")
else:
    st.success("✅ No hay casos pendientes de revisión humana")

st.divider()

# ══════════════════════════════════════════════════════════════════════════════
# HISTORIAL DE INCIDENTES
# ══════════════════════════════════════════════════════════════════════════════
st.subheader("📈 Historial de Incidentes")

c1, c2, c3 = st.columns(3)
decision_filter = c1.selectbox("Filtrar por decisión", ["Todas", "BLOCK", "ESCALATE_TO_HUMAN", "CHALLENGE", "APPROVE"])
time_filter     = c2.selectbox("Período",              ["Todo", "Última hora", "Últimas 24h"])
limit           = c3.number_input("Mostrar últimos", min_value=5, max_value=50, value=10)

filtered = incidents.copy()

if decision_filter != "Todas":
    filtered = [i for i in filtered if i.get("fraud_decision", {}).get("decision") == decision_filter]

if time_filter != "Todo":
    cutoff = datetime.now() - (timedelta(hours=1) if "hora" in time_filter else timedelta(days=1))
    filtered = [
        i for i in filtered
        if datetime.fromisoformat(i.get("timestamp", "2000-01-01T00:00:00")) > cutoff
    ]

filtered = sorted(filtered, key=lambda x: x.get("timestamp", ""), reverse=True)[:limit]

if filtered:
    for inc in filtered:
        iid      = inc.get("incident_id", "N/A")
        dec      = inc.get("fraud_decision", {})
        decision = dec.get("decision",   "UNKNOWN") if isinstance(dec, dict) else "UNKNOWN"
        conf     = dec.get("confidence", 0.0)       if isinstance(dec, dict) else 0.0
        tx_id    = inc.get("transaction_id", "?")
        cu_id    = inc.get("customer_id",    "?")
        ts       = fmt_ts(inc.get("timestamp", ""))

        with st.expander(f"{badge(decision)} | {iid} | TX: {tx_id} | {ts}"):

            # Métricas resumen
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Decisión",  decision)
            m2.metric("Confianza", f"{conf:.0%}")
            m3.metric("Cliente",   cu_id)
            m4.metric("Estado",    inc.get("status", "?").upper())

            # Herramientas usadas
            tools = inc.get("tools_used", [])
            if tools:
                st.markdown("**🛠️ Herramientas utilizadas:** " + " | ".join(f"`{t}`" for t in tools))

            # Señales
            signals = dec.get("signals", []) if isinstance(dec, dict) else []
            if signals:
                st.markdown("**📡 Señales detectadas:**")
                for s in signals:
                    st.write(f"  • {s}")

            # Políticas RAG
            cits = dec.get("citations_internal", []) if isinstance(dec, dict) else []
            if cits:
                st.markdown("**📜 Políticas RAG aplicadas:**")
                for c in cits:
                    st.code(json.dumps(c, ensure_ascii=False), language="json")

            # VirusTotal
            vt_result = dec.get("virustotal_result", "") if isinstance(dec, dict) else ""
            if vt_result:
                st.markdown("**🦠 VirusTotal:**")
                st.info(vt_result)

            # Explicación cliente
            expl_c = dec.get("explanation_customer", "") if isinstance(dec, dict) else ""
            if expl_c:
                st.markdown("**👤 Explicación para el cliente:**")
                st.success(expl_c)

            # Explicación auditoría
            expl_a = dec.get("explanation_audit", "") if isinstance(dec, dict) else ""
            if expl_a:
                st.markdown("**🔍 Auditoría:**")
                st.caption(expl_a)

            # HITL resolución si existe
            hitl_res = inc.get("hitl_resolution")
            if hitl_res:
                st.markdown("**👤 Resolución HITL:**")
                st.write(f"  Resolución : **{hitl_res.get('resolution')}**")
                st.write(f"  Analista   : {hitl_res.get('analyst_id')}")
                st.write(f"  Notas      : {hitl_res.get('analyst_notes')}")

            # Tabs por agente
            st.markdown("**🔬 Detalle por agente:**")
            tabs = st.tabs(["📊 Context", "🧠 Behavioral", "📜 RAG", "🌐 Threat+VT", "⚔️ Debate", "🎯 Decision", "📝 Explain", "📧 Email"])
            keys = ["context_analysis", "behavioral_analysis", "rag_policy_result",
                    "threat_intel_result", "debate_result", "decision_result",
                    "explainability_result", "notification_sent"]
            for tab, key in zip(tabs, keys):
                with tab:
                    content = inc.get(key, "Sin datos")
                    st.text(content if content else "Sin datos")

            # JSON completo
            if st.button("📋 Ver JSON completo", key=f"json_{iid}"):
                st.json({k: v for k, v in inc.items() if k != "full_conversation"})
else:
    st.info("📭 No hay incidentes con los filtros seleccionados.")

# ── Auto-refresh ──────────────────────────────────────────────────────────────
if st.session_state.auto_refresh and online:
    import time
    time.sleep(30)
    st.rerun()

st.divider()
st.caption(
    "🛡️ Fraud Detection Dashboard v2.0 | "
    "RAG(DataFrameLoader+Chroma) + VirusTotal + TavilySearch + Debate Agents + HITL + Gmail"
)