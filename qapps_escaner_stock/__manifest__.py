{
    "name": "Scan to Verify Deliveries and Receipts / Verificación de Entregas y Recepciones con Escáner",
    "summary": "A handheld screen to check a delivery or a receipt by scanning, and to process only what was checked. / Pantalla para controlar con el escáner los artículos de una entrega o recepción y procesar solo lo controlado.",
    "description": """
What it does:
A screen made for a handheld with a barcode scanner that types like a keyboard. The
operator scans the number of the delivery or receipt, or of its order, and then the
products. The screen shows what was ordered, scanned and pending, and warns with color
and sound when the product does not belong or the quantity is exceeded.

What was scanned is kept in a separate field of the stock move, in the unit of measure
of the product. The button "Pasar lo controlado" sets it as the quantity of the
operation, and validating in Odoo offers the usual backorder for what is missing. An
operation with checked products is not validated with more of them than what was
checked. The products that were not scanned can still be entered by hand.

Configuration:
None. It requires the barcode or the internal reference filled in on the products. It is
opened from Inventory > Operations > "Verificar con escáner". User interface in Spanish.

[ES] Versión en español:

Qué hace:
Una pantalla pensada para un colector con lector de códigos que escribe como teclado. El
operario escanea el número de la entrega o recepción, o el de su pedido, y después los
artículos. La pantalla muestra lo pedido, lo escaneado y lo pendiente, y avisa con color
y sonido cuando el artículo no corresponde o se pasa de la cantidad.

Lo escaneado queda en un campo propio del movimiento, en la unidad de medida del
producto. El botón "Pasar lo controlado" lo pone como cantidad de la operación y, al
validar en Odoo, lo que falta puede quedar pendiente. Una operación con artículos
controlados no se valida procesando de esos artículos más de lo controlado. Lo no
escaneado se puede seguir cargando a mano.

Configuración:
Sin configuración propia. Requiere el código de barras o la referencia interna en los
productos. Se abre desde Inventario > Operaciones > "Verificar con escáner".
""",
    "sequence": 150,
    "author": "Polpo ERP",
    "website": "https://polpo.uy/modulos-odoo-comunidad?utm_source=odoo_apps&utm_medium=referral&utm_campaign=qapps_escaner_stock",
    "support": "info@polpo.uy",
    "category": "Inventory/Inventory",
    "version": "17.0.1.0.2",
    "license": "LGPL-3",
    "depends": ["stock"],
    "data": [
        "views/stock_picking_views.xml",
        "views/escaner_menu.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "qapps_escaner_stock/static/src/escaner/escaner.js",
            "qapps_escaner_stock/static/src/escaner/escaner.xml",
            "qapps_escaner_stock/static/src/escaner/escaner.scss",
        ],
    },
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
