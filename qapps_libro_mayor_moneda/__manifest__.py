# Copyright 2026 QEI SRL (Polpo)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    "name": "General Ledger: Foreign Currency Balances / Libro Mayor: Saldos en Moneda Extranjera",
    "summary": "Foreign currency opening, cumulated and ending balances in the OCA general ledger and trial balance, without mixing company currency amounts. / Saldos en moneda extranjera del libro mayor y del balance de sumas y saldos de OCA, sin mezclar la moneda de la compañía.",
    "description": """
What it does:
Completes the foreign currency columns of the OCA general ledger and trial balance
(account_financial_report) on screen, PDF and Excel.

General ledger:
- The accounts with their own foreign currency show the opening balance in that
  currency, and the cumulated and ending balances start from it.
- The accounts without a foreign currency show the opening, cumulated and ending
  balances of their foreign currency items only. With more than one foreign currency
  there is no single balance: the opening and ending cells stay empty and each line keeps
  the cumulated balance of its own currency.
- If account_fiscal_year_closing is installed, the cumulated balance of those accounts
  starts again from zero after the closing of the fiscal year.

Trial balance:
- The accounts without a foreign currency show the foreign currency columns when their
  opening and ending balances come entirely from items in one foreign currency. If they
  mix company currency or another currency, the cells stay empty.
- Grouped by analytic account, those accounts show no foreign currency amounts.

It only changes how the reports are shown: no journal entry is modified. Without the
foreign currency option, the reports are the OCA ones.

Configuration:
None. Tested with account_financial_report 16.0.1.18.1.

[ES] Versión en español:

Qué hace:
Completa las columnas en moneda extranjera del libro mayor y del balance de sumas y
saldos de OCA (account_financial_report) en pantalla, PDF y Excel.

Libro mayor:
- Las cuentas con moneda extranjera propia muestran el saldo inicial en esa moneda, y el
  acumulado y el final parten de él.
- Las cuentas sin moneda extranjera muestran el saldo inicial, el acumulado y el final
  solo de sus apuntes en moneda extranjera. Con más de una moneda extranjera no hay un
  único saldo: las celdas de inicial y final quedan vacías y cada línea conserva el
  acumulado de su moneda.
- Si account_fiscal_year_closing está instalado, el acumulado de esas cuentas vuelve a
  empezar de cero después del cierre de ejercicio.

Balance de sumas y saldos:
- Las cuentas sin moneda extranjera muestran esas columnas cuando el saldo inicial y el
  final salen enteros de apuntes en una misma moneda extranjera. Si juntan la moneda de la
  compañía u otra moneda, las celdas quedan vacías.
- Agrupado por cuenta analítica, esas cuentas no muestran moneda extranjera.

Es solo presentación: no modifica ningún asiento. Sin la opción de mostrar moneda
extranjera, los reportes son los de OCA.

Configuración:
Sin configuración propia. Probado con account_financial_report 16.0.1.18.1.
""",
    "sequence": 150,
    "author": "Polpo ERP",
    "website": "https://polpo.uy/modulos-odoo-comunidad?utm_source=odoo_apps&utm_medium=referral&utm_campaign=qapps_libro_mayor_moneda",
    "support": "info@polpo.uy",
    "category": "Accounting/Accounting",
    "version": "16.0.1.0.1",
    "license": "AGPL-3",
    "depends": ["account_financial_report"],
    "data": [
        "views/report_general_ledger_templates.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
