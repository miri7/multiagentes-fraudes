"""
ingest_policies.py
──────────────────────────────────────────────────────────────
PASO 0 — Ejecutar UNA SOLA VEZ antes de iniciar el sistema.

Qué hace:
  1. Toma df_transactions y df_behavior (las tablas del ejercicio)
  2. Las une con merge por customer_id
  3. DataFrameLoader convierte cada fila en un Document vectorial
  4. Los indexa en ChromaDB (./chroma_fraud_db)

Ejecución:
  python ingest_policies.py
"""

from rag_system import ingest_all, get_retriever_info

if __name__ == "__main__":
    print("=" * 55)
    print("  INGESTA RAG — SISTEMA ANTIFRAUDE")
    print("=" * 55)
    print("  Fuentes:")
    print("    - TRANSACTIONS      (T-1001, T-1002)")
    print("    - CUSTOMER_BEHAVIOR (CU-001, CU-002)")
    print("    - FRAUD_POLICIES    (FP-01 a FP-05) → en prompt")
    print("=" * 55 + "\n")

    vectorstore = ingest_all()

    info = get_retriever_info()
    print(f"\n✅ Ingesta completada.")
    print(f"   Retriever : {info['tipo']}")
    print(f"   Docs/query: {info['documentos']}")
    print(f"\n🚀 Ahora ejecuta en orden:")
    print("   Terminal 1: python webhook_server.py")
    print("   Terminal 2: streamlit run dashboard.py")
    print()
