<!-- docs/verificacion.md: qué está comprobado, con qué comando, y qué sigue sin comprobar.
     Una fila pasa a ✅ solo cuando alguien que no la escribió puede repetir la comprobación.
     No es el plan (docs/plan.md) ni la bitácora (docs/memoria.md): es la evidencia.
     Toda corrección a un dato ya documentado entra aquí, fechada. -->

# Verificación

## Comprobado

| Qué | Cómo se repite | Estado | Fecha |
|---|---|---|---|
| Suite completa del núcleo, 28 pruebas | `python -m pytest -q` → `28 passed` | ✅ | 2026-09-15 |
| Rebanada vertical B0 sobre fixture, sin credenciales | `python -m rangyuu` → cuatro veredictos con evidencia | ✅ | 2026-09-15 |
| Homografía del cuadrado unitario y sus dos fallos duros | `python -m pytest tests/test_geometry.py` | ✅ | 2026-09-15 |
| Firma HMAC-SHA256: válida acepta; cuerpo, firma o secreto alterados rechazan | `python -m pytest tests/test_ring.py` | ✅ | 2026-09-15 |
| Contrato de degradación: ninguna fila autoriza tránsito | `python -m pytest tests/test_policy.py::test_no_degradation_row_ever_authorizes` | ✅ | 2026-09-15 |
| Caducidad: una celda observada hace más de la ventana vuelve a `UNKNOWN` | `python -m pytest tests/test_occupancy.py::test_fresh_observation_is_readable_and_expires_into_unknown` | ✅ | 2026-09-15 |
| Arranque en frío es seguro: rejilla vacía responde `UNKNOWN`, no `PROCEED` | `python -m pytest tests/test_policy.py::test_cold_start_is_safe_not_permissive` | ✅ | 2026-09-15 |

## Correcciones a datos ya documentados

- **2026-09-15 — `pytest` sí está instalado.** La bitácora del 2026-09-14 dice que no lo estaba y que
  las pruebas se corrieron a mano. `python -m pytest --version` devuelve `pytest 9.1.1` en este
  entorno; la suite corre formalmente desde hoy.

## Sin comprobar — ⏳ pendiente

| Qué | Por qué no se pudo | Bloque |
|---|---|---|
| Cualquier llamada a la API real de Ring | No hay `RING_ACCESS_TOKEN` ni `client_id` en el entorno | B1, B2, B3 |
| Error métrico de la homografía en centímetros a una distancia dada | Requiere cuatro correspondencias medidas contra una escena real | B8 |
| Las seis mediciones de `docs/perception.md` §7 | Requieren sesión WHEP viva | B3, B10 |
| Sesión WHEP fuera del navegador | Nada escrito todavía; es el riesgo técnico mayor | B10 |
| Oclusión derivada automáticamente del frame | Hoy `mark_occluded` existe pero nadie la llama: la oclusión se declara, no se detecta | B8 |
