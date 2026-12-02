from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from weasyprint import HTML as WHTML
from jinja2 import Environment, FileSystemLoader, select_autoescape
from io import BytesIO
import os

# Helpers
from tools.image_rendering_tools import image_path_for_preview, image_path_for_pdf
from tools.data import preprocess_payload, sample_data, add_print_timestamp
from tools.safe_fetcher import make_safe_url_fetcher

app = FastAPI()

# Rutas base
THIS_FOLDER = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(THIS_FOLDER, "templates")
MEDIA_DIR = os.path.join(THIS_FOLDER, "media")

# Jinja
# autoescape: todo {{ valor }} se inserta como TEXTO (escapa < > & " '). Los datos vienen de lo que escriben los
# usuarios (descripción, cliente, repuestos, firma) y no deben poder inyectar HTML en el PDF.
# La única excepción intencional son los <br> de los saltos de línea, que se generan en preprocess_payload
# DESPUÉS de escapar el texto (ver tools/data.py).
env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=select_autoescape(["html", "htm", "xml"]),
)

# WeasyPrint solo puede cargar recursos de media/ (el logo) y data: (la firma). Ver tools/safe_fetcher.py
pdf_url_fetcher = make_safe_url_fetcher(MEDIA_DIR)


def render_html(template_data: dict) -> str:
    """Renderiza la plantilla de la orden de trabajo (los datos ya deben venir preprocesados)."""
    return env.get_template("example.review.html").render(template_data)


def html_to_pdf(html_content: str) -> bytes:
    """Convierte el HTML en PDF con el fetcher restringido."""
    pdf_stream = BytesIO()
    WHTML(string=html_content, base_url=THIS_FOLDER, url_fetcher=pdf_url_fetcher).write_pdf(pdf_stream)
    return pdf_stream.getvalue()


# Static para preview en navegador
app.mount("/static", StaticFiles(directory=MEDIA_DIR), name="static")


@app.get("/preview", response_class=HTMLResponse)
async def preview_html(request: Request):
    """Renderiza la plantilla como HTML para previsualizar en el navegador."""
    template = env.get_template("example.review.html")
    data = sample_data(request)  # datos de muestra con logo por HTTP
    return template.render(data)


@app.post("/preview", response_class=HTMLResponse)
async def preview_html_with_data(request: Request):
    """Permite mandar JSON con Data para ver el HTML renderizado en el navegador."""
    template = env.get_template("example.review.html")
    payload = await request.json()
    data = payload.get("Data", {}) or {}

    # normaliza campos, salto de línea, km, etc.
    data = preprocess_payload(data)

    # logo por HTTP (navegador)
    data["ImagePath"] = image_path_for_preview(request)

    # timestamp (opcional para preview también)
    data = add_print_timestamp(data)

    return template.render(data)


@app.post("/generate-pdf/")
async def generate_pdf(request: Request):
    """Genera el PDF con WeasyPrint."""
    payload = await request.json()
    template_data = payload.get("Data", {}) or {}

    # normaliza campos (saltos de línea, km con puntos, etc.)
    template_data = preprocess_payload(template_data)

    # timestamp de impresión
    template_data = add_print_timestamp(template_data)

    # logo por filesystem (más robusto para PDF)
    template_data["ImagePath"] = image_path_for_pdf(base_folder=THIS_FOLDER)

    # render HTML + PDF (con el fetcher restringido)
    html_content = render_html(template_data)
    pdf_stream = BytesIO(html_to_pdf(html_content))

    return StreamingResponse(
        pdf_stream,
        media_type="application/pdf",
        headers={"Content-Disposition": "inline; filename=generated.pdf"},
    )

# Run: uvicorn main:app --reload
