#!/usr/bin/env python
from app.services import llm_service
from app.core.processor import query_processor

print("LLM Available:", llm_service.is_available())
try:
    result = query_processor.decide_and_execute("Hola quiero saber de los mejores clientes")
    print("\nResult type:", type(result))
    print("Result keys:", list(result.keys()) if isinstance(result, dict) else "Not a dict")
    if isinstance(result, dict):
        for k, v in result.items():
            if k != 'error':
                print(f"  {k}: {type(v).__name__}")
            else:
                error_str = str(v)
                print(f"  {k}: {error_str[:200] if len(error_str) > 200 else error_str}")
except Exception as e:
    print("ERROR:", e)
    import traceback
    traceback.print_exc()
