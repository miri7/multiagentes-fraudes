"""
webhook_server.py
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional
import uvicorn
import uuid
import traceback
from datetime import datetime
from config import config

# Validar configuración
try:
    config.validate_required_config()
    print("✅ Configuración validada: OpenAI, Tavily, VirusTotal")
except ValueError as e:
    print(f"❌ Error de configuración: {e}")

# Importar supervisor con manejo de error explícito
try:
    from supervisor import process_fraud_transaction
    print("✅ Supervisor cargado correctamente")
except Exception as e:
    print(f"❌ Error cargando supervisor: {e}")
    print(traceback.format_exc())

app = FastAPI(
    title="Sistema Antifraude Multiagente",
    version="2.0.0"
)

class TransactionInput(BaseModel):
    transaction_id:   str
    customer_id:      str
    amount:           float
    currency:         str = "PEN"
    country:          str
    channel:          str
    device_id:        str
    timestamp:        Optional[str] = None
    merchant_id:      str
    usual_amount_avg: float
    usual_hours:      str
    usual_countries:  str
    usual_devices:    str
    email_recipient:  Optional[str] = None

class HitlResolution(BaseModel):
    resolution:    str
    analyst_notes: str
    analyst_id:    str

incidents_db: list = []
hitl_queue:   list = []


@app.post("/webhook/transaction")
async def receive_transaction(tx: TransactionInput):
    incident_id = f"FRAUD-{datetime.now().strftime('%Y%m%d%H%M%S')}-{str(uuid.uuid4())[:6]}"
    print(f"\n🚨 Transacción recibida: {incident_id} | {tx.transaction_id}")

    try:
        ts = tx.timestamp or datetime.now().isoformat()

        transaction_data = {
            "transaction": {
                "transaction_id": tx.transaction_id,
                "customer_id":    tx.customer_id,
                "amount":         tx.amount,
                "currency":       tx.currency,
                "country":        tx.country,
                "channel":        tx.channel,
                "device_id":      tx.device_id,
                "timestamp":      ts,
                "merchant_id":    tx.merchant_id
            },
            "behavior": {
                "customer_id":      tx.customer_id,
                "usual_amount_avg": tx.usual_amount_avg,
                "usual_hours":      tx.usual_hours,
                "usual_countries":  tx.usual_countries,
                "usual_devices":    tx.usual_devices
            }
        }

        processing_context = {
            "email_recipient": tx.email_recipient or config.FRAUD_EMAIL_RECIPIENT
        }

        result = process_fraud_transaction(transaction_data, incident_id, processing_context)
        incidents_db.append(result)

        decision   = result.get("fraud_decision", {})
        dec_label  = decision.get("decision",   "UNKNOWN") if isinstance(decision, dict) else "UNKNOWN"
        confidence = decision.get("confidence", 0.0)       if isinstance(decision, dict) else 0.0
        is_hitl    = dec_label == "ESCALATE_TO_HUMAN"

        if is_hitl:
            hitl_queue.append({
                "incident_id":    incident_id,
                "transaction_id": tx.transaction_id,
                "customer_id":    tx.customer_id,
                "amount":         tx.amount,
                "currency":       tx.currency,
                "confidence":     confidence,
                "signals":        decision.get("signals", []) if isinstance(decision, dict) else [],
                "timestamp":      datetime.now().isoformat(),
                "status":         "pending"
            })

        return {
            "status":      "success",
            "incident_id": incident_id,
            "decision":    dec_label,
            "confidence":  confidence,
            "hitl":        is_hitl,
            "tools_used":  result.get("tools_used", []),
            "result":      result
        }

    except Exception as e:
        error_detail = traceback.format_exc()
        print(f"❌ ERROR en {incident_id}:")
        print(error_detail)
        # Guardar el error como incidente para que aparezca en el dashboard
        error_result = {
            "incident_id":    incident_id,
            "status":         "error",
            "transaction_id": tx.transaction_id,
            "customer_id":    tx.customer_id,
            "error":          str(e),
            "error_detail":   error_detail,
            "timestamp":      datetime.now().isoformat(),
            "fraud_decision": {"decision": "ERROR", "confidence": 0.0}
        }
        incidents_db.append(error_result)
        # Retornar 200 con el error en lugar de 500 para que el servidor no se caiga
        return {
            "status":      "error",
            "incident_id": incident_id,
            "error":       str(e),
            "result":      error_result
        }


@app.get("/incidents")
async def get_incidents():
    return {
        "incidents":    incidents_db,
        "total":        len(incidents_db),
        "hitl_pending": len([h for h in hitl_queue if h["status"] == "pending"]),
        "last_updated": datetime.now().isoformat()
    }


@app.get("/hitl/queue")
async def get_hitl_queue():
    pending = [h for h in hitl_queue if h["status"] == "pending"]
    return {"queue": pending, "total": len(pending)}


@app.post("/hitl/resolve/{incident_id}")
async def resolve_hitl(incident_id: str, resolution: HitlResolution):
    for case in hitl_queue:
        if case["incident_id"] == incident_id:
            case.update({
                "status":        "resolved",
                "resolution":    resolution.resolution,
                "analyst_notes": resolution.analyst_notes,
                "analyst_id":    resolution.analyst_id,
                "resolved_at":   datetime.now().isoformat()
            })
            for inc in incidents_db:
                if inc.get("incident_id") == incident_id:
                    inc["hitl_resolution"]  = resolution.model_dump()
                    inc["hitl_resolved_at"] = datetime.now().isoformat()
            return {"status": "resolved", "incident_id": incident_id}
    raise HTTPException(status_code=404, detail=f"No encontrado: {incident_id}")


@app.get("/health")
async def health_check():
    import os
    rag_ready = os.path.exists(config.CHROMA_DB_PATH) and bool(os.listdir(config.CHROMA_DB_PATH))
    return {
        "status":    "healthy",
        "timestamp": datetime.now().isoformat(),
        "stats": {
            "total_incidents": len(incidents_db),
            "hitl_pending":    len([h for h in hitl_queue if h["status"] == "pending"]),
        },
        "api_configuration": {
            "openai":     "✅" if config.OPENAI_API_KEY     else "❌ FALTA",
            "tavily":     "✅" if config.TAVILY_API_KEY     else "❌ FALTA",
            "virustotal": "✅" if config.VIRUSTOTAL_API_KEY else "❌ FALTA",
            "gmail":      "✅" if config.GMAIL_CREDENTIALS_FILE else "⚠️ Opcional",
            "rag_chroma": "✅ Lista" if rag_ready else "⚠️ Se crea al primer uso"
        },
        "agent_pipeline": [
            "1. analysis_agent     → analyze_transaction + rag_policy_checker",
            "2. threat_agent       → TavilySearch + VirusTotal",
            "3. decision_agent     → JSON decisión final",
            "4. notification_agent → gmail_send_message"
        ]
    }


if __name__ == "__main__":
    print("\n🛡️  Sistema Antifraude Multiagente")
    print("=" * 50)
    print(f"   OpenAI    : {'✅' if config.OPENAI_API_KEY     else '❌'}")
    print(f"   Tavily    : {'✅' if config.TAVILY_API_KEY     else '❌'}")
    print(f"   VirusTotal: {'✅' if config.VIRUSTOTAL_API_KEY else '❌'}")
    print(f"   Gmail     : {'✅' if config.GMAIL_CREDENTIALS_FILE else '⚠️ Opcional'}")
    print("=" * 50)
    print(f"   http://localhost:{config.WEBHOOK_PORT}/docs")
    print(f"   http://localhost:{config.WEBHOOK_PORT}/health")
    print("=" * 50 + "\n")
    uvicorn.run(app, host="0.0.0.0", port=config.WEBHOOK_PORT)