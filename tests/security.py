"""
Pruebas de seguridad del servicio HTML-to-PDF (solo locales, con un archivo "secreto" FALSO creado para la prueba).

Uso (desde html-to-pdf-microservice/):
    .venv/Scripts/python tests/security.py

Cubre:
  A. HTML en la descripción y en otros campos → sale como texto (no se interpreta).
  B. Firma con comillas/HTML para escapar del atributo src → se descarta.
  C. HTML que intenta cargar/adjuntar archivos locales o hacer peticiones http → el fetcher lo bloquea.
  D. Control: el mismo HTML con el fetcher POR DEFECTO de WeasyPrint sí adjunta el archivo → demuestra que la prueba C
     detectaría una fuga real (si este control no "fuga", la prueba no estaría probando nada).
"""
import json
import sys
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import main  # noqa: E402
from tools.data import preprocess_payload  # noqa: E402
from tests.regression import tokens  # noqa: E402

OUTPUT = ROOT / "tests" / "output"
MARKER = "SECRETO-DE-PRUEBA-NO-REAL-7f3a"
results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"[{'OK' if ok else 'FALLA'}] {name}" + (f" — {detail}" if detail else ""))


def has_tag(html_content: str, tag: str) -> bool:
    return any(t[0] == "start" and t[1] == tag for t in tokens(html_content))


def render(data: dict) -> str:
    base = json.loads((ROOT / "tests" / "fixtures" / "minimo.json").read_text(encoding="utf-8"))["Data"]
    d = preprocess_payload({**base, **data})
    d["PrintTimestamp"] = "2026-01-01 00:00:00"
    d["ImagePath"] = "file:///no-existe/media/scania.png"
    return main.render_html(d)


def pdf_with(fetcher, html_content: str) -> bytes:
    from weasyprint import HTML as WHTML

    out = BytesIO()
    kwargs = {"url_fetcher": fetcher} if fetcher else {}
    WHTML(string=html_content, base_url=main.THIS_FOLDER, **kwargs).write_pdf(out)
    return out.getvalue()


def main_tests() -> int:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    secret = OUTPUT / "secreto_de_prueba.txt"
    secret.write_text(MARKER, encoding="utf-8")
    secret_url = "file:///" + str(secret).replace("\\", "/").lstrip("/")

    # A. HTML en campos de texto
    html_a = render({"Description": "<b>NEGRITA</b>\n<img src='" + secret_url + "'>", "Customer": "<i>Cliente</i>"})
    check("A1 <b> en la descripción sale como texto", "&lt;b&gt;NEGRITA&lt;/b&gt;" in html_a and not has_tag(html_a, "b"))
    check("A2 <img> en la descripción no crea una imagen", html_a.count("<img") == 1, "solo queda el <img> del logo")
    check("A3 <i> en el cliente sale como texto", "&lt;i&gt;Cliente&lt;/i&gt;" in html_a and not has_tag(html_a, "i"))
    check("A4 los saltos de línea siguen siendo <br>", has_tag(html_a, "br"))

    # B. Firma que intenta salirse del atributo src
    evil_sig = 'x" /><link rel="attachment" href="' + secret_url + '"><img src="x'
    html_b = render({"Signature": evil_sig})
    check("B1 firma maliciosa descartada", 'rel="attachment"' not in html_b and "Firma del cliente" in html_b)
    check("B2 sin etiqueta <link> inyectada", not has_tag(html_b, "link"))

    # C/D. HTML crudo que intenta adjuntar/cargar el archivo y hacer una petición http
    attack_html = (
        "<html><body><p>prueba</p>"
        f'<link rel="attachment" href="{secret_url}">'
        f'<a rel="attachment" href="{secret_url}">adjunto</a>'
        f'<img src="{secret_url}">'
        '<img src="http://127.0.0.1:9/no-existe.png">'
        "</body></html>"
    )
    leaked_default = pdf_with(None, attack_html)
    control_leaks = b"/EmbeddedFile" in leaked_default
    check("D  control: con el fetcher por defecto SÍ se adjunta el archivo (la prueba detecta fugas)", control_leaks)

    safe_pdf = main.html_to_pdf(attack_html)
    check("C1 con el fetcher seguro NO hay archivos adjuntos", b"/EmbeddedFile" not in safe_pdf)
    check("C2 el contenido del archivo secreto no aparece en el PDF", MARKER.encode() not in safe_pdf)
    (OUTPUT / "ataque_bloqueado.pdf").write_bytes(safe_pdf)

    secret.unlink(missing_ok=True)
    total, ok = len(results), sum(results)
    print(f"\n{ok}/{total} comprobaciones OK")
    return 0 if ok == total else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main_tests())
