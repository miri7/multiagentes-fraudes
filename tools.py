"""
tools.py
─────────────────────────────────────────────────────────────────────────────
Herramientas del sistema antifraude:

  1. search_tool         → TavilySearch   (noticias y contexto de amenazas)
  2. virustotal_checker  → VirusTotal API (análisis de merchant/IP/URL)
  3. rag_policy_checker  → RAG interno    (tablas vectorizadas + políticas)
  4. analyze_transaction → señales internas de la transacción
  5. gmail_tools         → GmailToolkit   (envío de notificaciones)
─────────────────────────────────────────────────────────────────────────────
"""

import vt
from datetime import datetime
from langchain_tavily import TavilySearch
from langchain_community.agent_toolkits import GmailToolkit
from langchain_community.tools.gmail.utils import get_gmail_credentials, build_resource_service
from langchain_core.tools import tool
from config import config
from rag_system import query_rag

config.validate_required_config()

# ── 1. TavilySearch ───────────────────────────────────────────────────────────
search_tool = TavilySearch(
    max_results=3,
    api_key=config.TAVILY_API_KEY
)

# ── 2. Gmail ──────────────────────────────────────────────────────────────────
try:
    creds = get_gmail_credentials(
        token_file=config.GMAIL_TOKEN_FILE,
        client_secrets_file=config.GMAIL_CREDENTIALS_FILE,
        scopes=["https://mail.google.com/"]
    )
    gmail_toolkit = GmailToolkit(api_resource=build_resource_service(credentials=creds))
    gmail_tools   = gmail_toolkit.get_tools()
    print("✅ Gmail configurado correctamente")
except Exception as e:
    print(f"⚠️  Gmail no disponible: {e}")
    gmail_tools = []


# ── 3. VirusTotal ─────────────────────────────────────────────────────────────
@tool
def virustotal_checker(indicator: str, indicator_type: str) -> str:
    """
    Analiza indicadores de compromiso relacionados con la transacción usando VirusTotal.
    Usar para verificar el merchant (URL/dominio), IP de origen o hash sospechoso.

    Args:
        indicator:      URL del merchant, IP de origen o hash de archivo.
        indicator_type: 'url', 'ip' o 'hash'

    Returns:
        Nivel de amenaza: APPROVE / CHALLENGE / BLOCK con detalle de detecciones.
    """
    try:
        with vt.Client(config.VIRUSTOTAL_API_KEY) as client:
            if indicator_type == "url":
                url_id   = vt.url_id(indicator)
                analysis = client.get_object(f"/urls/{url_id}")
            elif indicator_type == "ip":
                analysis = client.get_object(f"/ip-addresses/{indicator}")
            elif indicator_type == "hash":
                analysis = client.get_object(f"/files/{indicator}")
            else:
                return f"Tipo no soportado: {indicator_type}. Usar 'url', 'ip' o 'hash'."

            stats      = analysis.last_analysis_stats
            malicious  = stats.get("malicious",  0)
            suspicious = stats.get("suspicious", 0)
            total      = sum(stats.values())

            if malicious > 5:
                threat_level = "BLOCK"
            elif malicious > 0 or suspicious > 3:
                threat_level = "CHALLENGE"
            else:
                threat_level = "APPROVE"

            return (
                f"VIRUSTOTAL - {indicator_type.upper()}: {indicator}\n"
                f"  Detecciones maliciosas : {malicious}/{total}\n"
                f"  Detecciones sospechosas: {suspicious}/{total}\n"
                f"  Nivel de amenaza       : {threat_level}\n"
                f"  Timestamp              : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            )

    except Exception as e:
        return f"Error VirusTotal ({indicator}): {str(e)}"


# ── 4. RAG Policy Checker ─────────────────────────────────────────────────────
@tool
def rag_policy_checker(transaction_description: str) -> str:
    """
    Consulta la base vectorial (TRANSACTIONS + CUSTOMER_BEHAVIOR vectorizados con
    DataFrameLoader) y cruza con FRAUD_POLICIES para determinar qué regla aplica.

    Args:
        transaction_description: descripción de la transacción con sus señales
                                 (monto vs promedio, horario, país, dispositivo, merchant)

    Returns:
        Políticas aplicables, fragmentos recuperados y decisión recomendada.
    """
    try:
        response, docs_info = query_rag(transaction_description)

        citations = "\n".join(
            f"  - TX:{d['transaction_id']} | Cliente:{d['customer_id']} | {d['contenido'][:100]}..."
            for d in docs_info
        )

        return (
            f"RAG INTERNO - RESULTADO:\n"
            f"{response}\n\n"
            f"FRAGMENTOS RECUPERADOS DEL VECTORSTORE:\n"
            f"{citations or '  Ninguno recuperado'}"
        )
    except Exception as e:
        return f"Error en RAG: {str(e)}"


# ── 5. Analyze Transaction ────────────────────────────────────────────────────
@tool
def analyze_transaction(
    transaction_id: str,
    customer_id: str,
    amount: float,
    currency: str,
    country: str,
    channel: str,
    device_id: str,
    timestamp: str,
    merchant_id: str,
    usual_amount_avg: float,
    usual_hours: str,
    usual_countries: str,
    usual_devices: str
) -> str:
    """
    Evalúa las señales internas de una transacción comparándolas con
    el comportamiento habitual del cliente.

    Args:
        transaction_id:   ID de la transacción (ej: T-1001)
        customer_id:      ID del cliente (ej: CU-001)
        amount:           Monto de la transacción
        currency:         Moneda (ej: PEN)
        country:          País de la transacción
        channel:          Canal usado (Web, movil, ATM)
        device_id:        Dispositivo usado
        timestamp:        Timestamp ISO de la transacción
        merchant_id:      ID del merchant
        usual_amount_avg: Promedio habitual del cliente
        usual_hours:      Rango horario habitual formato HH-HH
        usual_countries:  Países habituales separados por coma
        usual_devices:    Dispositivos habituales separados por coma

    Returns:
        Señales de riesgo detectadas y score preliminar 0-1.
    """
    signals      = []
    risk_factors = 0

    # Señal 1: Monto vs promedio
    ratio = amount / usual_amount_avg if usual_amount_avg > 0 else 0
    if ratio >= 5:
        signals.append(f"🔴 MONTO CRÍTICO: {amount} {currency} = {ratio:.1f}x promedio ({usual_amount_avg} {currency})")
        risk_factors += 3
    elif ratio >= 3:
        signals.append(f"🟠 MONTO ALTO: {amount} {currency} = {ratio:.1f}x promedio ({usual_amount_avg} {currency})")
        risk_factors += 2
    elif ratio >= 1.5:
        signals.append(f"🟡 MONTO ELEVADO: {amount} {currency} = {ratio:.1f}x promedio")
        risk_factors += 1
    else:
        signals.append(f"🟢 MONTO NORMAL: {amount} {currency} = {ratio:.1f}x promedio")

    # Señal 2: Horario
    try:
        hour = datetime.fromisoformat(timestamp).hour
        start_h, end_h = map(int, usual_hours.split("-"))
        if not (start_h <= hour <= end_h):
            signals.append(f"🔴 HORARIO FUERA DE RANGO: {hour:02d}h (habitual: {usual_hours}h)")
            risk_factors += 2
        else:
            signals.append(f"🟢 HORARIO NORMAL: {hour:02d}h dentro de {usual_hours}h")
    except Exception:
        signals.append(f"⚠️  No se pudo evaluar horario: {timestamp}")

    # Señal 3: País
    if country not in [c.strip() for c in usual_countries.split(",")]:
        signals.append(f"🔴 PAÍS INUSUAL: {country} (habituales: {usual_countries})")
        risk_factors += 2
    else:
        signals.append(f"🟢 PAÍS NORMAL: {country}")

    # Señal 4: Dispositivo
    if device_id not in [d.strip() for d in usual_devices.split(",")]:
        signals.append(f"🔴 DISPOSITIVO DESCONOCIDO: {device_id} (habituales: {usual_devices})")
        risk_factors += 2
    else:
        signals.append(f"🟢 DISPOSITIVO CONOCIDO: {device_id}")

    raw_score  = min(risk_factors / 9, 1.0)
    risk_label = "ALTO" if raw_score >= 0.75 else "MEDIO" if raw_score >= 0.40 else "BAJO"

    return (
        f"ANÁLISIS INTERNO - {transaction_id}\n"
        f"Cliente: {customer_id} | Merchant: {merchant_id} | Canal: {channel}\n\n"
        f"SEÑALES DETECTADAS:\n" +
        "\n".join(f"  {s}" for s in signals) +
        f"\n\nSCORE PRELIMINAR: {raw_score:.2f} → RIESGO {risk_label} "
        f"(factores de riesgo: {risk_factors}/9)"
    )


# ── Lista completa para importación ───────────────────────────────────────────
all_tools = [search_tool, virustotal_checker, rag_policy_checker, analyze_transaction] + gmail_tools
