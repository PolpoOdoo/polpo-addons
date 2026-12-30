# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import _, api, fields, models
from odoo.exceptions import AccessError

GRUPO = "qapps_diario_confidencial.group_diario_confidencial"
REGLAS = (
    "qapps_diario_confidencial.regla_asiento_diario_confidencial",
    "qapps_diario_confidencial.regla_apunte_diario_confidencial",
    "qapps_diario_confidencial.regla_analitica_diario_confidencial",
    "qapps_diario_confidencial.regla_pago_diario_confidencial",
    "qapps_diario_confidencial.regla_extracto_diario_confidencial",
    "qapps_diario_confidencial.regla_linea_extracto_diario_confidencial",
    "qapps_diario_confidencial.regla_analisis_facturas_diario_confidencial",
)


class AccountJournal(models.Model):
    _inherit = "account.journal"

    confidencial = fields.Boolean(
        help="Los asientos de este diario, sus apuntes, pagos, extractos y líneas "
        "analíticas solo los ven los usuarios con el permiso Ver diarios "
        "confidenciales, también en los informes. Quien emite los informes contables "
        "completos tiene que tener ese permiso, y solo quien lo tiene puede cambiar "
        "esta casilla.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        diarios = super().create(vals_list)
        if any(diarios.mapped("confidencial")):
            self._exigir_permiso_confidencial()
            self._sincronizar_reglas_confidencial()
        return diarios

    def write(self, vals):
        cambia = "confidencial" in vals and any(
            diario.confidencial != bool(vals["confidencial"]) for diario in self
        )
        if cambia:
            self._exigir_permiso_confidencial()
        res = super().write(vals)
        if cambia:
            self._sincronizar_reglas_confidencial()
        return res

    def unlink(self):
        habia = any(self.mapped("confidencial"))
        res = super().unlink()
        if habia:
            self._sincronizar_reglas_confidencial()
        return res

    @api.model
    def _puede_ver_confidenciales(self):
        return self.env.su or self.env.user.has_group(GRUPO)

    @api.model
    def _exigir_permiso_confidencial(self):
        """Desmarcar un diario equivale a leerlo: sin el permiso no se cambia. El
        superusuario (instalar, actualizar, cargar datos) no pasa por el control."""
        if not self._puede_ver_confidenciales():
            raise AccessError(
                _(
                    "Solo un usuario con el permiso Ver diarios confidenciales puede "
                    "marcar o desmarcar un diario como confidencial."
                )
            )

    @api.model
    def _sincronizar_reglas_confidencial(self):
        """Activa las reglas de acceso solo si hay algun diario confidencial (archivados
        incluidos). Con ninguno marcado quedan inactivas y no agregan ningun filtro."""
        hay = bool(
            self.sudo()
            .with_context(active_test=False)
            .search_count([("confidencial", "=", True)], limit=1)
        )
        reglas = self.env["ir.rule"].sudo().with_context(active_test=False)
        for xmlid in REGLAS:
            reglas |= self.env.ref(xmlid).sudo()
        a_cambiar = reglas.filtered(lambda r: r.active != hay)
        if a_cambiar:
            a_cambiar.write({"active": hay})
        return hay
