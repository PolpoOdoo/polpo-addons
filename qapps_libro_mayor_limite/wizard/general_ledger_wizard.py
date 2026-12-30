# Copyright 2026 QEI SRL (Polpo)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import _, models
from odoo.exceptions import RedirectWarning

PARAM_MAX_LINEAS = "qapps_libro_mayor_limite.max_lineas"
PARAM_MAX_LINEAS_PDF = "qapps_libro_mayor_limite.max_lineas_pdf"
TIPOS_CON_LIMITE = ("qweb-html", "qweb-pdf")


def _con_puntos(numero):
    return "{:,}".format(numero).replace(",", ".")


class GeneralLedgerReportWizard(models.TransientModel):
    _inherit = "general.ledger.report.wizard"

    def _qapps_param_entero(self, clave):
        """Parametro del sistema como entero positivo; cualquier otra cosa es 0."""
        valor = self.env["ir.config_parameter"].sudo().get_param(clave) or "0"
        try:
            return max(int(str(valor).strip()), 0)
        except ValueError:
            return 0

    def _qapps_max_lineas(self, report_type=None):
        """Maximo de lineas para el tipo de reporte. 0 = sin limite (apagado).

        El PDF usa su propio maximo si esta configurado; si no, el general.
        """
        if report_type == "qweb-pdf":
            maximo_pdf = self._qapps_param_entero(PARAM_MAX_LINEAS_PDF)
            if maximo_pdf:
                return maximo_pdf
        return self._qapps_param_entero(PARAM_MAX_LINEAS)

    def _qapps_contar_lineas(self):
        """Lineas del periodo con los mismos filtros que usa el reporte."""
        self.ensure_one()
        data = self._prepare_report_data()
        report = self.env["report.account_financial_report.general_ledger"]
        domain = report._get_period_domain(
            data["account_ids"],
            data["partner_ids"],
            data["company_id"],
            data["only_posted_moves"],
            data["date_to"],
            data["date_from"],
            data["cost_center_ids"],
        )
        if data["domain"]:
            domain += data["domain"]
        return self.env["account.move.line"].search_count(domain)

    def _qapps_mensaje_limite(self, report_type, lineas, maximo):
        valores = {"lineas": _con_puntos(lineas), "maximo": _con_puntos(maximo)}
        if report_type == "qweb-pdf":
            texto = _(
                "Este libro mayor tiene %(lineas)s líneas y en PDF el máximo es "
                "%(maximo)s: con más líneas el sistema se queda sin memoria. Se "
                "puede descargar el Excel, que no tiene ese límite, o acotar las "
                "fechas o las cuentas."
            )
        else:
            texto = _(
                "Este libro mayor tiene %(lineas)s líneas y en pantalla el máximo "
                "es %(maximo)s: con más líneas el sistema se queda sin memoria. Se "
                "puede descargar el Excel, que no tiene ese límite, o acotar las "
                "fechas o las cuentas."
            )
        return texto % valores

    def _print_report(self, report_type):
        self.ensure_one()
        if report_type in TIPOS_CON_LIMITE:
            maximo = self._qapps_max_lineas(report_type)
            if maximo:
                lineas = self._qapps_contar_lineas()
                if lineas > maximo:
                    raise RedirectWarning(
                        self._qapps_mensaje_limite(report_type, lineas, maximo),
                        self.button_export_xlsx(),
                        _("Descargar Excel"),
                    )
        return super()._print_report(report_type)
