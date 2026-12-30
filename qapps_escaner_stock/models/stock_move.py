# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import fields, models


class StockMove(models.Model):
    _inherit = "stock.move"

    escaner_cantidad = fields.Float(
        string="Controlado",
        digits="Product Unit of Measure",
        copy=False,
        readonly=True,
        help="Cantidad controlada con el escáner, en la unidad de medida del producto. "
        "Al validar, de un artículo controlado no se procesa más de lo controlado.",
    )
    escaner_aplicado = fields.Boolean(
        string="Cantidad pasada del escáner",
        copy=False,
        readonly=True,
        help="La cantidad a procesar salió de «Pasar lo controlado». Reiniciar el control no "
        "la borra, así que hasta volver a pasar lo controlado no se procesa más de lo "
        "controlado.",
    )
