# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import fields, models


class QappsStockPicking(models.Model):
    _inherit = "stock.picking"

    nota_entrega = fields.Text(
        string="Notas de entrega",
        help="Viene del pedido de venta y sale impresa en la orden de entrega. "
        "Es distinta de la nota interna, que solo sale en la hoja de operaciones.",
    )
