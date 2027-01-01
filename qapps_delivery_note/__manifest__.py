{
    "name": "Delivery Instructions on Sales Orders / Notas de Entrega del Pedido",
    "summary": "Write the delivery instructions once on the sales order: they reach every pending delivery and are printed on the delivery slip. / Instrucciones escritas en el pedido de venta que llegan a la orden de entrega y salen impresas.",
    "description": """
What it does:
Odoo has no way for an instruction written on the sales order to reach whoever
prepares and delivers the goods: the note on the delivery is internal and is only
printed on the picking operations sheet. This module adds a "Notas de entrega"
(delivery instructions) field to the sales order. What is written there is copied
to the deliveries of the order and printed on the delivery slip.

Scope:
The text is copied to the pending deliveries, also when it is written or corrected
after confirming the order. Deliveries already done or cancelled do not change.
It is a separate field: it never overwrites the internal note of the delivery.

Configuration:
None. User interface in Spanish.

[ES] Versión en español:

Qué hace:
Odoo no tiene forma de que una instrucción escrita en el pedido de venta llegue a
quien prepara y entrega la mercadería: la nota de la entrega es interna y solo se
imprime en la hoja de operaciones. Este módulo agrega el campo "Notas de entrega"
en el pedido de venta. Lo que se escribe ahí se copia a las entregas del pedido y
sale impreso en la orden de entrega.

Alcance:
El texto se copia a las entregas pendientes, también si se escribe o se corrige
después de confirmar el pedido. Las entregas hechas y las canceladas no cambian.
Es un campo propio: no pisa la nota interna de la entrega.

Configuración:
Sin configuración propia.
""",
    "sequence": 150,
    "author": "Polpo ERP",
    "website": "https://polpo.uy/modulos-odoo-comunidad?utm_source=odoo_apps&utm_medium=referral&utm_campaign=qapps_delivery_note",
    "support": "info@polpo.uy",
    "category": "Inventory",
    "version": "16.0.1.0.1",
    "license": "LGPL-3",
    "depends": ["sale_stock"],
    "data": [
        "views/qapps_sale_order_views.xml",
        "views/qapps_stock_picking_views.xml",
        "report/qapps_report_delivery_document.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
