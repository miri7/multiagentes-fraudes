"""
test_rag.py
──────────────────────────────────────────────────────────────
Prueba el RAG antes de lanzar el sistema completo.

Ejecución:
  python test_rag.py

Qué verifica:
  1. Ingesta correcta de los DataFrames en ChromaDB
  2. Recuperación de fragmentos relevantes
  3. Cruce con FRAUD_POLICIES y decisión correcta

Resultados esperados:
  T-1001 → CHALLENGE (monto 3.6x, horario 03:15h fuera de 08-20h)
  T-1002 → BLOCK     (monto 7.9x, horario 23:44h fuera de 09-22h)
"""

from rag_system import ingest_all, query_rag, get_retriever_info

print("=" * 60)
print("  TEST RAG — SISTEMA ANTIFRAUDE")
print("=" * 60)

# PASO 1: Ingesta
print("\n[PASO 1] Ingesta de DataFrames en ChromaDB...")
ingest_all()

# PASO 2: Retriever info
print("\n[PASO 2] Configuración del retriever:")
info = get_retriever_info()
for k, v in info.items():
    print(f"  {k}: {v}")

# PASO 3: Consultas de prueba
consultas = [
    (
        "T-1001 CHALLENGE esperado",
        "Transacción T-1001 del cliente CU-001: monto 1800 PEN a las 03:15h. "
        "El cliente tiene promedio habitual de 500 PEN y opera entre 08-20h. "
        "¿Qué políticas aplican y cuál es la decisión?"
    ),
    (
        "T-1002 BLOCK esperado",
        "Transacción T-1002 del cliente CU-002: monto 9500 PEN a las 23:44h. "
        "El cliente tiene promedio habitual de 1200 PEN y opera entre 09-22h. "
        "El monto es 7.9x el promedio. ¿Qué políticas aplican?"
    ),
    (
        "Comportamiento CU-001",
        "¿Cuál es el perfil de comportamiento habitual del cliente CU-001?"
    ),
]

for nombre, consulta in consultas:
    print(f"\n{'='*60}")
    print(f"  CASO: {nombre}")
    print(f"  Query: {consulta[:80]}...")
    print("=" * 60)

    respuesta, fragmentos = query_rag(consulta)

    print("\n📄 Fragmentos recuperados del vectorstore:")
    if fragmentos:
        for f in fragmentos:
            print(f"  [{f['transaction_id']} | {f['customer_id']}]")
            print(f"  {f['contenido'][:200]}...")
    else:
        print("  ⚠️  Ninguno recuperado")

    print("\n🤖 Respuesta RAG:")
    print(respuesta)

print(f"\n{'='*60}")
print("  ✅ Test completado")
print(f"{'='*60}\n")
