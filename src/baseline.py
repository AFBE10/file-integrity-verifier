#!/usr/bin/env python3
"""Verificador de Integridad de Archivos (HIDS ligero).

Módulo 1: generación de la línea base de confianza.

Recorre un directorio de forma recursiva, calcula el SHA-256 de cada archivo
leyendo su contenido por bloques y guarda el resultado en ``baseline.json``.

Restricción de dependencias: solo se utilizan las librerías estándar
``hashlib``, ``json`` y ``pathlib``.
"""

import hashlib
import json
from pathlib import Path

CHUNK_SIZE = 1024 * 1024  # 1 MiB por bloque: buen equilibrio memoria/rendimiento
SCHEMA_VERSION = 1
DEFAULT_BASELINE_NAME = "baseline.json"


def calculate_sha256(path, chunk_size=CHUNK_SIZE):
    """Devuelve el SHA-256 hexadecimal del archivo indicado.

    El archivo se lee en bloques para que el consumo de memoria sea constante,
    independientemente de su tamaño.
    """
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while True:
            block = handle.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def save_baseline(baseline, output_path):
    """Escribe la línea base en JSON de forma atómica.

    Primero se escribe un archivo temporal y después se reemplaza el destino,
    evitando dejar un ``baseline.json`` truncado si el proceso falla a mitad
    de la escritura.

    Devuelve ``True`` si la operación se completó correctamente.
    """
    output_path = Path(output_path).expanduser()
    temp_path = output_path.with_name(output_path.name + ".tmp")

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            baseline,
            indent=2,
            ensure_ascii=False,
            sort_keys=True,
        )
        temp_path.write_text(payload + "\n", encoding="utf-8")
        temp_path.replace(output_path)
        return True
    except OSError as exc:
        print(f"[ERROR] No se pudo guardar la línea base: {exc}")
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def resolve_target(target_dir, quiet=False):
    """Resuelve y valida un directorio objetivo.

    Devuelve un ``Path`` absoluto o ``None`` si la ruta no existe, no se puede
    resolver o no es un directorio. Con ``quiet=True`` no imprime el error.
    """
    target = Path(target_dir).expanduser()

    try:
        target = target.resolve(strict=True)
    except FileNotFoundError:
        if not quiet:
            print(f"[ERROR] La ruta no existe: {target}")
        return None
    except OSError as exc:
        if not quiet:
            print(f"[ERROR] No se pudo acceder a '{target}': {exc}")
        return None

    if not target.is_dir():
        if not quiet:
            print(f"[ERROR] La ruta no es un directorio: {target}")
        return None

    return target


def scan_directory(
    target_dir,
    excluded_paths=(),
    excluded_reason="archivo de salida del baseline",
    show_progress=True,
):
    """Recorre ``target_dir`` y calcula el SHA-256 de todos sus archivos.

    Devuelve un diccionario con ``root``, ``files``, ``errors`` y ``skipped``,
    o ``None`` si el directorio objetivo no es válido. Las rutas de ``files``
    son relativas a la raíz y usan separadores POSIX.
    """
    target = resolve_target(target_dir, quiet=not show_progress)
    if target is None:
        return None

    def log(*args, **kwargs):
        """Emite mensajes solo cuando el escaneo no está en modo silencioso."""
        if show_progress:
            print(*args, **kwargs)

    excluded = set()
    for excluded_path in excluded_paths:
        candidate = Path(excluded_path).expanduser()
        try:
            excluded.add(candidate.resolve())
        except OSError:
            excluded.add(candidate.absolute())

    files = {}
    errors = []
    skipped = []
    pending = [target]
    attempted = 0

    while pending:
        current = pending.pop()
        current_label = current.relative_to(target).as_posix()

        try:
            entries = sorted(
                current.iterdir(),
                key=lambda item: (item.name.lower(), item.name),
            )
        except PermissionError as exc:
            errors.append(
                {
                    "path": current_label,
                    "kind": "directory",
                    "reason": f"permiso denegado al listar el directorio: {exc}",
                }
            )
            log(f"[AVISO] Sin permiso para listar '{current_label}'.")
            continue
        except OSError as exc:
            errors.append(
                {
                    "path": current_label,
                    "kind": "directory",
                    "reason": f"error al listar el directorio: {exc}",
                }
            )
            log(f"[AVISO] No se pudo listar '{current_label}': {exc}")
            continue

        subdirectories = []

        for entry in entries:
            label = entry.relative_to(target).as_posix()

            try:
                # Se omiten enlaces simbólicos y uniones de directorios para
                # evitar ciclos, destinos fuera de la raíz y duplicados.
                # ``is_junction`` existe desde Python 3.12; en versiones
                # anteriores solo se detectan los enlaces simbólicos.
                is_junction = getattr(entry, "is_junction", None)
                if entry.is_symlink() or (
                    is_junction is not None and is_junction()
                ):
                    skipped.append(
                        {"path": label, "reason": "enlace o unión de directorios"}
                    )
                    log(f"[OMITIDO] {label} (enlace o unión de directorios)")
                    continue

                if entry.is_dir():
                    subdirectories.append(entry)
                    continue

                if not entry.is_file():
                    skipped.append(
                        {"path": label, "reason": "no es un archivo regular"}
                    )
                    log(f"[OMITIDO] {label} (no es un archivo regular)")
                    continue
            except OSError as exc:
                errors.append(
                    {
                        "path": label,
                        "kind": "unknown",
                        "reason": f"error al inspeccionar la entrada: {exc}",
                    }
                )
                log(f"[AVISO] No se pudo inspeccionar '{label}': {exc}")
                continue

            if entry in excluded:
                skipped.append(
                    {"path": label, "reason": excluded_reason}
                )
                log(f"[OMITIDO] {label} ({excluded_reason})")
                continue

            attempted += 1
            log(f"[{attempted:>4}] {label} ... ", end="", flush=True)

            try:
                before = entry.stat()
                digest = calculate_sha256(entry)
                after = entry.stat()
            except PermissionError as exc:
                errors.append(
                    {
                        "path": label,
                        "kind": "file",
                        "reason": f"permiso denegado: {exc}",
                    }
                )
                log("ERROR (permiso denegado)")
                continue
            except FileNotFoundError:
                errors.append(
                    {
                        "path": label,
                        "kind": "file",
                        "reason": "el archivo desapareció durante el análisis",
                    }
                )
                log("ERROR (el archivo desapareció durante el análisis)")
                continue
            except OSError as exc:
                errors.append(
                    {
                        "path": label,
                        "kind": "file",
                        "reason": f"error de lectura: {exc}",
                    }
                )
                log(f"ERROR ({exc})")
                continue

            # Si el archivo cambió mientras se leía, el hash no representa
            # una instantánea coherente: se descarta en lugar de contaminar
            # la línea base.
            if (
                before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns
            ):
                errors.append(
                    {
                        "path": label,
                        "kind": "file",
                        "reason": "el archivo cambió durante el cálculo del hash",
                    }
                )
                log("OMITIDO (cambió durante el cálculo del hash)")
                continue

            files[label] = {
                "sha256": digest,
                "size": after.st_size,
                "mtime": after.st_mtime,
                "mtime_ns": after.st_mtime_ns,
            }
            log(f"OK  sha256={digest[:16]}...  {after.st_size} bytes")

        # El uso de pila con orden inverso mantiene un recorrido determinista.
        pending.extend(reversed(subdirectories))

    return {
        "root": target,
        "files": files,
        "errors": errors,
        "skipped": skipped,
    }


def build_baseline(target_dir, baseline_file=None):
    """Indexa ``target_dir`` y guarda la línea base en JSON.

    Parámetros
    ----------
    target_dir:
        Directorio raíz que se recorrerá recursivamente.
    baseline_file:
        Ruta del JSON de salida. Si se omite, se usa ``baseline.json`` en el
        directorio de trabajo actual.

    Devuelve el diccionario de la línea base o ``None`` si no se pudo crear.
    """
    target = resolve_target(target_dir)
    if target is None:
        return None

    if baseline_file is None:
        output_path = Path.cwd() / DEFAULT_BASELINE_NAME
    else:
        output_path = Path(baseline_file).expanduser()

    try:
        output_path = output_path.resolve()
    except OSError as exc:
        print(f"[ERROR] No se pudo resolver la ruta de salida: {exc}")
        return None

    temp_path = output_path.with_name(output_path.name + ".tmp")
    # Evita que el propio baseline (o un temporal de una ejecución fallida)
    # forme parte de la instantánea que se está generando.
    excluded = {output_path, temp_path}

    print(f"[*] Directorio a indexar : {target}")
    print(f"[*] Línea base de salida : {output_path}")
    print(f"[*] Algoritmo            : SHA-256 ({CHUNK_SIZE // 1024} KiB por bloque)")
    print()

    scan = scan_directory(target, excluded_paths=excluded)
    if scan is None:
        return None

    files = scan["files"]
    errors = scan["errors"]
    skipped = scan["skipped"]

    baseline = {
        "schema_version": SCHEMA_VERSION,
        "algorithm": "sha256",
        "chunk_size": CHUNK_SIZE,
        "root": str(target),
        "files": files,
        "errors": errors,
        "skipped": skipped,
    }

    print()
    print("-" * 64)
    print(f"Archivos indexados : {len(files)}")
    print(f"Omitidos           : {len(skipped)}")
    print(f"Errores            : {len(errors)}")

    if errors:
        print(
            "[ADVERTENCIA] La línea base está incompleta; "
            "revise los errores anteriores."
        )

    if not save_baseline(baseline, output_path):
        return None

    print(f"[OK] Línea base guardada en: {output_path}")
    return baseline


def main():
    """Punto de entrada interactivo del módulo de línea base."""
    print("=== Verificador de Integridad de Archivos (HIDS) ===")
    print("Módulo 1: generación de línea base SHA-256")
    print()

    try:
        raw_path = input(
            "Directorio a indexar (Enter para usar el directorio actual): "
        ).strip()
    except (EOFError, KeyboardInterrupt):
        print("\n[ERROR] Entrada cancelada.")
        return 1

    raw_path = raw_path.strip('"').strip("'")
    target = Path(raw_path) if raw_path else Path.cwd()

    try:
        baseline = build_baseline(target)
    except KeyboardInterrupt:
        print("\n[AVISO] Proceso interrumpido por el usuario.")
        return 1

    if baseline is None:
        return 1

    if baseline["errors"]:
        print(
            "[AVISO] Se guardó la línea base, pero hay archivos que no "
            "pudieron indexarse."
        )
        return 1

    print("[OK] Proceso completado correctamente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
