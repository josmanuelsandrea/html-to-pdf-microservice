from datetime import datetime
from typing import Dict, Any
from zoneinfo import ZoneInfo

import base64
import binascii
import logging
import re

from markupsafe import Markup, escape

logger = logging.getLogger("html_to_pdf.data")

# Firma: base64 estándar de un PNG (así la envía la app móvil). Máximo 1 MB decodificado.
MAX_SIGNATURE_BYTES = 1 * 1024 * 1024
_BASE64_RE = re.compile(r"[A-Za-z0-9+/]+={0,2}")
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def sanitize_signature(value: Any) -> Any:
    """Devuelve la firma solo si es base64 válido de un PNG (≤ 1 MB); si no, None (el PDF sale sin firma).

    La firma se inserta dentro de un atributo (src="data:image/png;base64,..."), así que cualquier otro carácter
    (comillas, <, >) podría romper el atributo. Aunque autoescape ya lo neutraliza, se valida igual
    (defensa en profundidad) y se registra el rechazo.
    """
    if value in (None, ""):
        return value
    if not isinstance(value, str):
        logger.warning("Firma descartada: no es texto (%s)", type(value).__name__)
        return None
    s = value.strip()
    if len(s) > (MAX_SIGNATURE_BYTES * 4) // 3 + 4 or len(s) % 4 != 0 or not _BASE64_RE.fullmatch(s):
        logger.warning("Firma descartada: no es base64 válido (longitud %d)", len(s))
        return None
    try:
        raw = base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError):
        logger.warning("Firma descartada: base64 inválido")
        return None
    if len(raw) > MAX_SIGNATURE_BYTES or not raw.startswith(_PNG_MAGIC):
        logger.warning("Firma descartada: no es un PNG o supera 1 MB (%d bytes)", len(raw))
        return None
    return s

# Importa tu helper de miles
from tools.dotstring import add_dots_to_number, format_currency

def preprocess_payload(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Ajusta campos del payload:
    - Description: escapa el texto del usuario y luego reemplaza \n por <br> (único HTML permitido)
    - Formatea Kilometers con puntos de miles (si existe)
    - Formatea LaborCost, PartsCost, TotalCost como moneda
    - Formatea UnitPrice y Subtotal de cada item en SpareList
    """
    d = dict(data)  # copia superficial

    desc = d.get("Description")
    if isinstance(desc, str):
        # 1) str(desc): si llegara un Markup, escape() lo dejaría pasar sin escapar.
        # 2) escape(): < > & " ' del usuario pasan a ser texto (no pueden inyectar HTML en el PDF).
        # 3) Los saltos de línea se convierten en <br> DESPUÉS de escapar; el resultado es Markup, así que el
        #    autoescape de la plantilla no vuelve a escaparlo y los <br> siguen funcionando como antes.
        d["Description"] = escape(str(desc)).replace("\n", Markup("<br>"))

    if "Signature" in d:
        d["Signature"] = sanitize_signature(d.get("Signature"))

    kms = d.get("Kilometers")
    if kms is not None:
        try:
            kms_int = int(str(kms).replace(".", "").replace(",", ""))
            d["Kilometers"] = add_dots_to_number(kms_int)
        except Exception:
            pass

    for cost_field in ("LaborCost", "PartsCost", "TotalCost"):
        if d.get(cost_field) is not None:
            d[cost_field] = format_currency(d[cost_field])

    spare_list = d.get("SpareList")
    if isinstance(spare_list, list):
        formatted_spares = []
        for item in spare_list:
            item = dict(item)
            for price_field in ("UnitPrice", "Subtotal"):
                if item.get(price_field) is not None:
                    item[price_field] = format_currency(item[price_field])
            formatted_spares.append(item)
        d["SpareList"] = formatted_spares

    return d

def add_print_timestamp(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Agrega el timestamp de impresión (YYYY-mm-dd HH:MM:SS).
    """
    d = dict(data)
    local_tz = ZoneInfo("America/Guayaquil")
    d["PrintTimestamp"] = datetime.now(local_tz).strftime("%Y-%m-%d %H:%M:%S")
    return d

def sample_data(request) -> Dict[str, Any]:
    """
    Datos de muestra para /preview (incluye logo por HTTP).
    """
    # import local para evitar dependencias cruzadas
    from tools.image_rendering_tools import image_path_for_preview

    return {
        "WorkOrderId": 1234,
        "Date": "2025-10-02",
        "Customer": "EMAC",
        "CustomerAddress": "Av. 10 de Agosto 123 y Av. Quito",
        "CustomerPhone": "0987654321",
        "CustomerIdRuc": "0190012345001",
        "Guarantee": True,
        "Plate": "ABC-123",
        "Model": "Scania K310",
        "Chassis": "YS2K4X20001234567",
        "Kilometers": add_dots_to_number(23500),
        "Description": "Cambio de aceite y filtros.<br>Revisión de frenos.",
        "ImagePath": image_path_for_preview(request),
        "SpareList": [
            {"Code": "OIL-15W40", "Description": "Aceite 15W-40",   "Quantity": 20, "UnitPrice": "12.50",  "Subtotal": "250.00"},
            {"Code": "FLT-001",   "Description": "Filtro de aceite", "Quantity": 1,  "UnitPrice": "35.00",  "Subtotal": "35.00"},
            {"Code": "FLT-002",   "Description": "Filtro de aire",   "Quantity": 1,  "UnitPrice": "28.00",  "Subtotal": "28.00"},
        ],
        "LaborCost": "150.00",
        "PartsCost": "313.00",
        "TotalCost": "463.00",
        "PrintTimestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
