import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # ── APIs obligatorias ──────────────────────────────────────────────────────
    OPENAI_API_KEY     = os.getenv("OPENAI_API_KEY")
    TAVILY_API_KEY     = os.getenv("TAVILY_API_KEY")
    VIRUSTOTAL_API_KEY = os.getenv("VIRUSTOTAL_API_KEY")

    # ── Gmail ──────────────────────────────────────────────────────────────────
    GMAIL_CREDENTIALS_FILE = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    GMAIL_TOKEN_FILE       = os.getenv("GMAIL_TOKEN")

    # ── Email destino ──────────────────────────────────────────────────────────
    FRAUD_EMAIL_RECIPIENT = os.getenv("SOC_EMAIL_RECIPIENT", "fraud-team@empresa.com")
    FRAUD_EMAIL_SENDER    = os.getenv("SOC_EMAIL_SENDER",    "fraud-team@empresa.com")

    # ── RAG / ChromaDB ─────────────────────────────────────────────────────────
    CHROMA_DB_PATH   = os.getenv("CHROMA_DB_PATH", "./chroma_fraud_db")
    EMBEDDING_MODEL  = "text-embedding-3-large"
    QUERY_MODEL      = "gpt-4o-mini"
    GENERATION_MODEL = "gpt-4o-mini"

    # ── Retriever ──────────────────────────────────────────────────────────────
    SEARCH_TYPE          = "mmr"
    SEARCH_K             = 3
    MMR_DIVERSITY_LAMBDA = 0.5
    MMR_FETCH_K          = 10
    ENABLE_HYBRID_SEARCH = True
    SIMILARITY_THRESHOLD = 0.5

    # ── Puertos ────────────────────────────────────────────────────────────────
    WEBHOOK_PORT   = 8000
    DASHBOARD_PORT = 8501

    # ── HITL ───────────────────────────────────────────────────────────────────
    HITL_CONFIDENCE_THRESHOLD = 0.60

 # ── Rate limit OpenAI ──────────────────────────────────────────────────────
    LLM_MAX_RETRIES = 6    # intentos máximos por llamada al LLM
    LLM_RETRY_WAIT  = 30   # segundos de espera entre reintentos

    @classmethod
    def validate_required_config(cls):
        required = [
            ("OPENAI_API_KEY",     cls.OPENAI_API_KEY),
            ("TAVILY_API_KEY",     cls.TAVILY_API_KEY),
            ("VIRUSTOTAL_API_KEY", cls.VIRUSTOTAL_API_KEY),
        ]
        missing = [k for k, v in required if not v]
        if missing:
            raise ValueError(f"Faltan variables de entorno: {', '.join(missing)}")
        return True


config = Config()
