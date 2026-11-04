#!/usr/bin/env python3
"""Verificador de Integridad de Archivos (HIDS ligero).

Módulo 2: comparación del estado actual contra la línea base.

Carga ``baseline.json``, vuelve a calcular los SHA-256 del directorio objetivo
y clasifica los cambios en archivos nuevos, modificados y eliminados.

Dependencias: solo biblioteca estándar, reutilizando el escáner de
``baseline.py`` y la exportación de ``report.py``.
"""

import argparse
import json
from pathlib import Path

try:
    from baseline import resolve_target, scan_directory
    from report import export_report
except ImportError:
    # Permite ejecutar también como ``python -m src.verify``.
    from .baseline import resolve_target, scan_directory
    from .report import export_report

DEFAULT_BASELINE_NAME = "baseline.json"


def _sort_key(path):
    """Ordena rutas sin distinguir mayúsculas, pero de forma estable."""
    return (path.lower(), path)


def _format_size(size):
    """Devuelve una representación legible de un tamaño en bytes."""
    if size is None:
        return "desconocido"
    return f"{size} bytes"


def _format_size_change(old_size, new_size):
    """Describe el cambio de tamaño entre dos versiones de un archivo."""
    if old_size is None or new_size is None:
        return f"{_format_size(old_size)} -> {_format_size(new_size)}"
    if old_size == new_size:
        return f"{new_size} bytes (sin cambio)"
    return f"{old_size} -> {new_size} bytes"


def load_baseline(baseline_file=None):
    """Carga y valida la línea base.

    Devuelve ``(baseline, path)`` o ``None`` si el archivo no existe, no es
    JSON válido o no cumple el esquema esperado.
    """
    if baseline_file is None:
        path = Path.cwd() / DEFAULT_BASELINE_NAME
    else:
        path = Path(baseline_file).expanduser()

    try:
        path = path.resolve()
    except OSError as exc:
        print(f"[ERROR] No se pudo resolver la ruta de la línea base: {exc}")
        return None

    try:
        raw = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        print(f"[ERROR] No se encontró la línea base: {path}")
        print("        Genérela primero con 'python src/baseline.py'.")
        return None
    except PermissionError as exc:
        print(f"[ERROR] Permiso denegado al leer la línea base: {exc}")
        return None
    except UnicodeDecodeError as exc:
        print(f"[ERROR] La línea base no está codificada en UTF-8: {exc}")
        return None
    except OSError as exc:
        print(f"[ERROR] No se pudo leer la línea base: {exc}")
        return None

    try:
        baseline = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(
            "[ERROR] La línea base no es un JSON válido "
            f"(línea {exc.lineno}, columna {exc.colno}): {exc.msg}"
        )
        return None

    if not isinstance(baseline, dict):
        print("[ERROR] La línea base debe ser un objeto JSON.")
        return None

    if baseline.get("algorithm") != "sha256":
        print(
            "[ERROR] Algoritmo no soportado en la línea base. "
            "Se esperaba 'sha256'."
        )
        return None

    recorded_root = baseline.get("root")
    if not isinstance(recorded_root, str) or not recorded_root.strip():
        print("[ERROR] La línea base no contiene una raíz válida ('root').")
        return None

    files = baseline.get("files")
    if not isinstance(files, dict):
        print("[ERROR] La línea base no contiene un objeto 'files' válido.")
        return None

    for relative_path, metadata in files.items():
        if not isinstance(relative_path, str) or not relative_path:
            print("[ERROR] La línea base contiene una ruta de archivo inválida.")
            return None

        if (
            Path(relative_path).is_absolute()
            or relative_path.startswith(("/", "\\"))
            or ".." in Path(relative_path).parts
        ):
            print(
                "[ERROR] La línea base contiene una ruta no relativa "
                f"o insegura: {relative_path}"
            )
            return None

        if not isinstance(metadata, dict):
            print(f"[ERROR] Metadatos inválidos para '{relative_path}'.")
            return None

        digest = metadata.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            print(f"[ERROR] Hash SHA-256 inválido para '{relative_path}'.")
            return None

        if any(char not in "0123456789abcdef" for char in digest.lower()):
            print(f"[ERROR] Hash SHA-256 no hexadecimal para '{relative_path}'.")
            return None

    return baseline, path


def _find_unverified_reasons(baseline_files, current_files, scan):
    """Determina qué archivos de la línea base no pudieron comprobarse.

    Si un archivo falta porque su directorio era inaccesible o porque ahora es
    un enlace/unión, no debe clasificarse como eliminado: se marca como no
    verificado para evitar falsos positivos.
    """
    missing = set(baseline_files) - set(current_files)
    reasons = {}

    for error in scan["errors"]:
        path = error.get("path")
        if not isinstance(path, str):
            continue

        detail = error.get("reason", "error desconocido")
        if error.get("kind") == "directory":
            prefix = path.rstrip("/")
            for baseline_path in missing:
                if (
                    prefix == "."
                    or baseline_path == prefix
                    or baseline_path.startswith(prefix + "/")
                ):
                    reasons.setdefault(
                        baseline_path,
                        f"no verificado: {detail}",
                    )
        elif path in missing:
            reasons.setdefault(path, f"no verificado: {detail}")

    # Un enlace o unión puede ocultar tanto un archivo como un directorio
    # completo, por eso también se comprueban los descendientes.
    for item in scan["skipped"]:
        path = item.get("path")
        if not isinstance(path, str):
            continue

        detail = item.get("reason", "archivo omitido")
        for baseline_path in missing:
            if baseline_path == path or baseline_path.startswith(path + "/"):
                reasons.setdefault(baseline_path, f"no verificado: {detail}")

    return reasons


def print_report(result):
    """Imprime el desglose completo de los cambios detectados."""
    print()
    print("=" * 72)
    print("RESUMEN DE LA COMPARACIÓN")
    print("=" * 72)
    print(f"  Archivos en la línea base : {result['baseline_count']}")
    print(f"  Archivos actuales         : {result['current_count']}")
    print(f"  Nuevos                    : {len(result['added'])}")
    print(f"  Modificados               : {len(result['modified'])}")
    print(f"  Eliminados                : {len(result['deleted'])}")
    print(f"  Sin cambios               : {result['unchanged']}")
    if result["unverified"]:
        print(f"  No verificados            : {len(result['unverified'])}")
    if result["scan_errors"]:
        print(f"  Errores de escaneo        : {len(result['scan_errors'])}")

    print()
    print(f"ARCHIVOS NUEVOS ({len(result['added'])})")
    if not result["added"]:
        print("  (ninguno)")
    else:
        for item in result["added"]:
            print(f"  [+] {item['path']}")
            print(f"      sha256 : {item['sha256']}")
            print(f"      tamaño : {_format_size(item['size'])}")

    print()
    print(f"ARCHIVOS MODIFICADOS ({len(result['modified'])})")
    if not result["modified"]:
        print("  (ninguno)")
    else:
        for item in result["modified"]:
            print(f"  [~] {item['path']}")
            print(f"      sha256 anterior : {item['old_sha256']}")
            print(f"      sha256 actual   : {item['new_sha256']}")
            print(
                "      tamaño          : "
                f"{_format_size_change(item['old_size'], item['new_size'])}"
            )

    print()
    print(f"ARCHIVOS ELIMINADOS ({len(result['deleted'])})")
    if not result["deleted"]:
        print("  (ninguno)")
    else:
        for item in result["deleted"]:
            print(f"  [-] {item['path']}")
            print(f"      sha256 línea base : {item['sha256']}")
            print(f"      tamaño            : {_format_size(item['size'])}")

    if result["unverified"]:
        print()
        print(f"ARCHIVOS NO VERIFICADOS ({len(result['unverified'])})")
        for item in result["unverified"]:
            print(f"  [?] {item['path']}")
            print(f"      motivo : {item['reason']}")

    if result["scan_errors"]:
        print()
        print(f"ERRORES DE ESCANEO ({len(result['scan_errors'])})")
        for error in result["scan_errors"]:
            path = error.get("path", "(desconocido)")
            reason = error.get("reason", "error desconocido")
            print(f"  [!] {path}")
            print(f"      motivo : {reason}")

    print()
    changed = bool(
        result["added"] or result["modified"] or result["deleted"]
    )
    if changed:
        print("[ALERTA] Se detectaron cambios respecto a la línea base.")
    elif result["unverified"] or result["scan_errors"]:
        print(
            "[ADVERTENCIA] No se detectaron cambios de contenido, pero la "
            "verificación está incompleta."
        )
    else:
        print("[OK] Sin cambios: el estado actual coincide con la línea base.")

    if result["scan_errors"]:
        print(
            "[AVISO] Hubo errores de escaneo; algunos archivos no pudieron "
            "comprobarse."
        )


def compute_changes(
    baseline,
    baseline_path,
    target_dir=None,
    show_progress=True,
):
    """Escanea el objetivo y calcula los cambios sin imprimir el informe.

    Devuelve un diccionario con los cambios o ``None`` si el objetivo no es
    válido. El resultado incluye ``added``, ``modified``, ``deleted``,
    ``unverified``, ``unchanged`` y ``scan_errors``.
    """
    baseline_path = Path(baseline_path).expanduser()
    recorded_root = baseline["root"]
    requested_target = target_dir if target_dir is not None else recorded_root

    target = resolve_target(requested_target, quiet=not show_progress)
    if target is None:
        return None

    baseline_temp = baseline_path.with_name(baseline_path.name + ".tmp")
    scan = scan_directory(
        target,
        excluded_paths={baseline_path, baseline_temp},
        excluded_reason="línea base en verificación",
        show_progress=show_progress,
    )
    if scan is None:
        return None

    baseline_files = baseline["files"]
    current_files = scan["files"]
    baseline_paths = set(baseline_files)
    current_paths = set(current_files)
    common_paths = baseline_paths & current_paths

    added = []
    for path in sorted(current_paths - baseline_paths, key=_sort_key):
        record = current_files[path]
        added.append(
            {
                "path": path,
                "sha256": record["sha256"],
                "size": record.get("size"),
                "mtime": record.get("mtime"),
            }
        )

    modified = []
    for path in sorted(common_paths, key=_sort_key):
        old = baseline_files[path]
        new = current_files[path]
        if old["sha256"].lower() == new["sha256"].lower():
            continue

        modified.append(
            {
                "path": path,
                "old_sha256": old["sha256"],
                "new_sha256": new["sha256"],
                "old_size": old.get("size"),
                "new_size": new.get("size"),
                "old_mtime": old.get("mtime"),
                "new_mtime": new.get("mtime"),
            }
        )

    missing = baseline_paths - current_paths
    unverified_reasons = _find_unverified_reasons(
        baseline_files,
        current_files,
        scan,
    )

    deleted = []
    for path in sorted(missing - set(unverified_reasons), key=_sort_key):
        record = baseline_files[path]
        deleted.append(
            {
                "path": path,
                "sha256": record["sha256"],
                "size": record.get("size"),
                "mtime": record.get("mtime"),
            }
        )

    unverified = []
    for path in sorted(unverified_reasons, key=_sort_key):
        unverified.append(
            {
                "path": path,
                "reason": unverified_reasons[path],
            }
        )

    unchanged = len(common_paths) - len(modified)

    result = {
        "baseline_path": str(baseline_path),
        "root": str(target),
        "baseline_count": len(baseline_files),
        "current_count": len(current_files),
        "added": added,
        "modified": modified,
        "deleted": deleted,
        "unverified": unverified,
        "unchanged": unchanged,
        "scan_errors": scan["errors"],
    }

    return result


def compare_with_baseline(
    baseline,
    baseline_path,
    target_dir=None,
    show_header=True,
):
    """Compara e imprime el informe completo de cambios en consola.

    Es la interfaz utilizada por la verificación puntual. El monitoreo
    continuo reutiliza directamente ``compute_changes``.
    """
    baseline_path = Path(baseline_path).expanduser()
    recorded_root = baseline["root"]
    requested_target = target_dir if target_dir is not None else recorded_root

    target = resolve_target(requested_target)
    if target is None:
        return None

    if show_header:
        print("=== Verificación de Integridad de Archivos (HIDS) ===")
        print("Módulo 2: comparación contra la línea base SHA-256")
        print()

    print(f"[*] Línea base : {baseline_path}")
    print(f"[*] Directorio : {target}")
    print("[*] Algoritmo  : SHA-256")

    try:
        recorded_target = Path(recorded_root).expanduser().resolve()
    except OSError:
        recorded_target = None

    if recorded_target is not None and recorded_target != target:
        print(
            "[AVISO] El directorio indicado no coincide con la raíz "
            "registrada en la línea base."
        )
        print(f"        Raíz registrada: {recorded_root}")

    baseline_errors = baseline.get("errors")
    if isinstance(baseline_errors, list) and baseline_errors:
        print(
            f"[AVISO] La línea base contiene {len(baseline_errors)} "
            "error(es) de indexación; puede estar incompleta."
        )

    print()

    result = compute_changes(
        baseline,
        baseline_path,
        target,
        show_progress=True,
    )
    if result is None:
        return None

    print_report(result)
    return result


def verify_baseline(baseline_file=None, target_dir=None, report_path=None):
    """Carga la línea base, compara y, opcionalmente, exporta el reporte."""
    loaded = load_baseline(baseline_file)
    if loaded is None:
        return None

    baseline, baseline_path = loaded
    result = compare_with_baseline(baseline, baseline_path, target_dir)

    if result is not None and report_path:
        export_report(result, report_path)

    return result


def _build_parser():
    """Construye la interfaz de línea de comandos de la verificación."""
    parser = argparse.ArgumentParser(
        description=(
            "Compara un directorio contra baseline.json y opcionalmente "
            "exporta un reporte JSON o HTML."
        )
    )
    parser.add_argument(
        "-b",
        "--baseline",
        default=None,
        help="ruta de baseline.json (por defecto: ./baseline.json)",
    )
    parser.add_argument(
        "-t",
        "--target",
        default=None,
        help="directorio a verificar (si se omite, se solicita interactivamente)",
    )
    parser.add_argument(
        "-r",
        "--report",
        default=None,
        metavar="ARCHIVO",
        help=(
            "exporta el resultado a un reporte .json o .html "
            "(sin extensión se usa JSON)"
        ),
    )
    return parser


def main():
    """Punto de entrada de la verificación puntual.

    Códigos de salida: 0 sin cambios, 1 cambios detectados, 2 error de
    ejecución o verificación incompleta.
    """
    args = _build_parser().parse_args()

    print("=== Verificador de Integridad de Archivos (HIDS) ===")
    print("Módulo 2: comparación contra la línea base SHA-256")
    print()

    loaded = load_baseline(args.baseline)
    if loaded is None:
        return 2

    baseline, baseline_path = loaded
    recorded_root = baseline["root"]

    if args.target is None:
        print(f"[*] Raíz registrada: {recorded_root}")
        print()

        try:
            raw_path = input(
                "Directorio a verificar (Enter para usar la raíz registrada): "
            ).strip()
        except EOFError:
            raw_path = ""
        except KeyboardInterrupt:
            print("\n[AVISO] Verificación cancelada.")
            return 2

        raw_path = raw_path.strip('"').strip("'")
        target = raw_path if raw_path else recorded_root
    else:
        target = args.target

    try:
        result = compare_with_baseline(
            baseline,
            baseline_path,
            target,
            show_header=False,
        )
    except KeyboardInterrupt:
        print("\n[AVISO] Verificación interrumpida por el usuario.")
        return 2

    if result is None:
        return 2

    if args.report:
        if export_report(result, args.report) is None:
            return 2

    if result["scan_errors"]:
        return 2

    if (
        result["added"]
        or result["modified"]
        or result["deleted"]
        or result["unverified"]
    ):
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
