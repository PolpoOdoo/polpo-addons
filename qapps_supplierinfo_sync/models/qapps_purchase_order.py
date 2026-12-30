# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import models
from odoo.tools import float_compare


class QappsPurchaseOrder(models.Model):
    _inherit = "purchase.order"

    def _add_supplier_to_product(self):
        """Deja la tarifa del proveedor alineada con la ultima compra confirmada.

        El core crea la tarifa una sola vez —la primera compra de ese producto a
        ese proveedor— y no la vuelve a mirar nunca: ni el precio ni la moneda.
        La moneda sale de la "Moneda de Proveedor" del contacto y, cuando esta
        vacia, usa la de la compañia convirtiendo el precio: asi es como quedan
        las tarifas en pesos con un precio viejo congelado, que despues alimentan
        el precio sugerido de las ordenes nuevas.

        La moneda del proveedor se sincroniza ANTES del super a proposito: el
        core la lee para elegir la moneda de la tarifa que crea, con lo cual la
        conversion pasa a ser la identidad y la tarifa nueva nace con el precio
        de la orden tal cual. Al volver se actualizan las tarifas que ya
        existian, que son las que el core saltea porque el proveedor ya figuraba
        en el producto.
        """
        for orden in self:
            orden._qapps_sincronizar_moneda_proveedor()
            # La compañia de la orden va al contexto: el core lee de ahi la
            # "Moneda de Proveedor" (env.company, no la de la orden) y es la que
            # le pone por defecto a la tarifa que crea. En una base multi
            # compañia, sin esto la tarifa nace colgada de la compañia activa.
            super(
                QappsPurchaseOrder, orden.with_company(orden.company_id)
            )._add_supplier_to_product()
            orden._qapps_sincronizar_tarifas()

    def _qapps_partner_tarifa(self):
        """El core cuelga la tarifa de la empresa madre, no del contacto."""
        self.ensure_one()
        return self.partner_id.parent_id or self.partner_id

    def _qapps_sincronizar_moneda_proveedor(self):
        """La moneda de la ultima compra queda como moneda por defecto del proveedor.

        El campo es por compañia: se escribe en la de la orden y no toca a las
        demas. Se usa sudo por el mismo motivo por el que el core sudea la
        creacion de la tarifa: quien confirma una compra no tiene por que poder
        editar la ficha del proveedor.
        """
        self.ensure_one()
        if not self.currency_id:
            return
        partner = self._qapps_partner_tarifa().sudo().with_company(self.company_id)
        if partner.property_purchase_currency_id != self.currency_id:
            partner.property_purchase_currency_id = self.currency_id

    def _qapps_sincronizar_tarifas(self):
        """Escribe el precio y la moneda de la orden en la tarifa de cada linea.

        Las tarifas vienen con sudo, como la creacion del core: el permiso de
        compras no incluye escribir en el catalogo.
        """
        self.ensure_one()
        precision = self.env["decimal.precision"].precision_get("Product Price")
        for linea in self.order_line:
            if linea.display_type or not linea.product_id:
                continue
            precio = linea._qapps_precio_de_tarifa()
            for tarifa in linea._qapps_tarifas_de_la_linea():
                vals = {}
                if tarifa.currency_id != self.currency_id:
                    vals["currency_id"] = self.currency_id.id
                if float_compare(tarifa.price, precio, precision_digits=precision):
                    vals["price"] = precio
                if vals:
                    tarifa.write(vals)


class QappsPurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    def _qapps_precio_de_tarifa(self):
        """Precio unitario de la linea en la unidad de compra de la plantilla.

        La tarifa siempre se expresa en ``uom_po_id``, que puede no ser la unidad
        con la que se compro.
        """
        self.ensure_one()
        plantilla = self.product_id.product_tmpl_id
        precio = self.price_unit
        if plantilla.uom_po_id and plantilla.uom_po_id != self.product_uom:
            precio = self.product_uom._compute_price(precio, plantilla.uom_po_id)
        return precio

    def _qapps_tarifas_de_la_linea(self):
        """Tarifa del proveedor que corresponde a lo que se compro en la linea.

        Las que valen son las mismas que mira el core al sugerir el precio
        (_get_filtered_sellers): proveedor, compañia, vigencia, variante y
        cantidad minima en la unidad de compra. De esas, la de la variante
        comprada gana sobre la de la plantilla, y entre las escalas de cantidad
        vale la mas alta que la linea alcanza. Las demas no se tocan.

        La escala no se elige por el precio mas bajo, que es como desempata el
        core: aca el precio es justo lo que puede estar viejo o en otra moneda.
        Devuelve mas de una solo si la misma escala esta cargada dos veces, por
        ejemplo una para la compañia y otra compartida.
        """
        self.ensure_one()
        orden = self.order_id
        producto = self.product_id.sudo().with_company(self.company_id)
        tarifas = producto._get_filtered_sellers(
            partner_id=orden.partner_id,
            quantity=self.product_qty,
            date=orden.date_order and orden.date_order.date(),
            uom_id=self.product_uom,
            params=self._get_select_sellers_params(),
        )
        # Igual que el core: si hay tarifas del contacto y de la empresa madre,
        # valen las del primero.
        tarifas = tarifas.filtered(lambda t: t.partner_id == tarifas[0].partner_id)
        tarifas = tarifas.filtered("product_id") or tarifas
        escala = max(tarifas.mapped("min_qty"), default=0.0)
        return tarifas.filtered(lambda t: t.min_qty == escala)
