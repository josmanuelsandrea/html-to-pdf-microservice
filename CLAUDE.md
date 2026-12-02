# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Setup
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Run the service
uvicorn main:app --reload
```

API docs available at `http://127.0.0.1:8000/docs` when running.

## Architecture

FastAPI microservice that renders Jinja2 HTML templates into PDFs using WeasyPrint. Designed for vehicle maintenance work orders (Scania trucks, Ecuador business context).

**Three endpoints** in `main.py`:
- `GET /preview` — renders template with sample data (from `tools/data.py`) as HTML
- `POST /preview` — renders template with provided JSON payload as HTML
- `POST /generate-pdf/` — renders template and converts to PDF via WeasyPrint

**Data flow** for every request:
1. `preprocess_payload(data)` in `tools/data.py` — formats descriptions (`\n` → `<br>`), kilometers, and costs
2. `add_print_timestamp(data)` — injects Ecuador timezone timestamp
3. `ImagePath` injected — HTTP URL for preview, `file:///` URL for PDF generation (WeasyPrint requires filesystem paths)
4. Jinja2 renders `templates/example.review.html`
5. For PDF: WeasyPrint converts HTML to bytes, returned as `StreamingResponse`

**Key modules:**
- `tools/data.py` — payload preprocessing, sample data, timezone logic (America/Guayaquil)
- `tools/dotstring.py` — number/currency formatting (European style: `$ 1.234,56`)
- `tools/image_rendering_tools.py` — returns correct image path for preview vs PDF
- `templates/example.review.html` — single Jinja2 template, A4 format with print CSS

## Template Data Contract

The template expects these variables:
- `WorkOrderId`, `Date`, `Customer`, `CustomerAddress`, `CustomerPhone`, `CustomerIdRuc`
- `Guarantee` (boolean)
- `Plate`, `Model`, `Chassis`, `Kilometers`
- `Description` (HTML-safe, newlines already converted to `<br>`)
- `SpareList` — list of `{Code, Description, Quantity, UnitPrice, Subtotal}`
- `LaborCost`, `PartsCost`, `TotalCost` (pre-formatted currency strings)
- `ImagePath` (injected automatically)
- `PrintTimestamp` (injected automatically)
