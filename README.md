# File Integrity Verifier (HIDS ligero)

Verificador de integridad de archivos escrito en Python que utiliza hashes
SHA-256, una línea base de confianza en JSON y monitoreo continuo para detectar
alteraciones no autorizadas.

`Python 3.10+` · `Solo biblioteca estándar` · `SHA-256` · `Licencia MIT`

---

## Inicio rápido

```powershell
git clone https://github.com/AFBE10/file-integrity-verifier.git
cd file-integrity-verifier
python --version            # requiere 3.10 o superior

python src/baseline.py      # escribir: demo
python src/verify.py --target demo --report reportes\verificacion.html
Start-Process reportes\verificacion.html
```

Eso deja un reporte HTML con el estado de la carpeta `demo/`. El resto de la
guía explica cada paso y cómo vigilar tus propios directorios.

---

## Características

- Escaneo recursivo de directorios con cálculo SHA-256 por bloques.
- Línea base JSON con rutas relativas, hashes y metadatos.
- Comparación diferencial: archivos nuevos, modificados y eliminados.
- Detección de archivos no verificables por permisos, bloqueos o enlaces.
- Monitoreo continuo con intervalo configurable y alertas con marca de tiempo.
- Reportes exportables en JSON estructurado o HTML autocontenido.
- Escritura atómica de la línea base y de los reportes.
- Sin dependencias externas.

---

## Por qué lo hice

Este proyecto nace de mi interés por la seguridad defensiva y por comprender,
a nivel de código, cómo funciona un HIDS (*Host-based Intrusion Detection
System*). Quería construir una herramienta pequeña pero realista que me
permitiera practicar varios conceptos fundamentales:

- Integridad de archivos mediante funciones criptográficas de hash.
- Diseño de una línea base de confianza y comparación de estados.
- Manejo defensivo de errores, permisos y archivos bloqueados.
- Monitoreo continuo y generación de alertas.
- Documentación, reportes y comunicación clara de hallazgos de seguridad.

A nivel técnico, el objetivo era implementar el núcleo conceptual de un HIDS
sin depender de frameworks externos, manteniendo el código legible, auditable
y fácil de extender. El proyecto también funciona como ejercicio de desarrollo
seguro: validación de rutas, escritura atómica, manejo de `KeyboardInterrupt`,
separación entre lógica y presentación y exportación segura de reportes.

---

## Amenaza que resuelve

El escenario principal es el de un atacante o malware que ya obtuvo acceso al
sistema y busca **persistencia o modificación no autorizada** de componentes
críticos, por ejemplo:

- Binarios o scripts de arranque.
- Archivos de configuración de servicios (`sshd`, `nginx`, systemd, etc.).
- Scripts de inicio de shell (`.bashrc`, `.profile`, `.zshrc`).
- Web shells o archivos añadidos dentro de directorios publicados.
- Configuraciones de agentes, tareas programadas o mecanismos de persistencia.

El flujo defensivo es:

1. Se crea una línea base cuando el sistema se considera confiable.
2. Un actor externo modifica, crea o elimina un archivo.
3. En la siguiente verificación o ciclo de monitoreo, el hash actual no
   coincide con el registrado.
4. La herramienta alerta con la ruta exacta, el hash anterior, el hash actual
   y la marca de tiempo del hallazgo.

La herramienta **detecta alteraciones después de que ocurren**; no impide el
acceso ni bloquea al atacante. Su valor está en reducir el tiempo de detección
y proporcionar evidencia concreta para la respuesta a incidentes.

---

## Cómo funciona

### 1. Creación de la línea base

El módulo `baseline.py` recorre el directorio objetivo de forma recursiva y,
para cada archivo regular:

1. Lee el contenido en bloques de 1 MiB para mantener un uso de memoria
   constante.
2. Calcula el SHA-256 con `hashlib`.
3. Registra la ruta relativa, el hash, el tamaño y las marcas de modificación
   (`mtime` y `mtime_ns`).
4. Omite enlaces simbólicos y junctions para evitar ciclos o rutas fuera de la
   raíz.
5. Guarda el resultado en `baseline.json` mediante escritura atómica.

El propio archivo `baseline.json` se excluye del escaneo cuando está dentro del
directorio vigilado, evitando que se detecte a sí mismo como un cambio.

### 2. Comparación diferencial

El módulo `verify.py` carga y valida la línea base, vuelve a escanear el
directorio y compara ambos estados:

- **Nuevos:** la ruta existe ahora pero no estaba en la línea base.
- **Modificados:** la ruta existe en ambos estados, pero el SHA-256 cambió.
- **Eliminados:** la ruta estaba en la línea base y ya no existe.
- **No verificados:** el archivo existe o existía, pero no pudo comprobarse por
  permisos, bloqueos o porque ahora es un enlace. Se separa de “eliminados”
  para evitar falsos positivos.

### 3. Monitoreo continuo

El módulo `monitor.py` repite la comparación cada N segundos:

1. Carga la línea base una sola vez para conservar la referencia de confianza.
2. Ejecuta un escaneo silencioso en cada ciclo.
3. Si el conjunto de cambios varía, imprime una alerta visual con la marca de
   tiempo exacta y un reporte detallado.
4. Evita repetir la misma alerta en cada ciclo mientras el estado no cambie.
5. Si el directorio desaparece temporalmente, informa y reintenta.
6. Se detiene limpiamente con `Ctrl+C`.

### 4. Reportes

El módulo `report.py` exporta el resultado de la última comparación a:

- **JSON:** estructura reutilizable por otras herramientas, con resumen,
  marcas de tiempo y listas completas de cambios.
- **HTML:** reporte visual autocontenido, con tarjetas de resumen y tablas
  detalladas, listo para abrir en el navegador o imprimir.

```text
baseline.json  +  escaneo actual
       │                  │
       └──── comparación ─┘
                 │
        ┌────────┴─────────┐
        │                  │
  consola/alertas    reporte JSON/HTML
```

---

## Espacio para Demo

> **ESPACIO RESERVADO — demostración pendiente**
>
> **Formato recomendado:** GIF animado de 15 a 25 segundos.
> **Resolución:** 1280 × 720 o superior, con texto de terminal legible.
> **Ubicación sugerida:** `assets/demo.gif`.
> **Secuencia obligatoria:**
>
> 1. Creación de la línea base con `baseline.py`.
> 2. Alteración externa de un archivo (modificar, crear o eliminar).
> 3. Detección del cambio en consola con la alerta y el reporte detallado.
>
> También vale una captura estática (`assets/demo.png`) si no es posible grabar
> un GIF.

Cuando tengas el archivo, guardalo como `assets/demo.gif`, borrá este bloque
reservado y dejá solo la imagen:

```markdown
![Demostración del flujo: línea base, alteración y detección](assets/demo.gif)
```

Texto alternativo sugerido: *“Flujo completo del verificador de integridad:
creación de la línea base, modificación externa de un archivo y alerta de
detección en consola.”*

### Demo reproducible

El repositorio incluye la carpeta `demo/` con una estructura mínima para
repetir el flujo completo sin tocar archivos del sistema:

```text
demo/
├── config/
│   ├── app.ini
│   └── database.ini
└── scripts/
    └── backup.ps1
```

Desde la raíz del proyecto:

```powershell
# 1. Línea base sobre la carpeta de ejemplo (escribir: demo)
python src/baseline.py

# 2. Estado limpio + primer reporte
python src/verify.py --target demo --report reportes\verificacion.html

# 3. Alteración externa simulada
"listen=8080" | Set-Content demo\config\app.ini      # modificado
"malicioso" | Set-Content demo\scripts\evil.ps1       # nuevo
Remove-Item demo\config\database.ini                  # eliminado

# 4. Detección + reporte actualizado
python src/verify.py --target demo --report reportes\verificacion.html

# 5. Abrir el reporte
Start-Process reportes\verificacion.html
```

El segundo reporte muestra `app.ini` como modificado (con hash anterior y
actual), `evil.ps1` como nuevo y `database.ini` como eliminado. Para volver al
estado inicial, borra `baseline.json`, restaura los archivos y repite el paso 1.

---

## Instalación y uso rápido

### Requisitos

- Python 3.10 o superior.
- No requiere paquetes externos.

Comprobar la versión instalada:

```powershell
python --version
```

### 0. Obtener el código

```powershell
git clone https://github.com/AFBE10/file-integrity-verifier.git
cd file-integrity-verifier
```

Todos los comandos de esta guía se ejecutan **desde la raíz del proyecto**,
porque `baseline.json` se busca en el directorio de trabajo.

### 1. Crear la línea base

```powershell
python src/baseline.py
```

Introduce el directorio a indexar (por ejemplo `demo` o
`C:\Users\tu_usuario\Documentos`) o pulsa Enter para usar el directorio actual.
El archivo `baseline.json` se crea en el directorio de trabajo.

> **Evitá indexar la propia carpeta del proyecto.** Si pulsás Enter dentro de
> `file-integrity-verifier`, la línea base incluirá `.git/` y
> `src/__pycache__/`, y cualquier operación de Git aparecerá como un cambio.
> La herramienta no tiene patrones de exclusión: la forma de excluir es indexar
> una carpeta más específica.

### 2. Verificar cambios

```powershell
python src/verify.py
```

También se puede indicar el directorio y la línea base directamente:

```powershell
python src/verify.py --target "C:/ruta/a/vigilar" --baseline "C:/seguridad/baseline.json"
```

### 3. Monitorear continuamente

```powershell
python src/monitor.py --interval 10
```

Opciones útiles:

```powershell
python src/monitor.py --interval 2.5 --target "C:/datos"
python src/monitor.py --once
python src/monitor.py --interval 30 --quiet
```

Detener el monitoreo: `Ctrl+C`.

### 4. Exportar reportes

```powershell
# Reporte HTML (detectado por la extensión)
python src/verify.py --target "C:/datos" --report "reportes/verificacion.html"

# Reporte JSON
python src/verify.py --target "C:/datos" --report "reportes/verificacion.json"

# El monitor actualiza el reporte en cada nueva alerta
python src/monitor.py --interval 10 --report "reportes/alerta.html"
```

Si el archivo de salida no tiene extensión, se genera JSON por defecto.

### Códigos de salida

| Código | Significado |
| --- | --- |
| `0` | Sin cambios o parada limpia con `Ctrl+C`. |
| `1` | Cambios detectados (o hallazgos en modo `--once`). |
| `2` | Error de ejecución o verificación incompleta. |

---

## Reportes profesionales

El reporte JSON contiene:

- `report_version`, `generated_at` y `status`.
- Rutas de la línea base y de la raíz vigilada.
- Resumen con conteos de nuevos, modificados, eliminados, sin cambios, no
  verificados y errores.
- Listas detalladas con hashes, tamaños y metadatos.

El reporte HTML incluye:

- Estado global de la comparación.
- Tarjetas de resumen.
- Tablas separadas para archivos nuevos, modificados y eliminados.
- Secciones adicionales para archivos no verificados y errores de escaneo.
- Estilos autocontenidos y diseño apto para impresión.

También puede utilizarse de forma programática:

```python
from src.report import export_report

# result proviene de verify.verify_baseline() o verify.compute_changes()
export_report(result, "reportes/verificacion.html")
export_report(result, "reportes/verificacion.json")
```

---

## Estructura del proyecto

```text
file-integrity-verifier/
├── src/
│   ├── baseline.py   # Escaneo recursivo y creación de la línea base
│   ├── verify.py     # Comparación contra la línea base
│   ├── monitor.py    # Monitoreo continuo y alertas
│   └── report.py     # Exportación a JSON y HTML
├── demo/             # Carpeta de ejemplo para la demostración
│   ├── config/
│   └── scripts/
├── reportes/         # Reportes generados (no versionado)
├── assets/           # Recursos de la demo (GIF/capturas)
├── baseline.json     # Generado en tiempo de ejecución (no versionado)
├── README.md
├── LICENSE
└── .gitignore
```

El archivo `baseline.json` y la carpeta `reportes/` no se versionan por
defecto; la línea base debe protegerse como un artefacto de confianza.

---

## Comparativa conceptual

| Criterio | Este proyecto | Tripwire | AIDE |
| --- | --- | --- | --- |
| Enfoque | HIDS ligero, educativo y auditable | Plataforma comercial de integridad y cumplimiento | HIDS open source con amplia configuración |
| Configuración | CLI sencilla y JSON | Políticas y consola empresarial | Archivo de configuración muy flexible |
| Línea base | JSON con SHA-256 y metadatos | Base de datos/políticas gestionadas | Base de datos de integridad |
| Monitoreo | Bucle de polling configurable | Agentes, integraciones y monitorización | Ejecución programada o mediante agente |
| Reportes | Consola, JSON y HTML | Integraciones empresariales/SIEM | Reportes y notificaciones configurables |
| Complejidad | Baja | Alta | Media/alta |
| Caso de uso ideal | Aprendizaje, laboratorio y hosts pequeños | Entornos empresariales y auditoría formal | Servidores Unix/Linux y administración avanzada |

Esta comparación es **conceptual**, no un benchmark. Tripwire y AIDE son
herramientas maduras con funcionalidades que este proyecto no pretende
reemplazar: gestión centralizada, firmas de línea base, reglas avanzadas,
exclusiones complejas, integración con SIEM y soporte empresarial. Este
proyecto implementa el núcleo del problema —hash, línea base, comparación y
alerta— de forma comprensible y sin dependencias.

---

## Limitaciones y buenas prácticas

- **Protege la línea base.** Un atacante con permiso de escritura sobre
  `baseline.json` puede alterar la referencia. Guárdala fuera del host
  vigilado, en solo lectura o con copias firmadas.
- **La detección es posterior al cambio.** No sustituye prevención, EDR,
  firewalls, backups ni gestión de parches.
- **El monitoreo es periódico.** Los cambios ocurridos y revertidos entre dos
  ciclos pueden no observarse.
- **No detecta ataques fileless, rootkits en kernel ni manipulación en
  memoria.** Su alcance es la integridad de archivos.
- **Los enlaces simbólicos y junctions se omiten** de forma intencional para
  evitar ciclos y rutas fuera de la raíz.
- **SHA-256 es resistente a colisiones**, pero la confianza depende de que la
  línea base se haya creado en un estado legítimo.
- **Reconstruye la línea base** después de cambios administrativos
  autorizados.
- Revisa los archivos marcados como **no verificados**: permisos denegados o
  bloqueos también pueden ser señales de manipulación.

---

## Solución de problemas

### Una línea base por raíz

Cada `baseline.json` describe **un solo directorio**. Si generás una nueva
línea base, la anterior se sobrescribe. Para vigilar varios directorios a la
vez, guardá cada línea base con un nombre distinto y usá `--baseline`:

```powershell
python src/baseline.py          # indexar C:\datos      -> escribir: C:\datos
Move-Item baseline.json datos-baseline.json

python src/baseline.py          # indexar C:\web        -> escribir: C:\web
Move-Item baseline.json web-baseline.json

python src/verify.py --baseline datos-baseline.json --target "C:\datos" --report reportes\datos.html
python src/verify.py --baseline web-baseline.json   --target "C:\web"   --report reportes\web.html
```

### Errores frecuentes

| Mensaje | Causa | Solución |
| --- | --- | --- |
| `[ERROR] No se encontró la línea base: ...baseline.json` | Todavía no se creó, o estás en otra carpeta | `python src/baseline.py` y ejecutar desde la raíz del proyecto |
| `[ERROR] La ruta no existe: ...` | `--target` apunta a una carpeta inexistente (o usaste una ruta de ejemplo) | Indicar una ruta real o `--target demo` |
| `[ERROR] La ruta no es un directorio: ...` | `--target` apunta a un archivo | Pasar la carpeta que lo contiene |
| `[ERROR] Formato de reporte no soportado` | Extensión distinta de `.json`, `.html` o `.htm` | Usar `.html` o `.json`, o forzar `fmt` desde código |
| `[ERROR] No se pudo generar el reporte: ...` | Permisos o ruta de salida inválida | Elegir otra carpeta o revisar permisos |
| `[ERROR] No se pudo leer la línea base` | JSON corrupto o editado a mano | Volver a generarla con `baseline.py` |
| Muchos archivos en **No verificados** | Permisos denegados o archivos bloqueados por otro proceso | Cerrar el archivo o ejecutar la terminal como administrador |
| El reporte muestra cambios en `.git/...` | Se indexó la carpeta del proyecto completo | Regenerar la línea base sobre una carpeta sin `.git` |

### Comprobar que todo está bien

```powershell
python -m py_compile src\baseline.py src\verify.py src\monitor.py src\report.py
python src\verify.py --help
python src/verify.py --target demo --report reportes\prueba.json
```

Si el segundo comando muestra un reporte con `sin_cambios` y código de salida
`0`, la instalación está correcta.

---

## Posibles mejoras

- Firma criptográfica de la línea base.
- Patrones de exclusión configurables.
- Envío de alertas a archivo de log, correo o SIEM.
- Comparación de permisos y propietarios además de contenido.
- Empaquetado como herramienta instalable con `pyproject.toml`.
- Pruebas automatizadas con `unittest` o `pytest`.
