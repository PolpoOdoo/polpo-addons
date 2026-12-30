# Copyright 2026 QEI SRL (Polpo)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
"""Columnas en moneda extranjera del balance de sumas y saldos.

OCA muestra la suma de amount_currency de todos los apuntes de la cuenta, que en
los que estan en la moneda de la compania trae pesos, y solo si la cuenta tiene
una moneda definida. Aca una cuenta sin moneda extranjera definida muestra esas
columnas cuando su saldo inicial y su saldo final salen enteros de apuntes en
una misma moneda extranjera. Si alguno junta pesos u otra moneda, un importe
seria un saldo parcial y las celdas quedan vacias. Es solo presentacion."""

from odoo import models
from odoo.osv import expression

from .foreign_currency import has_closings


def get_balances_by_currency(env, domain, company_currency_id, by_partner=False):
    """{cuenta: {contacto: {moneda: importe}}} de los apuntes del dominio, con
    la moneda de la compania incluida. Sin by_partner el contacto es 0, igual
    que los apuntes sin contacto en el reporte de OCA.

    Lo anterior al ultimo cierre de ejercicio queda saldado y no se cuenta: el
    cierre cancela esas cuentas en pesos, sin importe en moneda extranjera. Se
    busca con la misma agrupacion que el saldo, asi que los dos se cortan en los
    mismos casos."""
    groupby = ["account_id"] + (["partner_id"] if by_partner else [])
    line_model = env["account.move.line"]

    def key_of(row):
        partner = by_partner and row["partner_id"]
        return row["account_id"][0], partner[0] if partner else 0

    closings = {}
    if has_closings(env):
        closings = {
            key_of(row): row["date"]
            for row in line_model.read_group(
                domain + [("move_id.closing_type", "=", "closing")],
                ["date:max"],
                groupby,
                lazy=False,
            )
        }
    # Un apunte en pesos de importe cero no aporta al saldo ni lo mezcla.
    domain = domain + [
        "|",
        ("currency_id", "!=", company_currency_id),
        ("balance", "!=", 0),
    ]
    result = {}
    for closing_date in {None, *closings.values()}:
        after_closing = [("date", ">", closing_date)] if closing_date else []
        for row in line_model.read_group(
            domain + after_closing,
            ["amount_currency:sum"],
            groupby + ["currency_id"],
            lazy=False,
        ):
            key = key_of(row)
            if closings.get(key) == closing_date:
                account_id, partner_id = key
                amounts = result.setdefault(account_id, {}).setdefault(partner_id, {})
                amounts[row["currency_id"][0]] = row["amount_currency"]
    return result


def sum_currency(rows, currency_id):
    return round(sum(row.get(currency_id, 0.0) for row in rows), 2)


class TrialBalanceReport(models.AbstractModel):
    _inherit = "report.account_financial_report.trial_balance"

    def _get_report_values(self, docids, data):
        res = super()._get_report_values(docids, data)
        if data.get("foreign_currency"):
            self._qapps_tb_apply_foreign_currency(res, data)
        return res

    def _qapps_tb_domains(self, data):
        """Dominios del saldo inicial y del saldo final, armados con los de OCA
        para respetar los filtros y lo que otro modulo cambie en ellos."""
        filters = (
            data["account_ids"],
            data["journal_ids"],
            data["partner_ids"],
            data["company_id"],
        )
        options = (data["only_posted_moves"], data["show_partner_details"])
        date_from = data["date_from"]
        initial = expression.OR(
            [
                self._get_initial_balances_bs_ml_domain(*filters, date_from, *options),
                self._get_initial_balances_pl_ml_domain(
                    *filters, date_from, *options, data["fy_start_date"]
                ),
            ]
        )
        period = self._get_period_ml_domain(
            *filters, data["date_to"], date_from, *options
        )
        return initial, expression.OR([initial, period])

    def _qapps_tb_apply_foreign_currency(self, res, data):
        """Aplica las columnas en moneda extranjera sobre la salida de OCA, en el
        lugar. Las cuentas con moneda extranjera definida no cambian."""
        company = self.env["res.company"].browse(data["company_id"])
        company_currency_id = (company or self.env.company).currency_id.id
        by_partner = data["show_partner_details"]
        initial_all, final_all = (
            get_balances_by_currency(self.env, domain, company_currency_id, by_partner)
            for domain in self._qapps_tb_domains(data)
        )
        without_own_currency = set()
        for account_id, account in res["accounts_data"].items():
            if account["currency_id"] not in (False, company_currency_id):
                continue
            without_own_currency.add(account_id)
            initial = initial_all.get(account_id, {})
            final = final_all.get(account_id, {})
            currency_ids = {
                currency_id
                for amounts in [*initial.values(), *final.values()]
                for currency_id in amounts
            }
            currency_id = currency_ids.pop() if len(currency_ids) == 1 else False
            if currency_id == company_currency_id:
                currency_id = False
            currency = {
                "currency_id": currency_id,
                "currency_name": self.env["res.currency"].browse(currency_id).name
                if currency_id
                else False,
            }

            total = res["total_amount"][account_id]
            values = {
                "initial_currency_balance": sum_currency(initial.values(), currency_id),
                "ending_currency_balance": sum_currency(final.values(), currency_id),
            }
            # trial_balance lista los mismos diccionarios de accounts_data.
            account.update(currency)
            total.update(values)
            if not by_partner:
                account.update(values)
                continue
            total.update(currency)
            for partner_id, partner_total in total.items():
                if isinstance(partner_id, int):
                    partner_total.update(
                        initial_currency_balance=sum_currency(
                            [initial.get(partner_id, {})], currency_id
                        ),
                        ending_currency_balance=sum_currency(
                            [final.get(partner_id, {})], currency_id
                        ),
                    )
        # Agrupado por cuenta analitica OCA reparte el mismo importe mezclado entre
        # los grupos: ahi estas cuentas no muestran moneda extranjera.
        for group in res.get("trial_balance_grouped") or []:
            for item in group["account_data"]:
                if item["id"] in without_own_currency:
                    item.update(
                        currency_id=False,
                        currency_name=False,
                        initial_currency_balance=0.0,
                        ending_currency_balance=0.0,
                    )
