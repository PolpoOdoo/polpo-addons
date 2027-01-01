{
    "name": "Confidential Journals / Diarios Confidenciales",
    "summary": "Mark a journal as confidential and its entries, payments, statements and analytic lines are only visible to authorized users. / Marca un diario como confidencial para que solo lo vean los usuarios autorizados.",
    "description": """
What it does:
Adds a "Confidencial" checkbox to the accounting journal. The entries of a
confidential journal and everything that comes from them (journal items, analytic
lines, payments, bank statements, invoice analysis) are only visible to the users
with the new permission "Ver diarios confidenciales". The others do not see them in
lists, searches, direct links or reports that read with the permissions of the user,
and the card of that journal on the accounting dashboard shows no amounts.

Off by default:
While no journal is marked, the access rules of the module are inactive and the
database works as it does without it. They are turned on when the first journal is
marked and turned off when the last one is unmarked.

Before you turn it on:
- Complete accounting reports have to be issued by someone with the permission: for
  the others the confidential entries are not added up.
- Without the permission it is not possible to record entries or payments in a
  confidential journal, or to reconcile its items.
- An invoice that the user can see still shows the payment it received, even if the
  payment is in a confidential journal.
- Only users with the permission can mark or unmark a journal. A system administrator
  can grant the permission to themselves.

Configuration:
Grant "Ver diarios confidenciales" in the user form, then tick "Confidencial" in the
journal. User interface in Spanish.

[ES] Versión en español:

Qué hace:
Agrega la casilla "Confidencial" en el diario contable. Los asientos de un diario
confidencial y todo lo que sale de ellos (apuntes, líneas analíticas, pagos,
extractos, análisis de facturas) solo los ven los usuarios con el permiso nuevo "Ver
diarios confidenciales". El resto no los ve en listas, búsquedas, enlaces directos ni
informes que lean con los permisos del usuario, y la tarjeta de ese diario en el
tablero de contabilidad no muestra importes.

Apagado por defecto:
Mientras ningún diario esté marcado, las reglas de acceso del módulo quedan inactivas
y la base funciona igual que sin él. Se activan al marcar el primer diario y se
desactivan al desmarcar el último.

Antes de activarlo:
- Los informes contables completos los tiene que emitir alguien con el permiso: para
  el resto, los asientos confidenciales no suman.
- Sin el permiso no se pueden registrar asientos ni pagos en un diario confidencial,
  ni conciliar sus apuntes.
- Una factura que el usuario puede ver sigue mostrando el pago que recibió, aunque el
  pago esté en un diario confidencial.
- Solo quien tiene el permiso puede marcar o desmarcar un diario. Un administrador del
  sistema se puede dar el permiso a sí mismo.

Configuración:
Dar el permiso "Ver diarios confidenciales" en la ficha del usuario y después marcar
"Confidencial" en el diario.
""",
    "sequence": 150,
    "author": "Polpo ERP",
    "website": "https://polpo.uy/modulos-odoo-comunidad?utm_source=odoo_apps&utm_medium=referral&utm_campaign=qapps_diario_confidencial",
    "support": "info@polpo.uy",
    "category": "Accounting/Accounting",
    "version": "17.0.1.0.1",
    "license": "LGPL-3",
    "depends": ["account"],
    "data": [
        "security/security.xml",
        "views/account_journal_views.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
