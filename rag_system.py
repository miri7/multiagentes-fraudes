"""
rag_system.py
─────────────────────────────────────────────────────────────────────────────
Flujo:
  1. Define los DataFrames (TRANSACTIONS y CUSTOMER_BEHAVIOR del ejercicio)
  2. Los une con merge por customer_id
  3. DataFrameLoader los vectoriza directamente en Chroma
  4. El RAG consulta esos vectores y cruza con FRAUD_POLICIES en el prompt
─────────────────────────────────────────────────────────────────────────────
"""

import os
import pandas as pd
from langchain_chroma import Chroma
from langchain_community.document_loaders import DataFrameLoader
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser
from config import config

# ══════════════════════════════════════════════════════════════════════════════
# TABLAS DEL EJERCICIO
# ══════════════════════════════════════════════════════════════════════════════

df_transactions = pd.DataFrame([
    {
        "transaction_id": "T-1001",
        "customer_id":    "CU-001",
        "amount":         1800.00,
        "currency":       "PEN",
        "country":        "PE",
        "channel":        "Web",
        "device_id":      "D-01",
        "timestamp":      "2025-12-17T03:15:00",
        "merchant_id":    "M-001"
    },
    {
        "transaction_id": "T-1002",
        "customer_id":    "CU-002",
        "amount":         9500.00,
        "currency":       "PEN",
        "country":        "PE",
        "channel":        "movil",
        "device_id":      "D-02",
        "timestamp":      "2025-12-17T23:44:00",
        "merchant_id":    "M-002"
    },
])

df_behavior = pd.DataFrame([
    {
        "customer_id":      "CU-001",
        "usual_amount_avg": 500.00,
        "usual_hours":      "08-20",
        "usual_countries":  "PE",
        "usual_devices":    "D-01"
    },
    {
        "customer_id":      "CU-002",
        "usual_amount_avg": 1200.00,
        "usual_hours":      "09-22",
        "usual_countries":  "PE",
        "usual_devices":    "D-02"
    },
])

# ══════════════════════════════════════════════════════════════════════════════
# POLÍTICAS (van en el prompt del RAG, no en Chroma)
# ══════════════════════════════════════════════════════════════════════════════

FRAUD_POLICIES = """
FP-01 v2025.1: Monto > 3x promedio habitual Y horario fuera de rango → CHALLENGE
FP-02 v2025.1: Transacción internacional Y dispositivo nuevo no registrado → ESCALATE_TO_HUMAN
FP-03 v2025.1: Monto > 5x promedio habitual Y alerta externa en merchant → BLOCK
FP-04 v2025.1: Monto, horario, país y dispositivo dentro de parámetros normales → APPROVE
FP-05 v2025.1: Señales contradictorias o confianza < 60% → ESCALATE_TO_HUMAN
"""


# ══════════════════════════════════════════════════════════════════════════════
# INGESTA: DataFrame → DataFrameLoader → Chroma
# ══════════════════════════════════════════════════════════════════════════════

def ingest_all(persist_directory: str = None) -> Chroma:
    """
    1. Une TRANSACTIONS + CUSTOMER_BEHAVIOR por customer_id (merge)
    2. Crea columna 'text' con resumen enriquecido de cada fila
    3. DataFrameLoader convierte cada fila en Document automáticamente
    4. Indexa en Chroma
    """
    persist_dir = persist_directory or config.CHROMA_DB_PATH

    # 1. Join de las dos tablas
    df = df_transactions.merge(df_behavior, on="customer_id", how="left")

    # 2. Columna de texto que se vectoriza
    df["text"] = df.apply(lambda r: (
        f"Transacción {r['transaction_id']} del cliente {r['customer_id']}: "
        f"monto {r['amount']} {r['currency']} "
        f"({round(r['amount'] / r['usual_amount_avg'], 2)}x el promedio habitual de {r['usual_amount_avg']} {r['currency']}), "
        f"fecha y hora {r['timestamp']} (horario habitual del cliente: {r['usual_hours']}h), "
        f"país {r['country']} (países habituales: {r['usual_countries']}), "
        f"dispositivo {r['device_id']} (dispositivos habituales: {r['usual_devices']}), "
        f"canal {r['channel']}, merchant {r['merchant_id']}."
    ), axis=1)

    # 3. DataFrameLoader → page_content = 'text', metadata = resto de columnas
    loader = DataFrameLoader(df, page_content_column="text")
    docs   = loader.load()

    print(f"Se cargaron {len(docs)} documentos desde el DataFrame.")

    # 4. Vectorizar en Chroma
    vectorstore = Chroma.from_documents(
        docs,
        embedding=OpenAIEmbeddings(
            model=config.EMBEDDING_MODEL,
            api_key=config.OPENAI_API_KEY
        ),
        persist_directory=persist_dir
    )

    print(f"Se crearon {len(docs)} chunks de texto en '{persist_dir}'.")
    return vectorstore


def ingest_policies(persist_directory: str = None) -> Chroma:
    return ingest_all(persist_directory)


# ══════════════════════════════════════════════════════════════════════════════
# RAG CHAIN
# ══════════════════════════════════════════════════════════════════════════════

def initialize_rag_system():
    """
    Carga el vectorstore y construye el chain RAG con retriever MMR simple.
    Sin MultiQueryRetriever ni EnsembleRetriever (no disponibles en LangChain 1.x).
    """
    persist_dir = config.CHROMA_DB_PATH

    if not os.path.exists(persist_dir) or not os.listdir(persist_dir):
        print("Base vectorial no encontrada. Ejecutando ingesta automática...")
        ingest_all(persist_dir)

    vectorstore = Chroma(
        embedding_function=OpenAIEmbeddings(
            model=config.EMBEDDING_MODEL,
            api_key=config.OPENAI_API_KEY
        ),
        persist_directory=persist_dir
    )

    llm = ChatOpenAI(
        model=config.GENERATION_MODEL,
        temperature=0,
        api_key=config.OPENAI_API_KEY
    )

    # Retriever MMR directo (sin MultiQuery ni Ensemble)
    retriever = vectorstore.as_retriever(
        search_type="mmr",
        search_kwargs={
            "k":           config.SEARCH_K,
            "lambda_mult": config.MMR_DIVERSITY_LAMBDA,
            "fetch_k":     config.MMR_FETCH_K
        }
    )

    # Prompt: fragmentos del vectorstore + políticas fijas
    rag_prompt = PromptTemplate.from_template(
        """Eres el agente RAG de un sistema antifraude bancario.

POLÍTICAS INTERNAS DE FRAUDE:
{policies}

DATOS RECUPERADOS DE LA BASE VECTORIAL (transacciones + comportamiento del cliente):
{context}

CONSULTA:
{question}

Con base en los datos recuperados y las políticas internas responde:
- Datos de transacción encontrados: [transaction_id, customer_id, monto, ratio, horario, país, dispositivo]
- Políticas que aplican: [FP-XX: regla → decisión]
- Justificación: [cómo los datos activan cada política]
- Decisión RAG: [APPROVE / CHALLENGE / BLOCK / ESCALATE_TO_HUMAN]
"""
    )

    def format_docs(docs):
        return "\n\n".join(
            f"[TX:{doc.metadata.get('transaction_id','?')} | Cliente:{doc.metadata.get('customer_id','?')}]\n{doc.page_content}"
            for doc in docs
        )

    rag_chain = (
        {
            "policies": lambda _: FRAUD_POLICIES,
            "context":  retriever | format_docs,
            "question": RunnablePassthrough()
        }
        | rag_prompt
        | llm
        | StrOutputParser()
    )

    return rag_chain, retriever


# ══════════════════════════════════════════════════════════════════════════════
# QUERY PÚBLICA
# ══════════════════════════════════════════════════════════════════════════════

def query_rag(question: str):
    try:
        rag_chain, retriever = initialize_rag_system()
        response = rag_chain.invoke(question)

        try:
            docs = retriever.invoke(question)
        except Exception:
            docs = []

        docs_info = []
        for i, doc in enumerate(docs[:config.SEARCH_K], 1):
            meta = doc.metadata
            docs_info.append({
                "fragmento":      i,
                "transaction_id": meta.get("transaction_id", "N/A"),
                "customer_id":    meta.get("customer_id",    "N/A"),
                "contenido":      doc.page_content[:400] + ("..." if len(doc.page_content) > 400 else "")
            })

        return response, docs_info

    except Exception as e:
        return f"Error en RAG: {str(e)}", []


def get_retriever_info() -> dict:
    return {
        "tipo":       "MMR directo (LangChain 1.x compatible)",
        "fuentes":    ["TRANSACTIONS + CUSTOMER_BEHAVIOR via DataFrameLoader", "FRAUD_POLICIES en prompt"],
        "documentos": config.SEARCH_K,
    }