# test_app_e2e.py: the app in a real browser. It proves the memorable moment of the demo —
# the screen refusing to authorise — and skips cleanly where playwright is not installed,
# so the core suite never depends on a browser.

import threading
import time
from http.server import HTTPServer

import numpy as np
import pytest

from rangyuu.serve import build_site
from rangyuu.spatial import CellObservation
from rangyuu.webapp import make_handler

playwright_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def app():
    site = build_site()
    server = HTTPServer(("127.0.0.1", 0), make_handler(site))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield site, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with playwright_api.sync_playwright() as p:
        try:
            instance = p.chromium.launch()
        except Exception as error:                      # no browser installed in this environment
            pytest.skip(f"chromium no disponible: {error}")
        yield instance
        instance.close()


PHONE = {"width": 390, "height": 844}


@pytest.fixture(scope="module")
def page(app, browser):
    # El idioma va declarado: la interfaz sigue al navegador, así que sin `locale` estas pruebas
    # dependerían del idioma de la máquina que las corre. Acá se fija el castellano a propósito.
    page = browser.new_page(viewport=PHONE, locale="es-ES")
    page.goto(app[1], wait_until="networkidle")
    yield page
    page.close()


def state_of(page, expected=None, timeout=8000):
    """Espera a que la pantalla llegue al estado esperado, en vez de dormir un rato fijo:
    con la máquina cargada, una espera fija convierte una prueba correcta en intermitente."""
    page.click(".tabs button[data-goto='ahora']")
    if expected is None:
        page.wait_for_timeout(300)
        return page.inner_text("#verdict-state")
    page.wait_for_function("wanted => document.getElementById('verdict-state').textContent === wanted",
                           arg=expected, timeout=timeout)
    return page.inner_text("#verdict-state")


def test_a_freshly_observed_floor_authorises(page):
    assert state_of(page, expected="AVANZA") == "AVANZA"


def test_an_occupied_cell_on_the_route_shows_para(app, page):
    """The memorable moment: something lands on the route and the screen stops authorising."""
    site, _ = app
    cell = tuple(site.route[1])
    occupied = CellObservation(cell, time.time(), 0.95, False, "ring", site.runtime.device_id)
    site.runtime.state.cells[(site.runtime.device_id, cell)] = occupied
    assert state_of(page, expected="PARA") == "PARA"
    assert "ocupa" in page.inner_text("#verdict-reason")


def test_an_uncalibrated_phone_observes_but_never_writes_to_the_map(app):
    """A frame the site cannot place on the floor must not invent a cell."""
    site, _ = app
    frame = np.full((120, 160), 40, dtype=np.float32)
    site.observe_onboard(frame)
    frame[30:90, 40:120] = 220.0
    result = site.observe_onboard(frame)
    assert result["written"] == 0
    assert "no está calibrado" in result["reason"]
    # Aun sin escribir, sí dice qué ve al frente: es contexto, no silencio.
    assert result["clearance"]["state"] in {"CLEAR", "OBSTACLE", "UNCERTAIN"}


def test_the_screen_never_shows_a_state_the_core_did_not_decide(page):
    page.wait_for_timeout(300)
    assert state_of(page) in {"AVANZA", "CUIDADO", "PARA", "SIN CERTEZA"}


def test_every_screen_renders_without_console_errors(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    for screen in ("ahora", "caminata", "sistema"):
        page.click(f".tabs button[data-goto='{screen}']")
        page.wait_for_timeout(500)
        assert page.is_visible(f".screen[data-screen='{screen}']")
    assert errors == []


def test_navigation_only_exposes_the_three_product_destinations(page):
    labels = page.locator(".tabs button").all_text_contents()
    assert labels == ["Ahora", "Caminata", "Sistema"]


def test_map_details_and_evidence_live_inside_now(page):
    page.click(".tabs button[data-goto='ahora']")
    page.click("#evidence-toggle")
    page.click(".compact-details summary")
    page.wait_for_timeout(300)
    assert page.is_visible("#evidence-panel")
    assert page.is_visible("#zones")


def test_losing_the_link_to_the_site_withdraws_the_authorisation(app, page):
    """Perder el enlace es quedarse sin evidencia, y sin evidencia no se autoriza.

    Antes la pantalla dejaba el último estado en grande —un AVANZA verde— y solo cambiaba la
    razón en letra chica, así que seguía autorizando sobre un dato que ya no tenía.
    """
    page.click(".tabs button[data-goto='ahora']")
    page.wait_for_function(
        "document.getElementById('verdict-state').textContent !== 'SIN CERTEZA'", timeout=8000)
    page.evaluate("() => { window.__fetch = window.fetch;"
                  "        window.fetch = () => Promise.reject(new Error('down')); return true; }")
    try:
        page.wait_for_function(
            "document.getElementById('verdict-state').textContent === 'SIN CERTEZA'", timeout=8000)
        assert "sin enlace" in page.inner_text("#verdict-reason").lower()
        assert page.inner_text("#verdict-gate") == "no autoriza el paso"
    finally:
        page.evaluate("() => { window.fetch = window.__fetch; return true; }")
    page.wait_for_function(
        "document.getElementById('verdict-state').textContent !== 'SIN CERTEZA'", timeout=8000)


AUTHORISING = {"AVANZA", "CUIDADO"}


def test_the_screen_says_whether_it_authorises_rather_than_only_colouring_it(page):
    """El bit que importa sale del contrato (`authorizes`), no de leerle el color al estado."""
    state = state_of(page)
    gate = page.inner_text("#verdict-gate")
    assert gate == ("autoriza el paso" if state in AUTHORISING else "no autoriza el paso")


def test_the_app_loads_without_a_single_console_error(app, browser):
    """La consola se escucha desde antes de `goto`: el error de arranque no se veía de otro modo.

    `navigator.vibrate()` antes del primer gesto lo descarta el navegador y lo anota como error.
    """
    fresh = browser.new_page(viewport=PHONE, locale="es-ES")
    errors = []
    fresh.on("pageerror", lambda e: errors.append(str(e)))
    fresh.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    try:
        fresh.goto(app[1], wait_until="networkidle")
        fresh.wait_for_function("document.querySelectorAll('#zone-chips li').length > 0",
                                timeout=8000)
        assert errors == []
    finally:
        fresh.close()


def test_zone_names_are_legible_html_instead_of_svg_text_that_scales_with_the_grid(page):
    """Dentro del SVG el texto se medía en unidades del viewBox y se desbordaba de la tarjeta."""
    page.click(".tabs button[data-goto='ahora']")
    page.wait_for_function("document.querySelectorAll('#zone-chips li').length > 0", timeout=8000)
    assert page.locator("#map-now text.zone-label").count() == 0
    overflow = page.evaluate(
        "() => {const c = document.querySelector('.map-card').getBoundingClientRect();"
        "return [...document.querySelectorAll('#zone-chips li')]"
        ".some(e => e.getBoundingClientRect().right > c.right + 1);}")
    assert not overflow


def test_the_walk_screen_does_not_offer_recording(page):
    page.click(".tabs button[data-goto='caminata']")
    page.wait_for_timeout(300)
    text = page.inner_text(".screen[data-screen='caminata']").lower()
    assert "grabar" not in text and "galería" not in text
    assert "no se guarda video" in text


# --- mapa resumido en Ahora: acompaña a la decisión, no la reemplaza ---------------------

def test_home_discloses_that_the_demo_floor_is_simulated(app, page):
    """El sitio de serve.py no tiene Ring detrás: la pantalla lo dice, y lo dice porque el
    núcleo lo declara, no porque la pantalla lo suponga."""
    site, _ = app
    assert site.now()["simulated"] is True
    page.click(".tabs button[data-goto='ahora']")
    page.wait_for_selector("#feed-note", state="visible", timeout=8000)
    assert "simulado" in page.inner_text("#feed-note")


def test_home_draws_the_route_as_authorised_only_when_the_core_authorises(page):
    page.click(".tabs button[data-goto='ahora']")
    page.wait_for_function("document.getElementById('route-status').textContent !== ''", timeout=8000)
    gate = page.inner_text("#verdict-gate")
    authorizes = page.get_attribute("#map-card", "data-authorizes")
    status = page.inner_text("#route-status")
    assert authorizes == ("true" if gate == "autoriza el paso" else "false")
    assert status.startswith("Ruta autorizada" if authorizes == "true" else "Ruta no autorizada")
    assert "evidencia más vieja de la ruta" in status
    assert page.inner_text("#verdict-contract").startswith("Decisión: ")


def test_home_marks_stale_evidence_without_relying_on_colour(app, page):
    """Una celda vencida en la ruta: el núcleo retira el paso y el mapa lo muestra con una
    marca, no solo con un gris más claro."""
    site, _ = app
    cell = tuple(site.route[0])
    old = CellObservation(cell, time.time() - 10 * site.runtime.state.max_age, 0.9, True, "ring",
                          site.runtime.device_id)
    site.runtime.state.cells[(site.runtime.device_id, cell)] = old
    page.click(".tabs button[data-goto='ahora']")
    page.wait_for_selector("#map-now circle.mark", state="attached", timeout=8000)
    assert page.inner_text("#route-status").startswith("Ruta no autorizada")
    assert page.inner_text("#verdict-gate") == "no autoriza el paso"
    assert page.get_attribute("#map-card", "data-authorizes") == "false"


def test_home_keeps_the_last_map_but_says_it_is_not_current_when_the_link_drops(page):
    page.click(".tabs button[data-goto='ahora']")
    page.wait_for_function("document.getElementById('route-status').textContent !== ''", timeout=8000)
    page.evaluate("() => { window.__fetch = window.fetch;"
                  "        window.fetch = () => Promise.reject(new Error('down')); return true; }")
    try:
        page.wait_for_function("document.getElementById('map-card').hasAttribute('data-link-lost')",
                               timeout=8000)
        assert page.get_attribute("#map-card", "data-authorizes") == "false"
        assert "sin enlace" in page.inner_text("#route-status")
        assert page.inner_text("#verdict-contract").startswith("Decisión: UNKNOWN")
        assert page.locator("#map-now rect.cell").count() > 0      # el mapa no desaparece
        assert page.is_visible("#geo-card")                        # el contexto de calles sigue
    finally:
        page.evaluate("() => { window.fetch = window.__fetch; return true; }")
    page.wait_for_function("!document.getElementById('map-card').hasAttribute('data-link-lost')",
                           timeout=8000)


def test_home_says_there_is_no_street_map_instead_of_inventing_a_place(app, browser):
    """Sin ubicación verificada no hay contexto de calles: ni un mapa de relleno ni una sola
    petición a un servidor de teselas."""
    site, base = app
    assert site.now()["location"] is None
    tiles = []
    page = browser.new_page(viewport=PHONE, locale="es-ES")
    page.on("request", lambda r: tiles.append(r.url) if "openstreetmap" in r.url else None)
    page.goto(base, wait_until="networkidle")
    page.click("#geo-expand")
    page.wait_for_selector("#geo-note", state="visible", timeout=8000)
    assert "no tiene dirección para este sitio" in page.inner_text("#geo-note")
    assert page.locator("#map-card iframe, #geo-dialog iframe").count() == 0
    assert tiles == []
    page.close()


# --- alrededores: OpenStreetMap solo tras un gesto, y nunca como fuente de la ruta ---------
# El navegador de prueba nunca ve una ubicación real: `navigator.geolocation` se reemplaza por
# uno falso con coordenadas inventadas, y las teselas se responden aquí sin salir a la red.

FAKE = {"latitude": 10.123456, "longitude": 20.654321}
FAKE_GEOLOCATION = """mode => {
  window.__geoCalls = 0;
  const geo = { getCurrentPosition(ok, fail) {
    window.__geoCalls++;
    if (mode === 'grant') ok({ coords: { latitude: %(latitude)s, longitude: %(longitude)s } });
    else fail({ code: mode === 'deny' ? 1 : 2 });
  } };
  Object.defineProperty(navigator, 'geolocation', { value: geo, configurable: true });
}""" % FAKE
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c63000100000500010d0a2db40000000049454e44ae426082")


def geo_page(browser, base, mode):
    page = browser.new_page(viewport=PHONE, locale="es-ES")
    seen = {"tiles": [], "other": [], "console": []}
    page.route("https://tile.openstreetmap.org/**",
               lambda route: (seen["tiles"].append(route.request.url),
                              route.fulfill(status=200, content_type="image/png", body=PNG)))
    page.on("request", lambda r: seen["other"].append(r.url + (r.post_data or ""))
            if "openstreetmap" not in r.url else None)
    page.on("console", lambda m: seen["console"].append(m.text))
    page.add_init_script(f"({FAKE_GEOLOCATION})({mode!r})")
    page.goto(base, wait_until="networkidle")
    return page, seen


def leaked(page, seen):
    """Las coordenadas no salen de la memoria del dibujo: ni consola, ni almacenamiento, ni
    peticiones al propio servidor."""
    marks = ("10.12", "20.65")
    stored = page.evaluate("() => JSON.stringify({...localStorage}) + JSON.stringify({...sessionStorage})")
    texts = seen["console"] + seen["other"] + [stored]
    return [t for t in texts if any(m in t for m in marks)]


def test_home_never_asks_for_a_location_on_load(app, browser):
    page, _ = geo_page(browser, app[1], "grant")
    page.wait_for_timeout(2500)                                   # un refresco completo
    assert page.evaluate("window.__geoCalls") == 0
    assert page.is_hidden("#geo-map")
    page.close()


def test_a_granted_location_draws_street_context_apart_from_the_site_plan(app, browser):
    page, seen = geo_page(browser, app[1], "grant")
    verdict = page.inner_text("#verdict-state")
    page.click("#geo-device")
    page.wait_for_selector("#geo-mini-map img.geo-tile", state="attached", timeout=8000)
    assert page.evaluate("window.__geoCalls") == 1
    assert 0 < len(seen["tiles"]) <= 6
    assert all(u.startswith("https://tile.openstreetmap.org/15/") for u in seen["tiles"])
    link = page.locator("#geo-mini-attribution a")
    assert page.is_visible("#geo-mini-attribution")
    assert page.inner_text("#geo-mini-attribution").strip() == "© OpenStreetMap colaboradores"
    assert link.get_attribute("href") == "https://www.openstreetmap.org/copyright"
    assert page.inner_text("#geo-mini-label") == "Tu dispositivo · aprox., no el sitio"
    assert "no es el sitio Rangyuu" in page.inner_text("#geo-source")
    # El plano, la ruta y la decisión siguen siendo los del servidor.
    assert page.locator("#map-now rect.cell").count() > 0
    assert page.inner_text("#verdict-state") in {verdict, "AVANZA", "CUIDADO", "PARA", "SIN CERTEZA"}
    assert page.locator("#map-now .geo-tile").count() == 0
    page.wait_for_timeout(2500)
    assert leaked(page, seen) == []
    page.close()


def test_a_denied_permission_keeps_home_and_says_so(app, browser):
    page, seen = geo_page(browser, app[1], "deny")
    page.click("#geo-device")
    page.wait_for_selector("#geo-status", state="visible", timeout=8000)
    assert "Se negó el permiso" in page.inner_text("#geo-status")
    assert page.locator("#geo-mini-map img").count() == 0 and seen["tiles"] == []
    assert page.is_visible("#geo-empty")
    assert page.locator("#map-now rect.cell").count() > 0
    page.close()


def test_a_geolocation_error_keeps_home_and_says_so(app, browser):
    page, seen = geo_page(browser, app[1], "error")
    page.click("#geo-device")
    page.wait_for_selector("#geo-status", state="visible", timeout=8000)
    assert "No se pudo leer la ubicación" in page.inner_text("#geo-status")
    assert page.locator("#geo-mini-map img").count() == 0 and seen["tiles"] == []
    page.close()


def test_the_public_demo_location_is_only_used_when_chosen_and_never_asks_for_gps(app, browser):
    page, seen = geo_page(browser, app[1], "grant")
    assert page.locator("#geo-mini-map img").count() == 0          # nada antes de elegir
    page.click("#geo-demo")
    page.wait_for_selector("#geo-mini-map img.geo-tile", state="attached", timeout=8000)
    assert page.evaluate("window.__geoCalls") == 0
    assert "demostración" in page.inner_text("#geo-source")
    assert seen["tiles"]
    page.close()



# --- tarjeta de calles y diálogo: el plano manda, el mapa de calles se pide y se cierra ------

def overlaps(a, b):
    return not (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
                or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"])


def inside(inner, outer):
    return (inner["x"] >= outer["x"] - 1 and inner["y"] >= outer["y"] - 1
            and inner["x"] + inner["width"] <= outer["x"] + outer["width"] + 1
            and inner["y"] + inner["height"] <= outer["y"] + outer["height"] + 1)


@pytest.mark.parametrize("viewport", [{"width": 340, "height": 720}, PHONE, {"width": 1280, "height": 800}])
@pytest.mark.parametrize("drawn", [False, True])
def test_the_street_card_is_secondary_and_never_covers_the_plan_or_the_decision(app, browser, viewport, drawn):
    """Teléfono: decisión, plano y calles, en ese orden. Escritorio: calles bajo la decisión, a la
    izquierda del plano. En ningún caso encima del plano ni de la decisión."""
    page, _ = geo_page(browser, app[1], "grant")
    page.set_viewport_size(viewport)
    page.wait_for_selector("#map-now rect.cell", state="attached", timeout=8000)
    if drawn:
        page.click("#geo-demo")
        page.wait_for_selector("#geo-mini-map img.geo-tile", state="attached", timeout=8000)
    page.wait_for_timeout(300)
    plan = page.locator("#map-card").bounding_box()
    verdict = page.locator("#verdict").bounding_box()
    street = page.locator("#geo-card").bounding_box()
    tiles = page.locator(".geo-mini-map").bounding_box()
    grid = page.locator("#map-now").bounding_box()
    button = page.locator("#geo-expand").bounding_box()
    assert not overlaps(street, plan) and not overlaps(street, verdict)
    if viewport["width"] >= 960:
        assert street["y"] >= verdict["y"] + verdict["height"] and street["x"] + street["width"] <= plan["x"]
    else:
        assert street["y"] >= plan["y"] + plan["height"]
    assert tiles["width"] * tiles["height"] < grid["width"] * grid["height"]     # secundario
    assert button["height"] >= 44
    assert page.get_attribute("#geo-expand", "aria-label") == "Ampliar mapa de calles"
    if drawn:
        assert page.inner_text("#geo-mini-label") == "Ubicación pública de demo · no es el sitio"
    else:                               # sin elegir lugar: control para elegirlo, ningún mapa
        assert page.locator("#geo-mini-map img").count() == 0
        assert page.inner_text("#geo-mini-label") == "Mapa de calles · sin cargar"
        assert page.is_visible("#geo-empty")
    attribution = page.locator("#geo-mini-attribution").bounding_box()
    assert inside(attribution, street)
    page.close()


@pytest.mark.parametrize("viewport", [{"width": 375, "height": 812}, {"width": 1280, "height": 800}])
def test_the_bottom_bar_never_covers_the_end_of_the_page(app, browser, viewport):
    page = browser.new_page(viewport=viewport, locale="es-ES")
    page.goto(app[1], wait_until="networkidle")
    page.wait_for_selector("#map-now rect.cell", state="attached", timeout=8000)
    fixed = page.evaluate("getComputedStyle(document.getElementById('tabs')).position") == "fixed"
    if not fixed:                       # en escritorio los destinos viven en la cabecera
        assert page.locator("#tabs").bounding_box()["y"] < 100
        page.close()
        return
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(200)
    bar = page.evaluate("document.getElementById('tabs').getBoundingClientRect().top")
    last = page.evaluate("document.getElementById('geo-card').getBoundingClientRect().bottom")
    assert last <= bar
    # Llevar algo a la vista con teclado tampoco lo deja debajo de la barra.
    page.focus("#geo-device")
    box = page.locator("#geo-device").bounding_box()
    assert box["y"] + box["height"] <= bar
    attribution = page.locator("#geo-mini-attribution").bounding_box()
    assert attribution["y"] + attribution["height"] <= bar
    page.close()


def test_the_legend_shows_both_route_strokes_and_the_status_explains_which_one(app, browser):
    """La leyenda trae la ruta sólida y la discontinua; el aviso de arriba y el estado de abajo
    dicen cuál se está viendo."""
    page = browser.new_page(viewport={"width": 375, "height": 812}, locale="es-ES")
    page.goto(app[1], wait_until="networkidle")
    page.wait_for_function("document.getElementById('route-status').textContent !== ''", timeout=8000)
    solid = page.evaluate("getComputedStyle(document.querySelector('.legend .swatch.route')).borderTopStyle")
    dashed = page.evaluate("getComputedStyle(document.querySelector('.legend .swatch.route-no')).backgroundImage")
    assert solid == "solid" and dashed.startswith("repeating-linear-gradient")
    authorizes = page.get_attribute("#map-card", "data-authorizes")
    stroke = page.evaluate("getComputedStyle(document.querySelector('#map-now .route')).strokeDasharray")
    assert (stroke == "none") == (authorizes == "true")
    assert page.is_visible("#route-pill") == (authorizes == "false")
    status = page.inner_text("#route-status")
    assert status.startswith("Ruta autorizada" if authorizes == "true" else "Ruta no autorizada")
    # Cada entrada de la leyenda entera en su línea, y el estado pegado a la leyenda.
    heights = page.evaluate("[...document.querySelectorAll('.legend li')].map(li => li.getBoundingClientRect().height)")
    assert max(heights) < 24
    legend = page.locator(".legend").bounding_box()
    below = page.locator("#route-status").bounding_box()
    assert 0 <= below["y"] - (legend["y"] + legend["height"]) < 24
    page.close()


def test_the_street_dialog_opens_and_closes_by_keyboard_and_gives_focus_back(app, browser):
    page, _ = geo_page(browser, app[1], "grant")
    verdict = page.inner_text("#verdict-state")
    page.focus("#geo-expand")
    page.keyboard.press("Enter")
    page.wait_for_selector("#geo-dialog[open]", timeout=4000)
    assert page.evaluate("document.getElementById('geo-dialog').contains(document.activeElement)")
    assert page.get_attribute("#geo-dialog", "aria-labelledby") == "geo-title"
    assert page.evaluate("window.__geoCalls") == 0                 # abrir no pide ubicación
    assert page.is_visible("#geo-dialog-empty")                     # sin lugar: lo dice, sin mapa
    page.keyboard.press("Escape")
    page.wait_for_selector("#geo-dialog:not([open])", state="attached", timeout=4000)
    assert page.evaluate("document.activeElement.id") == "geo-expand"
    page.click("#geo-expand")
    page.click("#geo-close")
    page.wait_for_selector("#geo-dialog:not([open])", state="attached", timeout=4000)
    # El plano y la decisión no se tocaron.
    assert page.inner_text("#verdict-state") in {verdict, "AVANZA", "CUIDADO", "PARA", "SIN CERTEZA"}
    assert page.locator("#map-now .route").count() > 0
    page.close()


def test_attribution_shows_in_the_card_and_the_dialog_and_the_demo_is_never_the_site(app, browser):
    page, _ = geo_page(browser, app[1], "grant")
    page.click("#geo-demo")
    page.wait_for_selector("#geo-mini-map img.geo-tile", state="attached", timeout=8000)
    assert page.is_visible("#geo-mini-attribution")
    assert page.inner_text("#geo-mini-label") == "Ubicación pública de demo · no es el sitio"
    page.click("#geo-expand")
    page.wait_for_selector("#geo-map img.geo-tile", state="attached", timeout=8000)
    assert page.is_visible("#geo-attribution") and page.is_hidden("#geo-dialog-empty")
    assert "no es el sitio Rangyuu" in page.inner_text("#geo-source")
    page.close()


@pytest.mark.parametrize("width", [280, 340, 375, 1280])
def test_home_never_scrolls_sideways(app, browser, width):
    page = browser.new_page(viewport={"width": width, "height": 800}, locale="en-US")
    page.goto(app[1], wait_until="networkidle")
    page.wait_for_selector("#map-now rect.cell", state="attached", timeout=8000)
    page.evaluate("() => { window.fetch = () => Promise.reject(new Error('down')); return true; }")
    page.wait_for_function("document.getElementById('map-card').hasAttribute('data-link-lost')", timeout=8000)
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    legend = page.locator(".legend").bounding_box()
    card = page.locator("#map-card").bounding_box()
    assert legend["x"] + legend["width"] <= card["x"] + card["width"] + 1
    page.close()
