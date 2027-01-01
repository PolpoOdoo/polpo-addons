{
    "name": "Work Order Assignment / Asignación de Órdenes de Trabajo",
    "summary": "Plan which operator does each work order, so that everyone finds their own tasks before starting them. / Operario asignado por orden de trabajo y filtro Mis órdenes de trabajo.",
    "description": """
What it does:
In Odoo Community a work order only shows who worked on it after time has been
recorded. This module adds an "Asignado a" (assigned to) field to the work order: the
operator planned for that task, independent from the responsible of the manufacturing
order. It is shown in the work order list, also inside the manufacturing order, in the
form and on the kanban card. The search adds the filters "Mis órdenes de trabajo" (my
work orders) and "Sin asignar" (unassigned), and grouping by operator.

Scope:
It does not change permissions, access rules or time tracking: start, pause and finish
are still recorded under the user who does them. It does not hide the tasks of others
and it does not send notifications.

Edition:
Meant for Odoo Community. Odoo Enterprise has its own operator assignment in Shop
Floor.

Configuration:
None. It requires work orders enabled in Manufacturing. User interface in Spanish.

[ES] Versión en español:

Qué hace:
En Odoo Community, en una orden de trabajo solo se sabe quién trabajó después de que
registró tiempo. Este módulo agrega a la orden de trabajo el campo "Asignado a": el
operario planificado para esa tarea, independiente del responsable de la orden de
fabricación. Se ve en la lista de órdenes de trabajo, también dentro de la orden de
fabricación, en el formulario y en la tarjeta del kanban. La búsqueda suma los filtros
"Mis órdenes de trabajo" y "Sin asignar", y la agrupación por operario.

Alcance:
No cambia permisos, reglas de acceso ni el registro de tiempos: iniciar, pausar y
terminar siguen quedando a nombre de quien ejecuta. No oculta las tareas ajenas ni manda
notificaciones.

Edición:
Pensado para Odoo Community. Odoo Enterprise trae su propia asignación de operarios en
Taller.

Configuración:
Sin configuración propia. Requiere las órdenes de trabajo activadas en Fabricación.
""",
    "sequence": 150,
    "author": "Polpo ERP",
    "website": "https://polpo.uy/modulos-odoo-comunidad?utm_source=odoo_apps&utm_medium=referral&utm_campaign=qapps_mrp_workorder_asignacion",
    "support": "info@polpo.uy",
    "category": "Manufacturing/Manufacturing",
    "version": "17.0.1.0.1",
    "license": "LGPL-3",
    "depends": ["mrp"],
    "data": [
        "views/mrp_workorder_views.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
