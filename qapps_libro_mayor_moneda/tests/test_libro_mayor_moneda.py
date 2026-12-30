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

from ..report.foreign_currency import CUMUL_KEY

GL_MODEL = "report.account_financial_report.general_ledger"


@tagged("post_install", "-at_install")
class TestLibroMayorMoneda(AccountTestInvoicingCommon):
    """El saldo inicial de OCA suma amount_currency de todos los apuntes, que en
    los que estan en la moneda de la compania trae pesos, y en la salida lo pone en
    cero. Cada cuenta sin
    moneda extranjera definida tiene, antes del periodo, 1000 en pesos y 10 en
    moneda extranjera (400 en pesos), y en el periodo 5 y 2 en moneda
    extranjera. El saldo en moneda extranjera es 10 al inicio y 17 al final.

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
        cls.d_pesos = today - timedelta(days=15)
        cls.d_periodo_2 = today - timedelta(days=10)
        cls.d_ultimo = today - timedelta(days=5)
        cls.d_hasta = today
        currencies = (
            cls.env.ref("base.USD") | cls.env.ref("base.EUR") | cls.env.ref("base.GBP")
        ) - cls.company.currency_id
        currencies.write({"active": True})
        cls.fx, cls.fx2 = currencies[0], currencies[1]
        account_model = cls.env["account.account"]
        cls.equity = account_model.create(
            {"code": "TLMM332", "name": "Puente TLMM", "account_type": "equity"}
        )
        cls.journal = cls.env["account.journal"].create(
            {"name": "Diario TLMM", "code": "TLMM", "type": "general"}
        )
        cls.partner = cls.env["res.partner"].create({"name": "Cliente TLMM"})
        cls.sin_moneda = account_model.create(
            {
                "code": "TLMM212",
                "name": "Intereses TLMM",
                "account_type": "liability_current",
            }
        )
        cls.en_pesos = account_model.create(
            {
                "code": "TLMM213",
                "name": "Banco en pesos TLMM",
                "account_type": "asset_current",
                "currency_id": cls.company.currency_id.id,
            }
        )
        cls.en_fx = account_model.create(
            {
                "code": "TLMM214",
                "name": "Banco en moneda extranjera TLMM",
                "account_type": "asset_current",
                "currency_id": cls.fx.id,
            }
        )
        for account in (cls.sin_moneda, cls.en_pesos):
            cls._move_fx(cls.d_previo, [(account, 1000.0, None, 0.0)])
            cls._move_fx(cls.d_previo, [(account, 400.0, cls.fx, 10.0)])
            cls._move_fx(cls.d_periodo, [(account, 200.0, cls.fx, 5.0)])
            cls._move_fx(cls.d_periodo_2, [(account, 80.0, cls.fx, 2.0)])
        cls._move_fx(cls.d_previo, [(cls.en_fx, 400.0, cls.fx, 10.0)])
        cls._move_fx(cls.d_periodo, [(cls.en_fx, 200.0, cls.fx, 5.0)])

    @classmethod
    def _move_fx(cls, move_date, lines, partner=None):
        """lines: (cuenta, importe en pesos, moneda o None, importe en moneda).
        La contrapartida va en pesos y sin contacto."""
        commands = []
        for account, balance, currency, amount_currency in lines:
            vals = {
                "account_id": account.id,
                "partner_id": partner and partner.id,
                "debit": balance if balance > 0 else 0.0,
                "credit": -balance if balance < 0 else 0.0,
                "name": "TLMM",
            }
            if currency:
                vals.update(
                    {"currency_id": currency.id, "amount_currency": amount_currency}
                )
            commands.append((0, 0, vals))
        total = sum(line[1] for line in lines)
        commands.append(
            (
                0,
                0,
                {
                    "account_id": cls.equity.id,
                    "debit": -total if total < 0 else 0.0,
                    "credit": total if total > 0 else 0.0,
                    "name": "TLMM",
                },
            )
        )
        move = cls.env["account.move"].create(
            {"journal_id": cls.journal.id, "date": move_date, "line_ids": commands}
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
            "centralize": False,
            "grouped_by": "partners",
            "hide_account_at_0": False,
            "foreign_currency": True,
        }
        values.update(vals)
        return self.env["general.ledger.report.wizard"].create(values)

    def _ledger(self, wizard):
        data = wizard._prepare_report_data()
        res = self.env[GL_MODEL]._get_report_values(wizard, data)
        return {acc["id"]: acc for acc in res["general_ledger"]}, res

    @staticmethod
    def _cumul(item):
        return [
            line[CUMUL_KEY] if line[CUMUL_KEY] is None else round(line[CUMUL_KEY], 2)
            for line in item["move_lines"]
        ]

    def _xlsx_lines(self, wizard):
        """Lo que se escribe en el Excel por linea: (importe, acumulado), o None
        en las lineas cuyas celdas en moneda extranjera quedan vacias."""
        written = []
        original = AbstractReportXslx.write_line_from_dict

        def capture(report, line, report_data):
            written.append(
                (round(line["bal_curr"], 2), round(line["total_bal_curr"], 2))
                if line.get("currency_name")
                else None
            )
            return original(report, line, report_data)

        with patch.object(AbstractReportXslx, "write_line_from_dict", capture):
            content, file_type = self.env["ir.actions.report"]._render(
                "a_f_r.report_general_ledger_xlsx",
                wizard.ids,
                wizard._prepare_report_data(),
            )
        self.assertEqual(file_type, "xlsx")
        self.assertTrue(content)
        return written

    def _html_cells(self, wizard):
        """Textos de las dos ultimas celdas (moneda extranjera) por linea."""
        html = self.env["ir.actions.report"]._render_qweb_html(
            "account_financial_report.general_ledger",
            wizard.ids,
            wizard._prepare_report_data(),
        )[0]
        rows = lxml.html.fromstring(html).xpath(
            "//div[contains(concat(' ', @class, ' '), ' lines ')]"
            "[contains(concat(' ', @class, ' '), ' act_as_row ')]"
        )
        # La fila de saldo inicial tambien es "lines": se distingue porque no
        # tiene fecha en la primera celda.
        result = []
        for row in rows:
            cells = [
                " ".join(cell.text_content().split())
                for cell in row.xpath(
                    "./div[contains(concat(' ', @class, ' '), ' act_as_cell ')]"
                )
            ]
            if cells[0]:
                result.append(cells[-2:])
        return result

    def _assert_solo_moneda_extranjera(self, account):
        ledger, res = self._ledger(self._wizard(account))
        item = ledger[account.id]
        self.assertAlmostEqual(item["init_bal"]["bal_curr"], 10.0)
        self.assertEqual(self._cumul(item), [15.0, 17.0])
        self.assertAlmostEqual(item["fin_bal"]["bal_curr"], 17.0)
        self.assertEqual(item["currency_id"], self.fx.id)
        self.assertEqual(
            res["accounts_data"][account.id]["currency_name"], self.fx.name
        )
        # Los pesos no cambian.
        self.assertAlmostEqual(item["init_bal"]["balance"], 1400.0)
        self.assertAlmostEqual(item["fin_bal"]["balance"], 1680.0)

    def test_01_cuenta_sin_moneda(self):
        self._assert_solo_moneda_extranjera(self.sin_moneda)

    def test_02_cuenta_definida_en_pesos(self):
        self._assert_solo_moneda_extranjera(self.en_pesos)

    def test_03_agrupado_por_contacto(self):
        deudores = self.env["account.account"].create(
            {
                "code": "TLMM112",
                "name": "Deudores TLMM",
                "account_type": "asset_receivable",
                "reconcile": True,
            }
        )
        otro = self.env["res.partner"].create({"name": "Otro TLMM"})
        for partner, amount in ((self.partner, 4.0), (otro, 6.0)):
            self._move_fx(
                self.d_previo,
                [(deudores, amount * 40, self.fx, amount)],
                partner=partner,
            )
            self._move_fx(self.d_previo, [(deudores, 70.0, None, 0.0)], partner=partner)
            self._move_fx(
                self.d_periodo, [(deudores, 40.0, self.fx, 1.0)], partner=partner
            )
        wizard = self._wizard(deudores)
        account = self._ledger(wizard)[0][deudores.id]
        groups = {group["id"]: group for group in account["list_grouped"]}
        for partner, initial in ((self.partner, 4.0), (otro, 6.0)):
            group = groups[partner.id]
            self.assertAlmostEqual(group["init_bal"]["bal_curr"], initial)
            self.assertEqual(self._cumul(group), [initial + 1.0])
            self.assertAlmostEqual(group["fin_bal"]["bal_curr"], initial + 1.0)
        self.assertAlmostEqual(account["init_bal"]["bal_curr"], 10.0)
        self.assertAlmostEqual(account["fin_bal"]["bal_curr"], 12.0)
        # El Excel arranca cada contacto de su saldo inicial.
        written = [pair for pair in self._xlsx_lines(wizard) if pair]
        self.assertEqual(sorted(written), [(1.0, 5.0), (1.0, 7.0)])

    def test_04_dos_monedas_extranjeras_no_se_suman(self):
        self._move_fx(self.d_periodo_2, [(self.sin_moneda, 90.0, self.fx2, 3.0)])
        self._move_fx(self.d_ultimo, [(self.sin_moneda, 40.0, self.fx, 1.0)])
        wizard = self._wizard(self.sin_moneda)
        item = self._ledger(wizard)[0][self.sin_moneda.id]
        by_currency = {}
        for line in item["move_lines"]:
            if line[CUMUL_KEY] is not None:
                by_currency.setdefault(line["currency_id"][0], []).append(
                    round(line[CUMUL_KEY], 2)
                )
        self.assertEqual(
            by_currency, {self.fx.id: [15.0, 17.0, 18.0], self.fx2.id: [3.0]}
        )
        # Sin un unico saldo las celdas de inicial y final quedan vacias.
        self.assertFalse(item["currency_id"])
        self.assertAlmostEqual(item["init_bal"]["bal_curr"], 0.0)
        self.assertAlmostEqual(item["fin_bal"]["bal_curr"], 0.0)
        # La plantilla usa el acumulado de cada moneda, no el corrido de OCA.
        cells = self._html_cells(wizard)
        self.assertEqual(len(cells), 4)
        self.assertIn("18", cells[-1][1])
        self.assertNotIn("11", cells[-1][1])

    def test_05_cuenta_con_moneda_extranjera_propia_lleva_su_saldo_inicial(self):
        ledger, res = self._ledger(self._wizard(self.en_fx))
        item = ledger[self.en_fx.id]
        self.assertAlmostEqual(item["init_bal"]["bal_curr"], 10.0)
        self.assertEqual(self._cumul(item), [15.0])
        self.assertAlmostEqual(item["fin_bal"]["bal_curr"], 15.0)
        self.assertEqual(item["currency_id"], self.fx.id)
        self.assertEqual(
            res["accounts_data"][self.en_fx.id]["currency_name"], self.fx.name
        )

    def _xlsx_finales(self, wizard):
        """Saldo final en moneda extranjera que se escribe en cada pie del Excel."""
        written = []
        original = AbstractReportXslx.write_ending_balance_from_dict

        def capture(report, my_object, name, label, report_data):
            written.append(
                round(my_object["final_bal_curr"], 2)
                if my_object["currency_id"]
                else None
            )
            return original(report, my_object, name, label, report_data)

        with patch.object(AbstractReportXslx, "write_ending_balance_from_dict", capture):
            self.env["ir.actions.report"]._render(
                "a_f_r.report_general_ledger_xlsx",
                wizard.ids,
                wizard._prepare_report_data(),
            )
        return written

    def test_09_excel_los_saldos_finales_incluyen_el_inicial(self):
        propia, sin_moneda = (
            self.env["account.account"].create(
                {
                    "code": code,
                    "name": code,
                    "account_type": "asset_receivable",
                    "reconcile": True,
                    "currency_id": currency and currency.id,
                }
            )
            for code, currency in (("TLMM115", self.fx), ("TLMM116", None))
        )
        for account in (propia, sin_moneda):
            for move_date, amount in ((self.d_previo, 4.0), (self.d_periodo, 1.0)):
                self._move_fx(
                    move_date,
                    [(account, amount * 40, self.fx, amount)],
                    partner=self.partner,
                )
            wizard = self._wizard(account)
            item = self._ledger(wizard)[0][account.id]
            group = item["list_grouped"][0]
            for balances in (item, group):
                self.assertAlmostEqual(balances["init_bal"]["bal_curr"], 4.0)
                self.assertAlmostEqual(balances["fin_bal"]["bal_curr"], 5.0)
            # El pie del contacto y el de la cuenta.
            self.assertEqual(self._xlsx_finales(wizard), [5.0, 5.0])
        self.assertEqual(self._xlsx_finales(self._wizard(self.en_fx)), [15.0])

    def test_06_centralizada(self):
        self.sin_moneda.centralized = True
        wizard = self._wizard(self.sin_moneda, centralize=True)
        item = self._ledger(wizard)[0][self.sin_moneda.id]
        self.assertAlmostEqual(item["init_bal"]["bal_curr"], 10.0)
        self.assertAlmostEqual(item["fin_bal"]["bal_curr"], 17.0)
        self.assertEqual(item["currency_id"], self.fx.id)
        self.assertAlmostEqual(item["fin_bal"]["balance"], 1680.0)

    def test_07_excel_y_pantalla_muestran_lo_mismo(self):
        # Un apunte en pesos en el periodo: OCA lo suma al acumulado del Excel.
        self._move_fx(self.d_pesos, [(self.sin_moneda, 50.0, None, 0.0)])
        wizard = self._wizard(self.sin_moneda)
        self.assertEqual(self._xlsx_lines(wizard), [(5.0, 15.0), None, (2.0, 17.0)])
        cells = self._html_cells(wizard)
        self.assertEqual(len(cells), 3)
        self.assertIn("15", cells[0][1])
        self.assertEqual(cells[1], ["", ""])
        self.assertIn("17", cells[2][1])

    def test_08_sin_moneda_extranjera_es_el_de_oca(self):
        wizard = self._wizard(self.sin_moneda | self.en_fx, foreign_currency=False)
        ledger, _res = self._ledger(wizard)
        item = ledger[self.sin_moneda.id]
        # Sin la opcion OCA no corrige la mezcla de los 1000 en pesos con los 10 en
        # moneda extranjera, y tampoco muestra esas columnas.
        self.assertAlmostEqual(item["init_bal"]["bal_curr"], 1010.0)
        self.assertFalse(item["currency_id"])
        for account in (self.sin_moneda, self.en_fx):
            for line in ledger[account.id]["move_lines"]:
                self.assertNotIn(CUMUL_KEY, line)
