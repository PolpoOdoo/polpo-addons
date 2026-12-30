# Copyright 2026 QEI SRL (Polpo)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from datetime import timedelta
from unittest.mock import patch

import lxml.html

from odoo import fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.account_financial_report.report.abstract_report_xlsx import (
    AbstractReportXslx,
)
from odoo.addons.account_financial_report.report.trial_balance_xlsx import (
    TrialBalanceXslx,
)

from ..report import trial_balance

TB_MODEL = "report.account_financial_report.trial_balance"
PESOS = ("initial_balance", "debit", "credit", "balance", "ending_balance")


@tagged("post_install", "-at_install")
class TestBalanceMoneda(AccountTestInvoicingCommon):
    """Las cuentas solo_fx tienen todos sus apuntes en moneda extranjera: 10
    antes del periodo y 5 en el periodo. La mixta tiene ademas 1000 en pesos
    antes del periodo: OCA daria 1010 y 1015.

    Corre igual con o sin account_fiscal_year_closing: los asientos no llevan
    tipo de cierre."""

    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        cls.company = cls.company_data["company"]
        today = fields.Date.context_today(cls.env.user)
        cls.d_previo = today - timedelta(days=60)
        cls.d_desde = today - timedelta(days=30)
        cls.d_periodo = today - timedelta(days=20)
        cls.d_hasta = today
        currencies = (
            cls.env.ref("base.USD") | cls.env.ref("base.EUR") | cls.env.ref("base.GBP")
        ) - cls.company.currency_id
        currencies.write({"active": True})
        cls.fx, cls.fx2 = currencies[0], currencies[1]
        cls.journal = cls.env["account.journal"].create(
            {"name": "Diario TBMM", "code": "TBMM", "type": "general"}
        )
        cls.equity = cls._account("TBMM332", "equity")
        cls.solo_fx = cls._account("TBMM212", "liability_current")
        cls.solo_fx_pesos = cls._account(
            "TBMM213", "liability_current", cls.company.currency_id
        )
        cls.mixta = cls._account("TBMM214", "asset_current")
        cls.en_pesos = cls._account("TBMM215", "asset_current", cls.company.currency_id)
        cls.en_fx = cls._account("TBMM216", "asset_current", cls.fx)
        for account in (cls.solo_fx, cls.solo_fx_pesos, cls.mixta, cls.en_fx):
            cls._move_fx(cls.d_previo, account, 400.0, cls.fx, 10.0)
            cls._move_fx(cls.d_periodo, account, 200.0, cls.fx, 5.0)
        cls._move_fx(cls.d_previo, cls.mixta, 1000.0)
        cls._move_fx(cls.d_previo, cls.en_pesos, 700.0)
        cls._move_fx(cls.d_periodo, cls.en_pesos, 30.0)
        cls.accounts = (
            cls.solo_fx | cls.solo_fx_pesos | cls.mixta | cls.en_pesos | cls.en_fx
        )

    @classmethod
    def _account(cls, code, account_type, currency=None):
        return cls.env["account.account"].create(
            {
                "code": code,
                "name": "Cuenta %s" % code,
                "account_type": account_type,
                "currency_id": currency and currency.id,
                "reconcile": account_type == "asset_receivable",
            }
        )

    @classmethod
    def _move_fx(
        cls, move_date, account, balance, currency=None, amount=0.0, partner=None
    ):
        """La contrapartida va en pesos y sin contacto."""
        vals = {
            "account_id": account.id,
            "partner_id": partner and partner.id,
            "debit": balance,
            "credit": 0.0,
            "name": "TBMM",
        }
        if currency:
            vals.update({"currency_id": currency.id, "amount_currency": amount})
        contra = {
            "account_id": cls.equity.id,
            "debit": 0.0,
            "credit": balance,
            "name": "TBMM",
        }
        move = cls.env["account.move"].create(
            {
                "journal_id": cls.journal.id,
                "date": move_date,
                "line_ids": [(0, 0, vals), (0, 0, contra)],
            }
        )
        move.action_post()
        return move

    def _wizard(self, accounts, **vals):
        values = {
            "date_from": self.d_desde,
            "date_to": self.d_hasta,
            "target_move": "posted",
            "company_id": self.company.id,
            "account_ids": [(6, 0, accounts.ids)],
            "hide_account_at_0": False,
            "foreign_currency": True,
        }
        values.update(vals)
        return self.env["trial.balance.report.wizard"].create(values)

    def _balance(self, accounts, **vals):
        wizard = self._wizard(accounts, **vals)
        res = self.env[TB_MODEL]._get_report_values(
            wizard, wizard._prepare_report_data()
        )
        return {row["id"]: row for row in res["trial_balance"]}, res

    def _assert_moneda(self, row, currency, initial, ending):
        self.assertEqual(row["currency_id"], currency.id)
        self.assertEqual(row["currency_name"], currency.name)
        self.assertAlmostEqual(row["initial_currency_balance"], initial)
        self.assertAlmostEqual(row["ending_currency_balance"], ending)

    def _assert_vacia(self, row):
        self.assertFalse(row["currency_id"])
        self.assertFalse(row["currency_name"])
        self.assertAlmostEqual(row["initial_currency_balance"], 0.0)
        self.assertAlmostEqual(row["ending_currency_balance"], 0.0)

    def test_01_todo_en_una_moneda_extranjera(self):
        rows, _res = self._balance(self.solo_fx | self.solo_fx_pesos)
        for account in (self.solo_fx, self.solo_fx_pesos):
            self._assert_moneda(rows[account.id], self.fx, 10.0, 15.0)

    def test_02_con_pesos_queda_vacia(self):
        rows, _res = self._balance(self.mixta | self.en_pesos)
        self._assert_vacia(rows[self.mixta.id])
        self._assert_vacia(rows[self.en_pesos.id])

    def test_03_pesos_solo_en_el_periodo_queda_vacia(self):
        self._move_fx(self.d_periodo, self.solo_fx, 50.0)
        rows, _res = self._balance(self.solo_fx)
        self._assert_vacia(rows[self.solo_fx.id])

    def test_04_apunte_en_pesos_de_importe_cero_no_mezcla(self):
        self._move_fx(self.d_periodo, self.solo_fx, 0.0)
        rows, _res = self._balance(self.solo_fx)
        self._assert_moneda(rows[self.solo_fx.id], self.fx, 10.0, 15.0)

    def test_05_dos_monedas_extranjeras_queda_vacia(self):
        self._move_fx(self.d_periodo, self.solo_fx, 90.0, self.fx2, 3.0)
        rows, _res = self._balance(self.solo_fx)
        self._assert_vacia(rows[self.solo_fx.id])

    def test_06_cuenta_con_moneda_extranjera_propia_no_cambia(self):
        # Sin los saldos por moneda queda lo que calculo OCA.
        with patch.object(trial_balance, "get_balances_by_currency", return_value={}):
            rows, _res = self._balance(self.en_fx | self.solo_fx)
        self._assert_moneda(rows[self.en_fx.id], self.fx, 10.0, 15.0)
        self._assert_vacia(rows[self.solo_fx.id])

    def test_07_los_pesos_no_cambian(self):
        con, _res = self._balance(self.accounts)
        sin, _res = self._balance(self.accounts, foreign_currency=False)
        self.assertEqual(set(con), set(self.accounts.ids))
        for account_id, row in con.items():
            for key in PESOS:
                self.assertAlmostEqual(row[key], sin[account_id][key], msg=key)
        self.assertAlmostEqual(con[self.solo_fx.id]["initial_balance"], 400.0)
        self.assertAlmostEqual(con[self.solo_fx.id]["ending_balance"], 600.0)

    def test_08_sin_moneda_extranjera_es_el_de_oca(self):
        rows, _res = self._balance(self.solo_fx | self.en_pesos, foreign_currency=False)
        self.assertNotIn("initial_currency_balance", rows[self.solo_fx.id])
        self.assertFalse(rows[self.solo_fx.id]["currency_id"])
        self.assertEqual(
            rows[self.en_pesos.id]["currency_id"], self.company.currency_id.id
        )

    def test_14_agrupado_por_cuenta_analitica(self):
        rows = {}
        _rows, res = self._balance(
            self.en_fx | self.en_pesos | self.mixta, grouped_by="analytic_account"
        )
        for group in res["trial_balance_grouped"]:
            for row in group["account_data"]:
                rows[row["id"]] = row
        self.assertEqual(set(rows), set((self.en_fx | self.en_pesos | self.mixta).ids))
        self._assert_moneda(rows[self.en_fx.id], self.fx, 10.0, 15.0)
        self._assert_vacia(rows[self.en_pesos.id])
        self._assert_vacia(rows[self.mixta.id])

    def _deudores(self):
        deudores = self._account("TBMM112", "asset_receivable")
        partners = self.env["res.partner"].create(
            [{"name": "Uno TBMM"}, {"name": "Dos TBMM"}]
        )
        for partner, amount in zip(partners, (4.0, 6.0)):
            self._move_fx(
                self.d_previo, deudores, amount * 40, self.fx, amount, partner
            )
            self._move_fx(self.d_periodo, deudores, 40.0, self.fx, 1.0, partner)
        return deudores, partners

    def test_09_detalle_por_contacto(self):
        deudores, partners = self._deudores()
        _rows, res = self._balance(deudores, show_partner_details=True)
        total = res["total_amount"][deudores.id]
        self._assert_moneda(total, self.fx, 10.0, 12.0)
        for partner, initial in zip(partners, (4.0, 6.0)):
            row = total[partner.id]
            self.assertAlmostEqual(row["initial_currency_balance"], initial)
            self.assertAlmostEqual(row["ending_currency_balance"], initial + 1.0)
            self.assertAlmostEqual(row["initial_balance"], initial * 40)

    def test_10_un_contacto_con_pesos_vacia_la_cuenta(self):
        deudores, partners = self._deudores()
        self._move_fx(self.d_periodo, deudores, 70.0, partner=partners[1])
        _rows, res = self._balance(deudores, show_partner_details=True)
        total = res["total_amount"][deudores.id]
        self._assert_vacia(total)
        for partner in partners:
            self.assertAlmostEqual(total[partner.id]["ending_currency_balance"], 0.0)

    def test_11_pantalla(self):
        wizard = self._wizard(self.solo_fx | self.mixta | self.en_pesos)
        html = self.env["ir.actions.report"]._render_qweb_html(
            "account_financial_report.trial_balance",
            wizard.ids,
            wizard._prepare_report_data(),
        )[0]
        cells = {}
        for row in lxml.html.fromstring(html).xpath(
            "//div[contains(concat(' ', @class, ' '), ' lines ')]"
            "[contains(concat(' ', @class, ' '), ' act_as_row ')]"
        ):
            texts = [
                " ".join(cell.text_content().split())
                for cell in row.xpath(
                    "./div[contains(concat(' ', @class, ' '), ' act_as_cell ')]"
                )
            ]
            cells[texts[0]] = texts[-2:]
        self.assertEqual(
            set(cells), {self.solo_fx.code, self.mixta.code, self.en_pesos.code}
        )
        self.assertIn("10", cells[self.solo_fx.code][0])
        self.assertIn("15", cells[self.solo_fx.code][1])
        self.assertEqual(cells[self.mixta.code], ["", ""])
        self.assertEqual(cells[self.en_pesos.code], ["", ""])

    def test_12_excel(self):
        written = {}
        original = AbstractReportXslx.write_line_from_dict

        def capture(report, line, report_data):
            written[line["code"]] = (
                (line["initial_currency_balance"], line["ending_currency_balance"])
                if line.get("currency_name")
                else None
            )
            return original(report, line, report_data)

        wizard = self._wizard(self.solo_fx | self.mixta | self.en_pesos)
        with patch.object(AbstractReportXslx, "write_line_from_dict", capture):
            content, file_type = self.env["ir.actions.report"]._render(
                "a_f_r.report_trial_balance_xlsx",
                wizard.ids,
                wizard._prepare_report_data(),
            )
        self.assertEqual(file_type, "xlsx")
        self.assertTrue(content)
        self.assertEqual(
            written,
            {
                self.solo_fx.code: (10.0, 15.0),
                self.mixta.code: None,
                self.en_pesos.code: None,
            },
        )

    def test_13_excel_por_contacto(self):
        """El pie de cada cuenta lleva el total en su moneda, tambien en la que la
        tiene definida; con pesos mezclados queda vacio."""
        deudores, partners = self._deudores()
        propia = self._account("TBMM113", "asset_receivable", self.fx)
        mezclada = self._account("TBMM114", "asset_receivable")
        for account in (propia, mezclada):
            self._move_fx(self.d_previo, account, 80.0, self.fx, 2.0, partners[0])
        self._move_fx(self.d_periodo, mezclada, 70.0, partner=partners[0])
        footers = {}
        original = TrialBalanceXslx.write_account_footer

        def capture(report, account, name_value, report_data):
            footers[account["code"]] = (
                account["currency_name"],
                account["initial_currency_balance"],
                account["ending_currency_balance"],
            )
            return original(report, account, name_value, report_data)

        wizard = self._wizard(deudores | propia | mezclada, show_partner_details=True)
        with patch.object(TrialBalanceXslx, "write_account_footer", capture):
            content, file_type = self.env["ir.actions.report"]._render(
                "a_f_r.report_trial_balance_xlsx",
                wizard.ids,
                wizard._prepare_report_data(),
            )
        self.assertEqual(file_type, "xlsx")
        self.assertTrue(content)
        self.assertEqual(
            footers,
            {
                deudores.code: (self.fx.name, 10.0, 12.0),
                propia.code: (self.fx.name, 2.0, 2.0),
                mezclada.code: (False, 0.0, 0.0),
            },
        )
