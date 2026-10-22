<!-- docs/friction-log.md: friction log de Devpost, en inglés: cada fricción con la Ring API y el
     Ring Developer Playground, con pasos, esperado contra real, severidad, rodeo y sugerencia.
     No es el paquete de entrega (docs/submission.md, que lo enlaza) ni la evidencia fechada
     (docs/verificacion.md): aquí solo lo que se reporta a Ring. -->

# Friction log — Ring API and Ring Developer Playground

Project: Rangyuu, Build, Ship, Shape: Amazon Developer Hackathon 2026, Ring track. Found while
integrating the Ring API, WHEP live view and webhooks from Python. The dated evidence behind each
row is in [`verificacion.md`](verificacion.md).

| Task | Steps | Expected vs actual | Severity | Workaround | Suggestion |
|---|---|---|---|---|---|
| Calibrate a camera from the Playground | Opened two WHEP sessions, decoded frames, compared them | Expected a live or synthetic scene; got the same canned ~40 s clip (1172 frames) in both | Important | Calibrated on our own tape-measured phone footage | Offer a Playground scene with known floor markers, or publish the clip's intrinsics |
| Keep a long test running | Pasted a Playground token into `.env.local` | Expected a session-long dev token; it expires in ~30 min | Nice-to-have | Re-pasted tokens during runs | Longer-lived sandbox token or a Playground refresh flow |
| Plan webhooks before app approval | Searched sample and docs for Playground webhook delivery | Couldn't determine whether the Playground emits webhooks | Important | Built and tested the HMAC receiver against fixtures | State in the Playground docs which events it delivers, and how |
| Refresh-token exchange | Implemented the OAuth refresh path | Exact token endpoint path not confirmed | Important | Made it configurable (`RANGYUU_TOKEN_URL`), no default | Show the token URL in the sample's `.env.example` |
