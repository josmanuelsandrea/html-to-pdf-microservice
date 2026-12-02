"""
url_fetcher restringido para WeasyPrint.

WeasyPrint por defecto puede leer cualquier `file://` del servidor y hacer peticiones `http(s)://`. Como el HTML se
arma con datos que escriben los usuarios, eso permitiría incluir archivos del servidor en el PDF o consultar
servicios internos. Este fetcher solo permite:
  - `data:` (la firma va como data:image/png;base64,...)
  - `file://` dentro de la carpeta de recursos permitida (media/, donde está el logo)
Todo lo demás lanza un error: WeasyPrint lo registra y omite ese recurso (el PDF se genera igual, sin él).
"""
import logging
import os
import posixpath
import ntpath
from urllib.parse import unquote, urlparse

from weasyprint import default_url_fetcher

logger = logging.getLogger("html_to_pdf.fetcher")


class BlockedResourceError(ValueError):
    """Recurso que el PDF no tiene permitido cargar."""


def file_url_to_path(url: str, windows: bool | None = None) -> str:
    """
    Convierte una URL file:// en ruta del sistema, tolerando los formatos que genera image_path_for_pdf:
      Windows: file:///C:/Users/.../media/scania.png   → C:\\Users\\...\\media\\scania.png
      Linux:   file:////services/.../media/scania.png  → /services/.../media/scania.png  (4 barras)
    """
    if windows is None:
        windows = os.name == "nt"
    parsed = urlparse(url)
    path = unquote(parsed.path)
    if parsed.netloc and parsed.netloc not in ("", "localhost"):
        # file://servidor/recurso (ruta de red): nunca se permite
        raise BlockedResourceError(f"host no permitido en file://: {parsed.netloc}")
    if windows:
        # "/C:/Users/..." → "C:/Users/..."
        path = path.lstrip("/")
        return ntpath.normpath(path)
    # Varias barras iniciales ("//services/...") → una sola
    return posixpath.normpath("/" + path.lstrip("/"))


def is_within(path: str, folder: str) -> bool:
    """True si `path` (ya resuelto) está dentro de `folder` (ya resuelto)."""
    path_c, folder_c = os.path.normcase(path), os.path.normcase(folder)
    return path_c == folder_c or path_c.startswith(folder_c.rstrip("\\/") + os.sep)


def make_safe_url_fetcher(allowed_dir: str):
    """Crea un url_fetcher que solo deja pasar data: y archivos dentro de `allowed_dir`."""
    allowed_real = os.path.realpath(allowed_dir)

    def safe_url_fetcher(url, timeout=10, ssl_context=None):
        scheme = urlparse(url).scheme.lower()
        if scheme == "data":
            return default_url_fetcher(url, timeout=timeout, ssl_context=ssl_context)
        if scheme == "file":
            # realpath resuelve "..", enlaces simbólicos, etc. antes de comparar
            path = os.path.realpath(file_url_to_path(url))
            if is_within(path, allowed_real):
                return default_url_fetcher(url, timeout=timeout, ssl_context=ssl_context)
        logger.warning("Recurso bloqueado en el PDF: %s", url[:200])
        raise BlockedResourceError(f"Recurso no permitido en el PDF: {url[:200]}")

    return safe_url_fetcher
