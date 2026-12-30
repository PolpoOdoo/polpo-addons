# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import fields, models

ESTADOS_CERRADOS = ("done", "cancel")


class QappsSaleOrder(models.Model):
    _inherit = "sale.order"

    nota_entrega = fields.Text(
        string="Notas de entrega",
        help="Se copia a las órdenes de entrega del pedido y sale impresa en la "
        "orden de entrega. No es la nota interna, que solo se imprime en la hoja "
        "de operaciones.",
    )

    def write(self, vals):
        res = super().write(vals)
        if "nota_entrega" in vals:
            for orden in self:
                orden._qapps_propagar_nota_entrega()
        return res

    def _qapps_propagar_nota_entrega(self):
        """Copia la nota a las entregas que todavia se pueden tocar.

        La nota se escribe o se corrige despues de confirmar mas veces de las que
        uno esperaria: sin esto solo la verian las entregas creadas a partir de ese
        momento. Las entregas hechas y las canceladas no se tocan, son
        documentos cerrados.
        """
        self.ensure_one()
        pendientes = self.picking_ids.filtered(
            lambda picking: picking.state not in ESTADOS_CERRADOS
        )
        if pendientes:
            pendientes.nota_entrega = self.nota_entrega
