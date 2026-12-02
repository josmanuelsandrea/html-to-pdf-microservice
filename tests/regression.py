"""
Prueba de no regresión del PDF de órdenes de trabajo.

Uso (desde html-to-pdf-microservice/, con el entorno .venv que tiene las versiones de requirements.txt):
    .venv/Scripts/python tests/regression.py baseline   # guarda la referencia (HTML) con el código ACTUAL
    .venv/Scripts/python tests/regression.py check      # compara el código actual contra la referencia

- Usa el mismo camino que POST /generate-pdf/ (preprocess_payload → timestamp → logo → plantilla de main.env),
  con el timestamp fijo y la ruta del proyecto normalizada para que el resultado sea reproducible.
- La comparación es por TOKENS (etiquetas + texto con entidades decodificadas): `"` y `&#34;` se ven igual en
  el PDF, pero un `<br>` real y un `&lt;br&gt;` (texto) no. Solo cuenta lo que cambiaría lo que se ve; informa si los bytes son
  idénticos.
- Además genera el PDF de cada caso en tests/output/ (ignorado por git) para revisarlo visualmente.
"""
import html
from html.parser import HTMLParser
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import main  # noqa: E402  (mismo env de Jinja2 y helpers que usa el servicio)
from tools.data import add_print_timestamp, preprocess_payload  # noqa: E402
from tools.image_rendering_tools import image_path_for_pdf  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
BASELINE = ROOT / "tests" / "baseline"
OUTPUT = ROOT / "tests" / "output"
FIXED_TIMESTAMP = "2026-01-01 00:00:00"
ROOT_TOKEN = "<PROJECT_ROOT>"


def render_html(payload: dict) -> str:
    """Mismo flujo que generate_pdf() en main.py, pero determinista."""
    data = payload.get("Data", {}) or {}
    data = preprocess_payload(data)
    data = add_print_timestamp(data)
    data["PrintTimestamp"] = FIXED_TIMESTAMP
    data["ImagePath"] = image_path_for_pdf(base_folder=main.THIS_FOLDER)
    # Si main.py expone render_html (tras el refactor), se usa esa función para probar el código real.
    if hasattr(main, "render_html"):
        return main.render_html(data)
    return main.env.get_template("example.review.html").render(data)


def write_pdf(html_content: str, dest: Path) -> None:
    if hasattr(main, "html_to_pdf"):
        dest.write_bytes(main.html_to_pdf(html_content))
    else:
        from weasyprint import HTML as WHTML

        WHTML(string=html_content, base_url=main.THIS_FOLDER).write_pdf(str(dest))


class _Tokenizer(HTMLParser):
    """Convierte HTML en una lista de tokens: etiquetas (con atributos) y texto, con las entidades ya decodificadas.

    Así `"` y `&#34;` dentro de un texto son el MISMO token (se ven igual en el PDF), pero un `<br>` real (etiqueta)
    y un `&lt;br&gt;` (texto) son tokens DISTINTOS, porque el segundo se ve literal en el PDF.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tokens = []

    def _data(self, text):
        if self.tokens and self.tokens[-1][0] == "text":
            self.tokens[-1] = ("text", self.tokens[-1][1] + text)
        else:
            self.tokens.append(("text", text))

    def handle_starttag(self, tag, attrs):
        self.tokens.append(("start", tag, tuple(sorted((k, v or "") for k, v in attrs))))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        self.tokens.append(("end", tag))

    def handle_data(self, data):
        self._data(data)


def tokens(s: str):
    t = _Tokenizer()
    t.feed(s)
    t.close()
    return t.tokens


def normalize(s: str) -> str:
    root = main.THIS_FOLDER
    for variant in {root, root.replace("\\", "/")}:
        s = s.replace(variant, ROOT_TOKEN)
    return s


def run(mode: str) -> int:
    fixtures = sorted(FIXTURES.glob("*.json"))
    if not fixtures:
        print("No hay fixtures en tests/fixtures/")
        return 1
    BASELINE.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    failures = 0
    for fx in fixtures:
        name = fx.stem
        payload = json.loads(fx.read_text(encoding="utf-8"))
        rendered = render_html(payload)
        out_html = normalize(rendered)
        write_pdf(rendered, OUTPUT / f"{name}.pdf")
        base_file = BASELINE / f"{name}.html"
        if mode == "baseline":
            base_file.write_text(out_html, encoding="utf-8", newline="\n")
            print(f"[baseline] {name}: {len(out_html)} caracteres → {base_file.relative_to(ROOT)}")
            continue
        expected = base_file.read_text(encoding="utf-8")
        same_bytes = expected == out_html
        ta, tb = tokens(expected), tokens(out_html)
        if ta == tb:
            print(f"[OK] {name}: {'idéntico byte a byte' if same_bytes else 'misma estructura y mismo texto (solo cambia cómo se escriben las entidades)'}")
        else:
            failures += 1
            i = next((k for k in range(min(len(ta), len(tb))) if ta[k] != tb[k]), min(len(ta), len(tb)))
            print(f"[DIFERENTE] {name}: el token #{i} cambió (se vería distinto en el PDF)")
            print(f"   referencia: {ta[i] if i < len(ta) else '(fin)'}")
            print(f"   actual:     {tb[i] if i < len(tb) else '(fin)'}")
    print(f"PDFs generados en {OUTPUT.relative_to(ROOT)}/")
    return 1 if failures else 0


if __name__ == "__main__":
    # La consola de Windows usa cp1252 por defecto; forzamos UTF-8 para los acentos y flechas
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    if mode not in ("baseline", "check"):
        print(__doc__)
        sys.exit(2)
    os.chdir(ROOT)
    sys.exit(run(mode))
