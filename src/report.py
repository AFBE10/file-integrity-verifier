#!/usr/bin/env python3
"""Exportación profesional de resultados del verificador de integridad.

Convierte el diccionario devuelto por ``verify.compute_changes()`` en:

- Un reporte JSON estructurado y reutilizable por otras herramientas.
- Un reporte HTML autocontenido, legible y listo para imprimir o adjuntar.

Solo utiliza la biblioteca estándar de Python.
"""

import html
import json
from datetime import datetime
from pathlib import Path

REPORT_VERSION = 1


def _timestamp():
    """Devuelve la marca de tiempo local en formato ISO 8601."""
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def _status(result):
    """Clasifica el resultado global de la comparación."""
    if result["added"] or result["modified"] or result["deleted"]:
        return "cambios"
    if result["unverified"] or result["scan_errors"]:
        return "incompleto"
    return "sin_cambios"


def _size(value):
    """Formatea un tamaño en bytes para el reporte HTML."""
    if value is None:
        return "desconocido"
    return f"{value} bytes"


def _size_change(old_size, new_size):
    """Describe el cambio de tamaño entre dos versiones de un archivo."""
    if old_size is None or new_size is None:
        return f"{_size(old_size)} -> {_size(new_size)}"
    if old_size == new_size:
        return f"{new_size} bytes (sin cambio)"
    return f"{old_size} -> {new_size} bytes"


def _escape(value):
    """Escapa texto para insertarlo con seguridad en HTML."""
    return html.escape(str(value), quote=True)


def _hash(value):
    """Devuelve un hash SHA-256 dentro de una etiqueta ``code``."""
    return f'<code class="hash">{_escape(value)}</code>'


def _summary(result):
    """Construye el bloque de resumen común a JSON y HTML."""
    return {
        "baseline_files": result["baseline_count"],
        "current_files": result["current_count"],
        "added": len(result["added"]),
        "modified": len(result["modified"]),
        "deleted": len(result["deleted"]),
        "unchanged": result["unchanged"],
        "unverified": len(result["unverified"]),
        "scan_errors": len(result["scan_errors"]),
    }


def build_json_report(result):
    """Construye el diccionario que se serializa como reporte JSON."""
    return {
        "report_version": REPORT_VERSION,
        "generated_at": _timestamp(),
        "status": _status(result),
        "baseline_path": result["baseline_path"],
        "root": result["root"],
        "summary": _summary(result),
        "added": result["added"],
        "modified": result["modified"],
        "deleted": result["deleted"],
        "unverified": result["unverified"],
        "scan_errors": result["scan_errors"],
    }


def _table(headers, rows):
    """Genera una tabla HTML o un mensaje de tabla vacía."""
    if not rows:
        return '<p class="empty">Sin registros.</p>'

    head = "".join(
        f'<th scope="col">{_escape(header)}</th>' for header in headers
    )
    body = "".join(
        "<tr>"
        + "".join(f"<td>{cell}</td>" for cell in row)
        + "</tr>"
        for row in rows
    )
    return (
        '<div class="table-wrap"><table>'
        f"<thead><tr>{head}</tr></thead>"
        f"<tbody>{body}</tbody>"
        "</table></div>"
    )


def _section(title, table_html):
    """Envuelve una tabla en una sección con título."""
    return f'<section><h2>{_escape(title)}</h2>{table_html}</section>'


HTML_STYLE = """
:root {
  color-scheme: light;
  --bg: #f3f6f9;
  --panel: #ffffff;
  --ink: #17212b;
  --muted: #5d6b7a;
  --line: #dbe4ed;
  --new: #1d6fd8;
  --mod: #c0392b;
  --del: #b26a00;
  --ok: #1e7e4f;
  --warn: #7b3fa0;
  --soft: #eef4fa;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  line-height: 1.5;
}
.wrapper { max-width: 1120px; margin: 0 auto; padding: 36px 20px 64px; }
.eyebrow {
  margin: 0 0 6px;
  color: var(--muted);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: .12em;
  text-transform: uppercase;
}
h1 { margin: 0 0 8px; font-size: 30px; line-height: 1.2; }
.generated { margin: 0; color: var(--muted); font-size: 14px; }
.banner {
  margin: 24px 0 0;
  padding: 16px 18px;
  border: 1px solid var(--line);
  border-left: 6px solid var(--ok);
  border-radius: 10px;
  background: var(--panel);
  font-weight: 700;
}
.banner.alert { border-left-color: var(--mod); color: #8e2419; background: #fff5f4; }
.banner.warn { border-left-color: var(--warn); color: #5b2b78; background: #faf5ff; }
.meta {
  margin: 18px 0 0;
  padding: 16px 18px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--panel);
}
.meta p { margin: 4px 0; font-size: 14px; }
.meta code { word-break: break-all; }
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 12px;
  margin-top: 20px;
}
.card {
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-top: 5px solid var(--muted);
  border-radius: 10px;
  background: var(--panel);
}
.card .label { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .06em; }
.card .value { font-size: 28px; font-weight: 750; line-height: 1.1; }
.card.new { border-top-color: var(--new); }
.card.mod { border-top-color: var(--mod); }
.card.del { border-top-color: var(--del); }
.card.ok { border-top-color: var(--ok); }
.card.warn { border-top-color: var(--warn); }
section {
  margin-top: 24px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--panel);
  overflow: hidden;
}
section h2 {
  margin: 0;
  padding: 14px 18px;
  border-bottom: 1px solid var(--line);
  background: var(--soft);
  font-size: 16px;
}
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { padding: 10px 14px; border-bottom: 1px solid #edf2f7; text-align: left; vertical-align: top; }
th { background: #fbfdff; color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .04em; white-space: nowrap; }
tr:last-child td { border-bottom: 0; }
code, .hash {
  font-family: "Cascadia Code", Consolas, "Courier New", monospace;
  font-size: 12px;
  word-break: break-all;
}
.hash { color: #243b53; }
.empty { margin: 0; padding: 16px 18px; color: var(--muted); }
.footer { margin-top: 28px; color: var(--muted); font-size: 12px; text-align: center; }
@media print {
  body { background: #fff; }
  .wrapper { max-width: none; padding: 0; }
  section { break-inside: avoid; }
}
"""


def build_html_report(result):
    """Construye un reporte HTML completo y autocontenido."""
    generated_at = _timestamp()
    status = _status(result)
    summary = _summary(result)

    if status == "cambios":
        banner_class = "alert"
        banner_text = "Se detectaron cambios respecto a la línea base."
    elif status == "incompleto":
        banner_class = "warn"
        banner_text = (
            "No se detectaron cambios de contenido, pero la verificación "
            "está incompleta."
        )
    else:
        banner_class = ""
        banner_text = "Sin cambios: el estado actual coincide con la línea base."

    cards = [
        ("Nuevos", summary["added"], "new"),
        ("Modificados", summary["modified"], "mod"),
        ("Eliminados", summary["deleted"], "del"),
        ("Sin cambios", summary["unchanged"], "ok"),
        ("No verificados", summary["unverified"], "warn"),
        ("Errores", summary["scan_errors"], "warn"),
    ]
    cards_html = "".join(
        '<div class="card {kind}"><div class="label">{label}</div>'
        '<div class="value">{value}</div></div>'.format(
            kind=kind,
            label=_escape(label),
            value=value,
        )
        for label, value, kind in cards
    )

    added_rows = [
        [
            _escape(item["path"]),
            _hash(item["sha256"]),
            _escape(_size(item.get("size"))),
        ]
        for item in result["added"]
    ]
    modified_rows = [
        [
            _escape(item["path"]),
            _hash(item["old_sha256"]),
            _hash(item["new_sha256"]),
            _escape(
                _size_change(
                    item.get("old_size"),
                    item.get("new_size"),
                )
            ),
        ]
        for item in result["modified"]
    ]
    deleted_rows = [
        [
            _escape(item["path"]),
            _hash(item["sha256"]),
            _escape(_size(item.get("size"))),
        ]
        for item in result["deleted"]
    ]
    unverified_rows = [
        [_escape(item["path"]), _escape(item["reason"])]
        for item in result["unverified"]
    ]
    error_rows = [
        [
            _escape(error.get("path", "(desconocido)")),
            _escape(error.get("reason", "error desconocido")),
        ]
        for error in result["scan_errors"]
    ]

    sections = [
        _section(
            f"Archivos nuevos ({summary['added']})",
            _table(["Archivo", "SHA-256", "Tamaño"], added_rows),
        ),
        _section(
            f"Archivos modificados ({summary['modified']})",
            _table(
                [
                    "Archivo",
                    "SHA-256 anterior",
                    "SHA-256 actual",
                    "Tamaño",
                ],
                modified_rows,
            ),
        ),
        _section(
            f"Archivos eliminados ({summary['deleted']})",
            _table(["Archivo", "SHA-256 en línea base", "Tamaño"], deleted_rows),
        ),
    ]

    if unverified_rows:
        sections.append(
            _section(
                f"Archivos no verificados ({summary['unverified']})",
                _table(["Archivo", "Motivo"], unverified_rows),
            )
        )
    if error_rows:
        sections.append(
            _section(
                f"Errores de escaneo ({summary['scan_errors']})",
                _table(["Ruta", "Motivo"], error_rows),
            )
        )

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reporte de integridad SHA-256</title>
<style>{HTML_STYLE}</style>
</head>
<body>
<div class="wrapper">
  <header>
    <p class="eyebrow">HIDS ligero · Reporte de integridad</p>
    <h1>Reporte de comparación SHA-256</h1>
    <p class="generated">Generado: {_escape(generated_at)}</p>
  </header>

  <div class="banner {banner_class}">{_escape(banner_text)}</div>

  <div class="meta">
    <p><strong>Raíz vigilada:</strong> <code>{_escape(result['root'])}</code></p>
    <p><strong>Línea base:</strong> <code>{_escape(result['baseline_path'])}</code></p>
    <p><strong>Archivos en línea base:</strong> {summary['baseline_files']}
       · <strong>Archivos actuales:</strong> {summary['current_files']}</p>
  </div>

  <div class="grid">{cards_html}</div>

  {''.join(sections)}

  <p class="footer">
    Generado por File Integrity Verifier · SHA-256 · Reporte v{REPORT_VERSION}
  </p>
</div>
</body>
</html>
"""


def _write_atomic(path, content):
    """Escribe un archivo de forma atómica para evitar reportes truncados."""
    temp_path = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path.write_text(content, encoding="utf-8")
        temp_path.replace(path)
    except OSError:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def export_report(result, output_path, fmt=None):
    """Exporta el resultado de una comparación a JSON o HTML.

    Parámetros
    ----------
    result:
        Diccionario devuelto por ``verify.compute_changes()``.
    output_path:
        Ruta del reporte. La extensión ``.json`` o ``.html``/``.htm``
        determina el formato cuando ``fmt`` no se especifica.
    fmt:
        ``"json"`` o ``"html"`` para forzar el formato.

    Devuelve la ruta absoluta del reporte generado o ``None`` si falló.
    """
    required = ("added", "modified", "deleted", "unverified", "scan_errors")
    if not isinstance(result, dict) or any(key not in result for key in required):
        print("[ERROR] El resultado de la comparación no es válido.")
        return None

    path = Path(output_path).expanduser()
    selected_format = str(fmt or "").lower().strip()

    if not selected_format:
        suffix = path.suffix.lower()
        if suffix == ".json":
            selected_format = "json"
        elif suffix in (".html", ".htm"):
            selected_format = "html"
        else:
            selected_format = "json"

    if selected_format not in ("json", "html"):
        print("[ERROR] Formato de reporte no soportado. Use 'json' o 'html'.")
        return None

    try:
        if selected_format == "json":
            content = json.dumps(
                build_json_report(result),
                indent=2,
                ensure_ascii=False,
            )
            content += "\n"
        else:
            content = build_html_report(result)

        _write_atomic(path, content)
    except (OSError, TypeError, ValueError, KeyError) as exc:
        print(f"[ERROR] No se pudo generar el reporte: {exc}")
        return None

    try:
        resolved = path.resolve()
    except OSError:
        resolved = path

    print(
        f"[OK] Reporte {selected_format.upper()} guardado en: {resolved}"
    )
    return resolved


def export_json_report(result, output_path):
    """Atajo para exportar explícitamente un reporte JSON."""
    return export_report(result, output_path, fmt="json")


def export_html_report(result, output_path):
    """Atajo para exportar explícitamente un reporte HTML."""
    return export_report(result, output_path, fmt="html")
