🛡️ Sistema Antifraude Multiagente

Sistema de detección de fraude en tiempo real que combina RAG, VirusTotal, TavilySearch y Gmail en un pipeline de agentes orquestados con LangChain y LangGraph.


📋 Descripción

Las instituciones financieras enfrentan el reto de detectar fraudes en transacciones con señales ambiguas: horarios no habituales, dispositivos desconocidos o montos atípicos. Este sistema analiza cada transacción en tiempo real y emite una de cuatro decisiones:

DecisiónDescripción🟢 APPROVETransacción legítima dentro de parámetros normales🟠 CHALLENGERequiere validación adicional del titular🔴 BLOCKBloqueada por sospecha alta de fraude👤 ESCALATE_TO_HUMANRevisión humana obligatoria (confianza < 60%)


🏗️ Arquitectura

Transacción entrante
        │
        ▼
┌─────────────────────────────────────────────┐
│           PIPELINE SECUENCIAL               │
│                                             │
│  [1] analyze_transaction                   │
│      → Señales internas (monto, horario,   │
│        país, dispositivo)                  │
│                                             │
│  [2] rag_policy_checker                    │
│      → RAG: TRANSACTIONS + CUSTOMER_       │
│        BEHAVIOR vectorizados con           │
│        DataFrameLoader → Chroma            │
│        cruzados con FRAUD_POLICIES         │
│                                             │
│  [3] TavilySearch + VirusTotal             │
│      → Inteligencia externa gobernada      │
│        sobre merchant e IOCs               │
│                                             │
│  [4] LLM Decision                          │
│      → Decisión final + JSON estructurado  │
│        con confidence, signals, citations  │
│                                             │
│  [5] Gmail                                 │
│      → Reporte completo al equipo          │
└─────────────────────────────────────────────┘
        │
        ▼
  HITL Queue (si ESCALATE_TO_HUMAN)
  Dashboard Streamlit


🗂️ Estructura del Proyecto

fraud_detection/
│
├── config.py            # Variables de entorno y configuración global
├── rag_system.py        # DataFrameLoader → Chroma + chain RAG
├── tools.py             # Herramientas: analyze_transaction, rag_policy_checker,
│                        #               virustotal_checker, TavilySearch, Gmail
├── agents.py            # Definición de agentes LangGraph
├── supervisor.py        # Pipeline secuencial orquestado
├── webhook_server.py    # API FastAPI (backend)
├── dashboard.py         # Dashboard Streamlit (frontend)
├── ingest_policies.py   # Script de ingesta inicial en ChromaDB
├── test_rag.py          # Pruebas del sistema RAG
├── check_env.py         # Verificación de variables de entorno
└── .env.example         # Plantilla de variables de entorno


🔧 Tecnologías

CapaTecnologíaLLMOpenAI gpt-4o-miniEmbeddingsOpenAI text-embedding-3-largeVectorstoreChromaDB via langchain-chromaCarga de datosDataFrameLoader (LangChain Community)OrquestaciónLangChain + LangGraphThreat IntelVirusTotal API + TavilySearchNotificacionesGmail API (OAuth2)BackendFastAPI + UvicornFrontendStreamlit

📊 Datos del Sistema

TRANSACTIONS

transaction_idcustomer_idamountcurrencycountrychanneldevice_idtimestampmerchant_idT-1001CU-0011800.00PENPEWebD-012025-12-17T03:15:00M-001T-1002CU-0029500.00PENPEmovilD-022025-12-17T23:44:00M-002

CUSTOMER_BEHAVIOR

customer_idusual_amount_avgusual_hoursusual_countriesusual_devicesCU-001500.0008-20PED-01CU-0021200.0009-22PED-02

FRAUD_POLICIES

policy_idregladecisiónFP-01Monto > 3x promedio Y horario fuera de rangoCHALLENGEFP-02País inusual Y dispositivo nuevoESCALATE_TO_HUMANFP-03Monto > 5x promedio Y alerta externa en merchantBLOCKFP-04Todo dentro de parámetros normalesAPPROVEFP-05Señales contradictorias o confianza < 60%ESCALATE_TO_HUMAN


⚙️ Instalación

1. Clonar el repositorio

bashgit clone https://github.com/tu-usuario/fraud-detection-multiagente.git
cd fraud-detection-multiagente

2. Instalar dependencias

bashpip install langchain langchain-openai langchain-community langchain-tavily
pip install langchain-chroma langgraph langgraph-supervisor
pip install vt-py fastapi uvicorn streamlit
pip install pandas python-dotenv

3. Configurar variables de entorno

bashcp .env.example .env

Edita .env con tus credenciales:

env# Obligatorias
OPENAI_API_KEY=sk-proj-XXXXXXXXXXXXXXXX
TAVILY_API_KEY=tvly-dev-XXXXXXXXXXXXXXXX
VIRUSTOTAL_API_KEY=XXXXXXXXXXXXXXXXXXXXXXXX

# Gmail (opcional)
GOOGLE_APPLICATION_CREDENTIALS=C:\ruta\credentials.json
GMAIL_TOKEN=C:\ruta\token.json
SOC_EMAIL_RECIPIENT=fraud-team@empresa.com
SOC_EMAIL_SENDER=fraud-team@empresa.com

# ChromaDB
CHROMA_DB_PATH=./chroma_fraud_db


Importante: el archivo debe llamarse .env, no .env.example.
No uses comillas ni espacios alrededor del =.



4. Verificar configuración

bashpython check_env.py


🚀 Ejecución

Paso 0 — Ingestar datos en ChromaDB (solo la primera vez)

bashpython ingest_policies.py

Vectoriza TRANSACTIONS + CUSTOMER_BEHAVIOR con DataFrameLoader y los indexa en Chroma.

Paso 1 — Verificar el RAG (opcional pero recomendado)

bashpython test_rag.py

Prueba los casos T-1001 y T-1002 y verifica que el RAG devuelve las políticas correctas.

Paso 2 — Iniciar el backend

bash# Terminal 1
python webhook_server.py

Paso 3 — Iniciar el dashboard

bash# Terminal 2
streamlit run dashboard.py

Abre http://localhost:8501 en el navegador.


🌐 Endpoints API

MétodoEndpointDescripciónPOST/webhook/transactionAnaliza una transacciónGET/incidentsLista todos los incidentesGET/hitl/queueCola de revisión humana pendientePOST/hitl/resolve/{id}Resuelve un caso HITLGET/healthEstado del sistema y APIsGET/docsDocumentación Swagger

Ejemplo de petición

bashcurl -X POST http://localhost:8000/webhook/transaction \
  -H "Content-Type: application/json" \
  -d '{
    "transaction_id":   "T-1002",
    "customer_id":      "CU-002",
    "amount":           9500.00,
    "currency":         "PEN",
    "country":          "PE",
    "channel":          "movil",
    "device_id":        "D-02",
    "timestamp":        "2025-12-17T23:44:00",
    "merchant_id":      "M-002",
    "usual_amount_avg": 1200.00,
    "usual_hours":      "09-22",
    "usual_countries":  "PE",
    "usual_devices":    "D-02",
    "email_recipient":  "tu@email.com"
  }'

Ejemplo de respuesta

json{
  "status":      "success",
  "incident_id": "FRAUD-20251217234400-abc123",
  "decision":    "BLOCK",
  "confidence":  0.87,
  "hitl":        false,
  "tools_used":  ["RAG-ChromaDB", "TavilySearch", "VirusTotal API", "Gmail API"],
  "result": {
    "fraud_decision": {
      "decision":    "BLOCK",
      "confidence":  0.87,
      "signals":     ["Monto 7.9x promedio", "Horario fuera de rango", "Alerta externa merchant"],
      "citations_internal": [{"policy_id": "FP-03", "version": "2025.1"}],
      "citations_external": [{"url": "https://...", "summary": "Alerta fraude merchant"}],
      "virustotal_result":  "CHALLENGE - 2/70 detecciones",
      "explanation_customer": "Su transacción fue bloqueada por presentar patrones inusuales.",
      "explanation_audit":    "Se aplicó FP-03: monto 7.9x promedio + alerta externa. VirusTotal: 2/70."
    }
  }
}


🧪 Casos de Prueba

CasoMontoHorarioEsperadoPolíticaT-1001 (CU-001)1800 PEN (3.6x)03:15h ❌CHALLENGEFP-01T-1002 (CU-002)9500 PEN (7.9x)23:44h ❌BLOCKFP-03Manual APPROVE400 PEN (0.8x)10:00h ✅APPROVEFP-04Manual HITLSeñales mixtasLímiteESCALATEFP-05


📈 Formato de Respuesta del Sistema

json{
  "decision":    "CHALLENGE",
  "confidence":  0.65,
  "signals":     ["Monto fuera de rango", "Horario inusual", "Alerta externa"],
  "citations_internal": [
    {"policy_id": "FP-01", "chunk_id": "1", "version": "2025.1"}
  ],
  "citations_external": [
    {"url": "https://referencia.com", "summary": "Alerta fraude reciente en merchant"}
  ],
  "virustotal_result":   "APPROVE - 0/70 detecciones",
  "explanation_customer": "Su transacción requiere validación adicional por monto y horario inusual.",
  "explanation_audit":    "Se aplicó FP-01. Ruta: analyze_transaction → rag_policy_checker → Tavily → VirusTotal → LLM Decision."
}


🔒 Configuración de Gmail (opcional)


Ir a Google Cloud Console
Crear un proyecto y habilitar la Gmail API
Crear credenciales OAuth 2.0 → Descargar credentials.json
En la primera ejecución se abrirá el navegador para autenticarse
Se generará automáticamente el archivo token.json
Configurar ambas rutas en el .env# multiagentes-fraudes
