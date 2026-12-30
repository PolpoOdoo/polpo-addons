# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import models


class QappsStockMove(models.Model):
    _inherit = "stock.move"

    def _get_new_picking_values(self):
        """La entrega nace con la nota del pedido que la origino.

        Es el unico punto por donde pasan todas las entregas creadas desde un
        movimiento, sea cual sea la ruta: entrega directa o en varios pasos.
        """
        vals = super()._get_new_picking_values()
        nota = self._qapps_nota_entrega()
        if nota:
            vals["nota_entrega"] = nota
        return vals

    def _qapps_nota_entrega(self):
        """La nota del pedido de los movimientos que se agrupan en la entrega."""
        for movimiento in self:
            nota = movimiento.sale_line_id.order_id.nota_entrega
            if nota:
                return nota
        return False
