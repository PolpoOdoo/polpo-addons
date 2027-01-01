{
    "name": "Vendor Pricelist Sync from Last Purchase / Tarifas de Proveedor según la Última Compra",
    "summary": "Keeps the vendor pricelist on the price and currency of the last confirmed purchase, by variant and quantity break. / La tarifa del proveedor queda con el precio y la moneda de la última compra confirmada.",
    "description": """
What it does:
Odoo creates the vendor price of a product only once, the first time it is bought
from that vendor, and never updates it again. If the vendor has no purchase
currency, the price is converted into the company currency at that day's rate. The
result is an old, frozen price that keeps being suggested on new purchase orders.

From the moment it is installed, confirming a purchase order writes the price and
the currency of that order, with no conversion, on the vendor price that matches
each line, and sets the currency of the order as the purchase currency of the
vendor for the company of the order.

Variants and quantity breaks:
Only the price that matches the line changes: the one of the variant that was
bought or, if there is none, the one of the product; and the highest quantity break
the line reaches, in the purchase unit of measure. The other prices stay the same.
If no price applies to the quantity or the date, nothing changes.

Wizard for old prices:
Purchase > Configuration > "Sincronizar tarifas de proveedor" recalculates the
prices from the last confirmed purchase of each one, with a preview before writing.
It can also fill in the purchase currency of the vendors that have none.

Configuration:
None. User interface in Spanish.

[ES] Versión en español:

Qué hace:
Odoo crea la tarifa de un proveedor una sola vez, la primera vez que se le compra
ese producto, y no la vuelve a actualizar. Si el proveedor no tiene moneda de
compra, además convierte el precio a la moneda de la compañía con la cotización de
ese día. El resultado es un precio viejo y congelado que se sigue sugiriendo en las
órdenes de compra nuevas.

Desde que se instala, al confirmar una orden de compra este módulo escribe el precio
y la moneda de esa orden, sin convertir, en la tarifa que corresponde a cada línea, y
deja la moneda de la orden como moneda de compra del proveedor en la compañía de la
orden.

Variantes y escalas de cantidad:
Solo cambia la tarifa que corresponde a la línea: la de la variante comprada o, si no
hay, la del producto; y la escala de cantidad más alta que la línea alcanza, en la
unidad de compra. Las demás tarifas quedan igual. Si ninguna tarifa aplica a la
cantidad o a la fecha, no cambia nada.

Asistente para los precios viejos:
Compra > Configuración > "Sincronizar tarifas de proveedor" recalcula las tarifas
desde la última compra confirmada que corresponde a cada una, con vista previa antes
de escribir. También puede completar la moneda de compra de los proveedores que no
la tienen.

Configuración:
Sin configuración propia.
""",
    "sequence": 150,
    "author": "Polpo ERP",
    "website": "https://polpo.uy/modulos-odoo-comunidad?utm_source=odoo_apps&utm_medium=referral&utm_campaign=qapps_supplierinfo_sync",
    "support": "info@polpo.uy",
    "category": "Inventory/Purchase",
    "version": "16.0.1.0.1",
    "license": "LGPL-3",
    "depends": ["purchase"],
    "data": [
        "security/ir.model.access.csv",
        "wizard/qapps_supplierinfo_sync_views.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
