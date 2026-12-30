import re
import subprocess
from typing import Any

from platzky_google_tag_manager.plugin import GoogleTagManagerPlugin

# Stubs the browser globals the listener touches, runs the setup, the rendered inline script and
# the scenario (setup and scenario are JS source). Prints the final window.dataLayer as JSON.
HARNESS = """
globalThis.window = globalThis;
globalThis.document = new EventTarget();
const emit = (name, props) =>
  document.dispatchEvent(new CustomEvent("platzky:track", { detail: { name, props } }));
%s
%s
%s
console.log(JSON.stringify(window.dataLayer));
"""


CONFIG: dict[str, Any] = {"ID": "GTM-XXXX"}


def _head(config: dict[str, Any] = CONFIG) -> str:
    return GoogleTagManagerPlugin(config).get_head_html()


def _inline_listener() -> str:
    scripts = re.findall(r"<script>(.*?)</script>", _head(), re.DOTALL)
    (listener,) = [s for s in scripts if "platzky:track" in s]
    return listener


def _run(scenario: str, listener: str | None = None, setup: str = "") -> str:
    script = HARNESS % (setup, _inline_listener() if listener is None else listener, scenario)
    result = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, check=True, timeout=30
    )
    return result.stdout.strip()


def test_listener_precedes_gtm_loader():
    head = _head()

    assert head.index('"platzky:track"') < head.index("googletagmanager.com/gtm.js")


def test_listener_follows_consent_default_and_precedes_gtm_loader():
    head = _head({**CONFIG, "CONSENT_DEFAULT": {"ad_storage": "denied"}})

    assert (
        head.index("gtag('consent', 'default',")
        < head.index('"platzky:track"')
        < head.index("googletagmanager.com/gtm.js")
    )


def test_event_is_pushed_nested_under_platzky_after_a_reset():
    scenario = 'emit("place_open", {id: "x", type: "t"});'

    assert _run(scenario) == (
        '[{"platzky":null},{"event":"place_open","platzky":{"id":"x","type":"t"}}]'
    )


def test_each_event_is_preceded_by_its_own_reset():
    scenario = 'emit("a", {x: 1}); emit("b", {});'

    assert _run(scenario) == (
        '[{"platzky":null},{"event":"a","platzky":{"x":1}},'
        '{"platzky":null},{"event":"b","platzky":{}}]'
    )


def test_existing_data_layer_is_kept():
    setup = "window.dataLayer = [{ before: 1 }];"

    assert (
        _run('emit("a", {});', setup=setup)
        == '[{"before":1},{"platzky":null},{"event":"a","platzky":{}}]'
    )


def test_frozen_detail_passes_unchanged():
    scenario = """
const detail = Object.freeze({ name: "a", props: Object.freeze({ x: 1 }) });
document.dispatchEvent(new CustomEvent("platzky:track", { detail }));
"""

    assert _run(scenario) == '[{"platzky":null},{"event":"a","platzky":{"x":1}}]'


def test_pushed_props_are_a_copy_of_the_detail_props():
    scenario = """
const props = { x: 1 };
emit("a", props);
window.dataLayer[1].platzky.x = 2;
window.dataLayer[1].platzky.added = true;
window.dataLayer.push(props);
"""

    assert _run(scenario).endswith('{"x":1}]')


def test_harness_detects_missing_listener():
    # Pair for the cases above: without the listener nothing is pushed.
    assert _run('emit("a", {});', listener="window.dataLayer = [];") == "[]"
