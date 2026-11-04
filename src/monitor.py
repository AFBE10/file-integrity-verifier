#!/usr/bin/env python3
"""Verificador de Integridad de Archivos (HIDS ligero).

Módulo 3: monitoreo continuo de cambios.

Escanea repetidamente el directorio objetivo, compara el estado actual contra
la línea base y muestra una alerta con marca de tiempo y reporte detallado
cuando detecta alteraciones. La línea base se carga una sola vez al iniciar.

Uso:
    python src/monitor.py --interval 10
    python src/monitor.py --interval 2.5 --target C:/datos
    python src/monitor.py --interval 10 --report reportes/alerta.html
    python src/monitor.py --once
"""

import argparse
import time
from datetime import datetime
from pathlib import Path

try:
    from baseline import resolve_target
    from report import export_report
    from verify import compute_changes, load_baseline, print_report
except ImportError:
    # Permite ejecutar también como ``python -m src.monitor``.
    from .baseline import resolve_target
    from .report import export_report
    from .verify import compute_changes, load_baseline, print_report

DEFAULT_INTERVAL = 5.0


def _timestamp():
    """Devuelve la marca de tiempo local exacta en formato ISO 8601."""
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def _has_content_changes(result):
    """Indica si hay archivos nuevos, modificados o eliminados."""
    return bool(
        result["added"] or result["modified"] or result["deleted"]
    )


def _has_issues(result):
    """Indica si la comparación requiere atención o está incompleta."""
    return bool(
        _has_content_changes(result)
        or result["unverified"]
        or result["scan_errors"]
    )


def _issue_signature(result):
    """Genera una firma del estado detectado para no repetir alertas idénticas.

    Mientras el conjunto de cambios y su contenido no varíe, no se vuelve a
    imprimir la misma alerta en cada ciclo. Una nueva modificación, un archivo
    distinto o un cambio en los errores sí genera una nueva alerta.
    """
    added = tuple(
        (item["path"], item["sha256"]) for item in result["added"]
    )
    modified = tuple(
        (item["path"], item["old_sha256"], item["new_sha256"])
        for item in result["modified"]
    )
    deleted = tuple(item["path"] for item in result["deleted"])
    unverified = tuple(
        (item["path"], item["reason"]) for item in result["unverified"]
    )
    scan_errors = tuple(
        sorted(
            (str(error.get("path", "")), str(error.get("reason", "")))
            for error in result["scan_errors"]
        )
    )
    return added, modified, deleted, unverified, scan_errors


def _print_startup(
    baseline,
    baseline_path,
    target,
    interval,
    once,
    quiet,
    report_path=None,
):
    """Muestra la configuración inicial del monitor."""
    print("=== Monitor de Integridad de Archivos (HIDS) ===")
    print("Módulo 3: monitoreo continuo SHA-256")
    print()
    print(f"[*] Línea base : {baseline_path}")
    print(f"[*] Directorio : {target}")
    print("[*] Algoritmo  : SHA-256")
    if report_path:
        print(f"[*] Reportes   : {report_path}")

    if once:
        print("[*] Modo       : un solo ciclo (--once)")
    else:
        print(f"[*] Intervalo  : {interval:g} segundos")
        print("[*] Detener    : Ctrl+C")
        if quiet:
            print("[*] Consola    : silenciosa (solo alertas)")

    recorded_root = baseline.get("root")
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


def _print_alert(result, timestamp):
    """Imprime una alerta visual llamativa con la marca de tiempo exacta."""
    content_changes = _has_content_changes(result)

    print()
    print("!" * 78)
    if content_changes:
        print(f"!!! ALERTA DE INTEGRIDAD DETECTADA - {timestamp} !!!")
    else:
        print(f"!!! VERIFICACIÓN INCOMPLETA - {timestamp} !!!")
    print("!" * 78)
    print(f"Raíz vigilada : {result['root']}")
    print(
        "Cambios       : "
        f"{len(result['added'])} nuevo(s), "
        f"{len(result['modified'])} modificado(s), "
        f"{len(result['deleted'])} eliminado(s)"
    )
    if result["unverified"]:
        print(f"No verificados: {len(result['unverified'])}")
    if result["scan_errors"]:
        print(f"Errores       : {len(result['scan_errors'])}")
    print("!" * 78)


def _print_heartbeat(result, timestamp):
    """Muestra una línea de estado cuando no hay diferencias."""
    print(
        f"[{timestamp}] Sin cambios "
        f"({result['current_count']} archivos verificados)."
    )


def run_monitor(
    baseline_file=None,
    target_dir=None,
    interval=DEFAULT_INTERVAL,
    once=False,
    quiet=False,
    report_path=None,
):
    """Ejecuta el bucle de monitoreo hasta recibir Ctrl+C o completar ``once``.

    Devuelve un código de salida: 0 sin cambios o parada limpia, 1 cambios
    detectados en modo ``--once`` y 2 error de ejecución o verificación
    incompleta. Si ``report_path`` se indica, se actualiza un reporte JSON o
    HTML cada vez que se emite una nueva alerta.
    """
    if not (0 < interval < float("inf")):
        print("[ERROR] El intervalo debe ser un número positivo y finito.")
        return 2

    loaded = load_baseline(baseline_file)
    if loaded is None:
        return 2

    baseline, baseline_path = loaded
    recorded_root = baseline["root"]
    requested_target = target_dir if target_dir is not None else recorded_root

    target = resolve_target(requested_target)
    if target is None:
        return 2

    _print_startup(
        baseline,
        baseline_path,
        target,
        interval,
        once,
        quiet,
        report_path,
    )

    last_signature = None
    scan_failed = False

    try:
        while True:
            result = compute_changes(
                baseline,
                baseline_path,
                target,
                show_progress=False,
            )
            timestamp = _timestamp()

            if result is None:
                # El objetivo puede desaparecer temporalmente (unidad
                # desconectada, recurso de red, etc.). Se informa una vez y se
                # reintenta en el siguiente ciclo en lugar de terminar.
                if not scan_failed:
                    print(
                        f"[{timestamp}] [ERROR] No se pudo verificar el "
                        "directorio. Se reintentará en el próximo ciclo."
                    )
                    scan_failed = True

                # Fuerza una nueva alerta si el objetivo vuelve con el mismo
                # estado que antes de perderse.
                last_signature = None

                if once:
                    return 2

                time.sleep(interval)
                continue

            if scan_failed:
                print(f"[{timestamp}] [OK] Verificación reanudada.")
                scan_failed = False

            signature = _issue_signature(result)

            if _has_issues(result):
                if signature != last_signature:
                    _print_alert(result, timestamp)
                    print_report(result)
                    if report_path:
                        export_report(result, report_path)
                    print()
                    last_signature = signature
            else:
                if last_signature is not None:
                    print(
                        f"[{timestamp}] [OK] Estado normalizado: "
                        "sin diferencias respecto a la línea base."
                    )
                    last_signature = None
                elif not quiet:
                    _print_heartbeat(result, timestamp)

            if once:
                if result["scan_errors"]:
                    return 2
                if _has_content_changes(result) or result["unverified"]:
                    return 1
                return 0

            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[INFO] Monitoreo detenido por el usuario (Ctrl+C).")
        return 0


def _build_parser():
    """Construye la interfaz de línea de comandos del monitor."""
    parser = argparse.ArgumentParser(
        description=(
            "Monitorea un directorio y alerta cuando cambia respecto a "
            "baseline.json."
        )
    )
    parser.add_argument(
        "-b",
        "--baseline",
        default="baseline.json",
        help="ruta del archivo baseline.json (por defecto: %(default)s)",
    )
    parser.add_argument(
        "-t",
        "--target",
        default=None,
        help="directorio a vigilar (por defecto: la raíz guardada en baseline)",
    )
    parser.add_argument(
        "-i",
        "--interval",
        type=float,
        default=DEFAULT_INTERVAL,
        metavar="SEGUNDOS",
        help="segundos entre escaneos (por defecto: %(default)s)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="ejecuta un solo ciclo y termina (útil para pruebas o cron)",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="no muestra latidos en los ciclos sin cambios",
    )
    parser.add_argument(
        "-r",
        "--report",
        default=None,
        metavar="ARCHIVO",
        help=(
            "actualiza un reporte .json o .html en cada alerta "
            "(sin extensión se usa JSON)"
        ),
    )
    return parser


def main():
    """Punto de entrada del monitoreo continuo."""
    parser = _build_parser()
    args = parser.parse_args()

    if not (0 < args.interval < float("inf")):
        parser.error("--interval debe ser un número positivo y finito.")

    try:
        return run_monitor(
            baseline_file=args.baseline,
            target_dir=args.target,
            interval=args.interval,
            once=args.once,
            quiet=args.quiet,
            report_path=args.report,
        )
    except KeyboardInterrupt:
        print("\n[INFO] Monitoreo detenido por el usuario (Ctrl+C).")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
