# Copyright 2026 QEI SRL (Polpo)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, models

from .foreign_currency import (
    CLOSING_CTX_KEY,
    CLOSING_KEY,
    FOREIGN_CTX_KEY,
    FOREIGN_KEY,
    OWN_KEY,
    apply_foreign_currency,
    get_closing_move_ids,
    get_foreign_initial,
)


class GeneralLedgerReport(models.AbstractModel):
    _inherit = "report.account_financial_report.general_ledger"

    def _qapps_gl_before_foreign_currency(self, res, data):
        """Corre sobre la salida de OCA antes del calculo en moneda extranjera,
        con o sin la opcion, y devuelve los inicios de ejercicio en los que el
        acumulado de las cuentas de resultado vuelve a cero. Un modulo que
        cambia el acumulado en pesos lo hace aca, para que la moneda extranjera
        se calcule sobre las lineas ya cambiadas."""
        return ()

    def _get_report_values(self, docids, data):
        foreign = data.get("foreign_currency")
        report = self
        company = self.env["res.company"].browse(data.get("company_id"))
        company = company or self.env.company
        closing_move_ids = ()
        if foreign:
            closing_move_ids = tuple(
                get_closing_move_ids(
                    self.env,
                    data.get("company_id"),
                    data["date_from"],
                    data["date_to"],
                )
            )
            report = self.with_context(
                **{
                    FOREIGN_CTX_KEY: company.currency_id.id,
                    CLOSING_CTX_KEY: closing_move_ids,
                }
            )
        res = super(GeneralLedgerReport, report)._get_report_values(docids, data)
        starts = report._qapps_gl_before_foreign_currency(res, data)
        if foreign:
            apply_foreign_currency(
                self.env, res, company.currency_id.id, closing_move_ids, starts
            )
        return res

    def _get_accounts_initial_balance(self, initial_domain_bs, initial_domain_pl):
        rows = super()._get_accounts_initial_balance(
            initial_domain_bs, initial_domain_pl
        )
        currency_id = self.env.context.get(FOREIGN_CTX_KEY)
        if currency_id:
            foreign = get_foreign_initial(self.env, initial_domain_bs, currency_id)
            foreign.update(
                get_foreign_initial(self.env, initial_domain_pl, currency_id)
            )
            for row in rows:
                row[FOREIGN_KEY] = foreign.get((row["account_id"][0],), {})
        return rows

    def _prepare_gen_ld_data(self, gl_initial_acc, domain, grouped_by):
        data = super()._prepare_gen_ld_data(gl_initial_acc, domain, grouped_by)
        currency_id = self.env.context.get(FOREIGN_CTX_KEY)
        if not currency_id:
            return data
        for account_data in data.values():
            for item in [account_data, *account_data.values()]:
                if isinstance(item, dict) and "init_bal" in item:
                    item["init_bal"][OWN_KEY] = item["init_bal"]["bal_curr"]
        for row in gl_initial_acc:
            account_data = data[row["account_id"][0]]
            account_data["init_bal"][FOREIGN_KEY] = row.get(FOREIGN_KEY, {})
            # Agrupado por impuesto OCA deja todo el saldo inicial en el grupo 0.
            if grouped_by == "taxes" and 0 in account_data:
                account_data[0]["init_bal"][FOREIGN_KEY] = row.get(FOREIGN_KEY, {})
        if grouped_by == "partners":
            foreign = get_foreign_initial(
                self.env, domain, currency_id, by_partner=True
            )
            for (account_id, partner_id), amounts in foreign.items():
                data[account_id][partner_id]["init_bal"][FOREIGN_KEY] = amounts
        return data

    @api.model
    def _calculate_centralization(self, centralized_ml, move_line, date_to):
        res = super()._calculate_centralization(centralized_ml, move_line, date_to)
        company_currency_id = self.env.context.get(FOREIGN_CTX_KEY)
        if company_currency_id:
            # La linea centralizada pierde la moneda y el asiento de los apuntes
            # que junta: se guardan aparte para poder calcular el saldo final.
            line = res[move_line["journal_id"]][move_line["date"].month]
            currency = move_line["currency_id"]
            if currency and currency[0] != company_currency_id:
                amounts = line.setdefault(FOREIGN_KEY, {})
                amounts[currency[0]] = (
                    amounts.get(currency[0], 0.0) + move_line["bal_curr"]
                )
            if move_line["entry_id"] in self.env.context.get(CLOSING_CTX_KEY, ()):
                line[CLOSING_KEY] = True
        return res
