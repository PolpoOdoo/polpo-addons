# Copyright 2026 QEI SRL (Polpo)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    "name": "General Ledger Line Limit / Límite de Líneas del Libro Mayor",
    "summary": "Stops the OCA general ledger on screen or PDF when it has too many lines for the server, and offers the Excel instead. / Frena el libro mayor de OCA en pantalla o PDF cuando supera un máximo de líneas y ofrece el Excel.",
    "description": """
What it does:
A general ledger with too many lines can use up the memory of the server when it is
built on screen or as a PDF. This module counts the lines of the OCA general ledger
(account_financial_report) before building it, with the same filters as the report. If
there are more than the maximum, it shows a message with the number of lines and a button
that downloads the same ledger in Excel. Excel has no limit.

Measured on a real database: a two-year ledger of about 142,000 lines needed almost 3 GB
of memory on screen or PDF, and came out in Excel in one minute. A quarter with 20,353
lines used 551 MB on screen and 1,357 MB as a PDF.

Configuration, with system parameters (whole numbers):
- qapps_libro_mayor_limite.max_lineas: maximum for the screen, and also for the PDF if it
  has none of its own.
- qapps_libro_mayor_limite.max_lineas_pdf: maximum for the PDF only, optional.
Without these parameters the module does nothing and the report is the OCA one.

User interface in Spanish. Tested with account_financial_report 16.0.1.18.1.

[ES] Versión en español:

Qué hace:
Un libro mayor con demasiadas líneas puede dejar sin memoria al servidor cuando se arma
en pantalla o en PDF. Este módulo cuenta las líneas del libro mayor de OCA
(account_financial_report) antes de generarlo, con los mismos filtros del reporte. Si
superan el máximo, muestra un aviso con la cantidad de líneas y un botón que descarga el
mismo mayor en Excel. El Excel no tiene límite.

Medido en una base real: un mayor de dos años con unas 142.000 líneas necesitó casi 3 GB
de memoria en pantalla o en PDF, y en Excel salió en un minuto. Un trimestre con 20.353
líneas usó 551 MB en pantalla y 1.357 MB en PDF.

Configuración, con parámetros del sistema (números enteros):
- qapps_libro_mayor_limite.max_lineas: máximo para pantalla, y también para PDF si no hay
  uno propio.
- qapps_libro_mayor_limite.max_lineas_pdf: máximo solo para PDF, opcional.
Sin estos parámetros el módulo no hace nada y el reporte es el de OCA.

Probado con account_financial_report 16.0.1.18.1.
""",
    "sequence": 150,
    "author": "Polpo ERP",
    "website": "https://polpo.uy/?utm_source=odoo_apps&utm_medium=referral&utm_campaign=qapps_libro_mayor_limite",
    "support": "info@polpo.uy",
    "category": "Accounting/Accounting",
    "version": "16.0.1.0.0",
    "license": "AGPL-3",
    "depends": ["account_financial_report"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
