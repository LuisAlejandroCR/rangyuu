<!-- README.md: portada del repo. Qué es esto, en qué estado está y en qué orden leer.
     El análisis vive en docs/ring-track.md; el checklist accionable en docs/plan.md;
     el qué-se-hizo/qué-no-se-verificó en docs/memoria.md. -->

# rangyuu

Repo de trabajo para **Build, Ship, Shape: Amazon Developer Hackathon** (2026), **pista Ring**.

El repositorio de trabajo es privado mientras se desarrolla. La entrega final tendrá que ser pública,
con licencia open source, instrucciones reproducibles y una demostración funcional.

## Estado — 2026-09-15

**El flujo mínimo ya corre sobre fixture, sin credenciales.** Rangyuu es una **capa de contexto
espacial para agentes y dispositivos autónomos**: Ring aporta percepción desde la infraestructura, el
iPhone puede representar la cámara a bordo y un rover digital consume decisiones `PROCEED`, `HOLD` o
`UNKNOWN` con razón y evidencia. Nada se ha probado todavía contra la API real de Ring. El alcance y
las puertas técnicas están en `docs/plan.md`; la evidencia repetible, en `docs/verificacion.md`.

## Fechas

| Cuándo | Qué |
|---|---|
| **2026-10-23, 12:00 PM PT** | Cierre de submission |
| 2026-11-09 → 11-20 | Judging |
| ~2026-12-03 | Ganadores |

## Orden de lectura

1. `AGENTS.md` — cómo se trabaja y cómo se documenta aquí.
2. `docs/plan.md` — qué está abierto y qué está cerrado hoy.
3. `docs/perception.md` — el eje: qué se puede sensar con una cámara fija, qué no, y qué pasa cuando falla.
4. `docs/architecture.md` — dónde corre cada cosa: inferencia local, y la nube solo donde no hay prisa.
5. `docs/ring-track.md` — la API de Ring, el Playground y las ideas con su riesgo.
6. `docs/setup-dev.md` — cómo correr el núcleo y cómo entregar las credenciales de Ring.
7. `docs/verificacion.md` — qué está comprobado, con qué comando, y qué sigue pendiente.
8. `docs/memoria.md` — qué se hizo y qué quedó sin verificar, por sesión.
9. `docs/video.md` y `docs/test-rig.md` — producción del video y montaje de pruebas sin hardware.

## La pista, en tres líneas

Se construye contra las **Ring APIs**; **no hace falta un dispositivo físico** porque el
**Developer Playground** entrega token corto y simula eventos de Package, Vehicle y Motion con
WebRTC/WHEP. Categorías prioritarias: access control, business systems, IoT home automation,
accessibility, caretaking. Encima de la pista se puede apilar **un** mini challenge
(Open Source **o** AWS Builder).

## Producto en una frase

**Rangyuu convierte observaciones de cámaras Ring en un mapa espacial con ocupación, confianza y
caducidad, para que cualquier dispositivo pueda consultar si una trayectoria es transitable.**

El producto es general; el rover digital es solamente el consumidor visible de la demostración. El
iPhone, si se usa, representa el sensor a bordo del rover. Los videos grabados son fixtures de prueba,
no sustituyen la integración real con Ring.

## Código disponible

```sh
python -m pytest     # suite completa del núcleo
python -m rangyuu    # demo sobre fixture: PROCEED → HOLD → UNKNOWN por caducidad
```

| Módulo | Qué hace |
|---|---|
| `rangyuu/geometry.py` | Homografía planar: lleva píxeles al plano del suelo en metros. |
| `rangyuu/occupancy.py` | Rejilla métrica con confianza, `observed_at` y caducidad por celda. |
| `rangyuu/policy.py` | `can_traverse()` y el `Verdict` con razón y evidencia; solo `PROCEED` autoriza. |
| `rangyuu/ring.py` | Firma HMAC-SHA256 del webhook y conversión de evento Ring a `Observation`. |
| `rangyuu/pipeline.py` | `SpatialContext`: une rejilla, homografía e ingesta de eventos. |
| `rangyuu/__main__.py` | La demo que reproduce `fixtures/ring/package_delivery.json`. |
