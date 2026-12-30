# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

import json

from odoo import models


class AccountJournal(models.Model):
    """El tablero de contabilidad calcula los importes de cada diario con SQL directo,
    que no pasa por las reglas de acceso, y lee el ultimo extracto, que si pasa. Para
    quien no tiene el permiso, la tarjeta de un diario confidencial queda sin importes."""

    _inherit = "account.journal"

    def _confidenciales_ocultos(self):
        if self._puede_ver_confidenciales():
            return self.browse()
        return self.filtered("confidencial")

    def _get_journal_dashboard_data_batched(self):
        ocultos = self._confidenciales_ocultos()
        datos = super(AccountJournal, self - ocultos)._get_journal_dashboard_data_batched()
        for diario in ocultos:
            compania = diario.company_id.sudo()
            datos[diario.id] = {
                "currency_id": diario.currency_id.id or compania.currency_id.id,
                "show_company": len(self.env.companies) > 1 or compania != self.env.company,
            }
        return datos

    def _get_journal_dashboard_bank_running_balance(self):
        saldos = super()._get_journal_dashboard_bank_running_balance()
        for diario in self._confidenciales_ocultos():
            saldos[diario.id] = (False, 0.0)
        return saldos

    def _compute_last_bank_statement(self):
        res = super()._compute_last_bank_statement()
        self._confidenciales_ocultos().last_statement_id = False
        return res

    def _get_bank_cash_graph_data(self):
        return self._graficos_sin_confidenciales(super()._get_bank_cash_graph_data())

    def _get_sale_purchase_graph_data(self):
        return self._graficos_sin_confidenciales(super()._get_sale_purchase_graph_data())

    def _graficos_sin_confidenciales(self, graficos):
        for diario in self._confidenciales_ocultos():
            graficos[diario.id] = [
                dict(serie, values=[], title="", key="", is_sample_data=True)
                for serie in graficos[diario.id]
            ]
        return graficos

    def _get_json_activity_data(self):
        res = super()._get_json_activity_data()
        self._confidenciales_ocultos().json_activity_data = json.dumps({"activities": []})
        return res
