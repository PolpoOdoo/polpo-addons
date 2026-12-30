# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).
from odoo import fields, models


class MrpWorkorder(models.Model):
    _inherit = "mrp.workorder"

    assigned_user_id = fields.Many2one(
        "res.users",
        string="Asignado a",
        index=True,
        domain="[('share', '=', False)]",
        help="Operario planificado para esta tarea. Es independiente del "
        "responsable de la fabricación y no cambia quién registra el tiempo: "
        "iniciar, pausar y terminar quedan a nombre de quien ejecuta.",
    )
