"""Convierte `docs/informe.md` en `docs/informe.html`, listo para imprimir a PDF.

La entrega pide `docs/informe.pdf`. En esta maquina no hay pandoc ni wkhtmltopdf, asi que
el camino es: generar un HTML con estilos de impresion y usar el navegador.

    uv run --with markdown python docs/informe_a_html.py
    # luego: abrir docs/informe.html -> Ctrl+P -> Guardar como PDF (margenes: por defecto)

El enunciado pide un informe de 6 a 10 paginas. Si al imprimir se pasa de 10, baja
`font-size` del `body` de 10.5pt a 10pt en los estilos de abajo y vuelve a generar.

`markdown` se instala solo para esta ejecucion (`--with`), asi que no entra en las
dependencias del proyecto: no es parte del producto, es una herramienta de entrega.
"""

from __future__ import annotations

import sys
from pathlib import Path

try:
    import markdown
except ModuleNotFoundError:
    print("Falta la libreria markdown. Ejecuta:")
    print("  uv run --with markdown python docs/informe_a_html.py")
    raise SystemExit(1)

AQUI = Path(__file__).resolve().parent
ENTRADA = AQUI / "informe.md"
SALIDA = AQUI / "informe.html"

ESTILOS = """
@page { size: A4; margin: 18mm 16mm; }

:root {
  --tinta: #1a1a1a;
  --suave: #555;
  --linea: #d4d4d4;
  --fondo-codigo: #f5f5f4;
  --acento: #1d4ed8;
}

* { box-sizing: border-box; }

body {
  font-family: "Charter", "Georgia", "Times New Roman", serif;
  font-size: 10.5pt;
  line-height: 1.55;
  color: var(--tinta);
  max-width: 190mm;
  margin: 0 auto;
  padding: 16mm 10mm;
  background: #fff;
}

h1, h2, h3 {
  font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  line-height: 1.25;
  break-after: avoid-page;
  page-break-after: avoid;
}
h1 { font-size: 19pt; margin: 0 0 4pt; letter-spacing: -0.2pt; }
/* Sin salto de pagina por seccion: el enunciado pide 6-10 paginas y con un salto
   por cada uno de los 12 apartados el informe se iria a 13 o mas. El texto fluye y
   solo se evita que un titulo quede suelto al final de una pagina. */
h2 {
  font-size: 13.5pt;
  margin: 20pt 0 6pt;
  padding-bottom: 3pt;
  border-bottom: 1px solid var(--linea);
}
h3 { font-size: 11.5pt; margin: 14pt 0 4pt; color: #333; }

p, ul, ol { margin: 0 0 8pt; orphans: 3; widows: 3; }
li { margin-bottom: 2pt; }
strong { font-weight: 600; }

hr { border: 0; border-top: 1px solid var(--linea); margin: 14pt 0; }

a { color: var(--acento); text-decoration: none; }

table {
  width: 100%;
  border-collapse: collapse;
  margin: 8pt 0 12pt;
  font-size: 9pt;
  break-inside: avoid-page;
  page-break-inside: avoid;
}
th, td {
  border: 1px solid var(--linea);
  padding: 4pt 6pt;
  text-align: left;
  vertical-align: top;
}
th {
  background: #f0f0ef;
  font-family: "Segoe UI", Arial, sans-serif;
  font-size: 8.5pt;
  font-weight: 600;
}
tr:nth-child(even) td { background: #fafafa; }

code {
  font-family: "Cascadia Mono", "Consolas", monospace;
  font-size: 8.8pt;
  background: var(--fondo-codigo);
  padding: 0.5pt 3pt;
  border-radius: 2px;
}
pre {
  background: var(--fondo-codigo);
  border: 1px solid var(--linea);
  border-radius: 3px;
  padding: 7pt 9pt;
  overflow-x: auto;
  white-space: pre-wrap;
  word-wrap: break-word;
  font-size: 8.5pt;
  line-height: 1.4;
  break-inside: avoid-page;
  page-break-inside: avoid;
}
pre code { background: none; padding: 0; font-size: inherit; }

blockquote {
  margin: 8pt 0;
  padding: 2pt 0 2pt 10pt;
  border-left: 3px solid var(--linea);
  color: var(--suave);
}

/* Barra de ayuda: se ve en pantalla, nunca en el PDF. */
.ayuda {
  font-family: "Segoe UI", Arial, sans-serif;
  font-size: 10pt;
  background: #fff7ed;
  border: 1px solid #fdba74;
  border-radius: 4px;
  padding: 8pt 12pt;
  margin-bottom: 16pt;
  color: #7c2d12;
}
@media print { .ayuda { display: none; } }
"""

AYUDA = (
    '<div class="ayuda"><b>Para obtener el PDF:</b> Ctrl+P → Destino '
    "<i>Guardar como PDF</i> → Diseño vertical, márgenes por defecto, y activa "
    "<i>Gráficos de fondo</i> para que se vean las tablas. Esta barra no sale impresa. "
    "Guarda el archivo como <code>docs/informe.pdf</code>.</div>"
)


def main() -> int:
    if not ENTRADA.exists():
        print(f"No existe {ENTRADA}")
        return 1

    cuerpo = markdown.markdown(
        ENTRADA.read_text(encoding="utf-8"),
        extensions=["tables", "fenced_code", "sane_lists", "attr_list"],
    )

    SALIDA.write_text(
        "<!DOCTYPE html>\n"
        '<html lang="es">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>Informe tecnico C-33 | semilla 9535 | Cesar Romero</title>\n"
        f"<style>{ESTILOS}</style>\n</head>\n<body>\n{AYUDA}\n{cuerpo}\n</body>\n</html>\n",
        encoding="utf-8",
    )

    print(f"Generado: {SALIDA}")
    print(f"  {len(cuerpo.splitlines())} lineas de HTML")
    print("  Abrelo en el navegador y usa Ctrl+P -> Guardar como PDF")
    return 0


if __name__ == "__main__":
    sys.exit(main())
