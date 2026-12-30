# Copyright 2026 QEI SRL (Polpo)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import models

from .foreign_currency import CUMUL_KEY


class GeneralLedgerXslx(models.AbstractModel):
    _inherit = "report.a_f_r.report_general_ledger_xlsx"

    def write_line_from_dict(self, line_dict, report_data):
        # OCA acumula desde cero, sin el saldo inicial, suma entre si monedas
        # distintas y al agrupar por contacto sigue de un contacto al siguiente.
        if CUMUL_KEY in line_dict:
            if line_dict[CUMUL_KEY] is None:
                # Sin nombre de moneda las dos celdas quedan vacias, como en
                # pantalla y en el PDF.
                line_dict["currency_name"] = False
            else:
                line_dict["total_bal_curr"] = line_dict[CUMUL_KEY]
        return super().write_line_from_dict(line_dict, report_data)

    def write_ending_balance_from_dict(self, my_object, report_data):
        # En el total de una cuenta agrupada OCA pone lo acumulado en el periodo, sin
        # el saldo inicial.
        if "final_bal_curr" in my_object:
            my_object["final_bal_curr"] = my_object["fin_bal"]["bal_curr"]
        return super().write_ending_balance_from_dict(my_object, report_data)
