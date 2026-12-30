# Copyright 2026 QEI SRL (Polpo)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from datetime import date
from unittest.mock import patch

from odoo.exceptions import RedirectWarning
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from ..wizard.general_ledger_wizard import PARAM_MAX_LINEAS, PARAM_MAX_LINEAS_PDF

GL_MODEL = "report.account_financial_report.general_ledger"
XLSX_REPORT = "a_f_r.report_general_ledger_xlsx"


@tagged("post_install", "-at_install")
class TestLibroMayorLimite(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        cls.company = cls.company_data["company"]
        # Con un administrador sin membrete, report_action devuelve el asistente
        # de membrete en lugar de la accion del reporte.
        cls.company.external_report_layout_id = cls.env.ref(
            "web.external_layout_standard"
        )
        account_model = cls.env["account.account"]
        cls.bank = account_model.create(
            {"code": "TLML111", "name": "Banco TLML", "account_type": "asset_current"}
        )
        cls.other = account_model.create(
            {"code": "TLML410", "name": "Ventas TLML", "account_type": "income"}
        )
        cls.journal = cls.env["account.journal"].create(
            {"name": "Diario TLML", "code": "TLML", "type": "general"}
        )
        cls.partner = cls.env["res.partner"].create({"name": "Cliente TLML"})
        cls.moves = cls.env["account.move"]
        # Tres asientos publicados en octubre (seis lineas) y uno en borrador.
        for day, partner in ((5, cls.partner), (10, False), (15, False)):
            cls.moves |= cls._move(date(2025, 10, day), 100.0 * day, partner)
        cls.draft = cls._move(date(2025, 10, 20), 50.0, False, post=False)
        # Uno fuera del rango.
        cls.outside = cls._move(date(2025, 12, 1), 70.0, False)

    @classmethod
    def _move(cls, move_date, amount, partner, post=True):
        move = cls.env["account.move"].create(
            {
                "journal_id": cls.journal.id,
                "date": move_date,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "account_id": cls.bank.id,
                            "debit": amount,
                            "credit": 0.0,
                            "name": "TLML",
                            "partner_id": partner and partner.id,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "account_id": cls.other.id,
                            "debit": 0.0,
                            "credit": amount,
                            "name": "TLML",
                            "partner_id": partner and partner.id,
                        },
                    ),
                ],
            }
        )
        if post:
            move.action_post()
        return move

    def _wizard(self, **vals):
        values = {
            "date_from": date(2025, 10, 1),
            "date_to": date(2025, 10, 31),
            "target_move": "posted",
            "company_id": self.company.id,
            "account_ids": [(6, 0, (self.bank | self.other).ids)],
            "grouped_by": "partners",
            "centralize": False,
        }
        values.update(vals)
        return self.env["general.ledger.report.wizard"].create(values)

    def _set_max(self, value):
        self.env["ir.config_parameter"].sudo().set_param(PARAM_MAX_LINEAS, value)

    def _set_max_pdf(self, value):
        self.env["ir.config_parameter"].sudo().set_param(PARAM_MAX_LINEAS_PDF, value)

    def _report_lines(self, wizard):
        data = wizard._prepare_report_data()
        res = self.env[GL_MODEL]._get_report_values(wizard, data)
        total = 0
        for account in res["general_ledger"]:
            total += len(account.get("move_lines", []))
            for group in account.get("list_grouped", []):
                total += len(group["move_lines"])
        return total

    def _assert_is_report(self, action, report_type):
        self.assertEqual(action["type"], "ir.actions.report")
        self.assertEqual(action["report_type"], report_type)

    def test_01_sin_parametro_no_frena(self):
        self._set_max(False)
        wizard = self._wizard()
        self._assert_is_report(wizard.button_export_html(), "qweb-html")
        self._assert_is_report(wizard.button_export_pdf(), "qweb-pdf")

    def test_02_parametro_invalido_o_cero_no_frena(self):
        wizard = self._wizard()
        for value in ("0", "abc", "-5", " ", "1.5"):
            self._set_max(value)
            self.assertEqual(wizard._qapps_max_lineas(), 0, value)
            self._assert_is_report(wizard.button_export_html(), "qweb-html")

    def test_03_justo_en_el_maximo_deja_generar(self):
        self._set_max("6")
        wizard = self._wizard()
        self.assertEqual(wizard._qapps_contar_lineas(), 6)
        self._assert_is_report(wizard.button_export_html(), "qweb-html")
        self._assert_is_report(wizard.button_export_pdf(), "qweb-pdf")

    def test_04_arriba_del_maximo_frena_pantalla_y_pdf_y_ofrece_excel(self):
        self._set_max(" 5 ")
        wizard = self._wizard()
        for button, salida in (
            (wizard.button_export_html, "en pantalla"),
            (wizard.button_export_pdf, "en PDF"),
        ):
            with self.assertRaises(RedirectWarning) as ctx:
                button()
            message, action, button_text = ctx.exception.args[:3]
            self.assertIn("6 líneas", message)
            self.assertIn("%s el máximo es 5" % salida, message)
            self._assert_is_report(action, "xlsx")
            self.assertEqual(action["report_name"], XLSX_REPORT)
            self.assertEqual(action["data"]["wizard_id"], wizard.id)
            self.assertEqual(button_text, "Descargar Excel")

    def test_05_excel_nunca_se_frena(self):
        self._set_max("1")
        self._assert_is_report(self._wizard().button_export_xlsx(), "xlsx")

    def test_06_cuenta_igual_que_el_reporte(self):
        cases = [
            {},
            {"target_move": "all"},
            {"date_to": date(2025, 12, 31)},
            {"account_ids": [(6, 0, self.bank.ids)]},
            {"account_ids": [(5, 0, 0)]},
            {"partner_ids": [(6, 0, self.partner.ids)]},
            {"domain": "[('debit', '>', 600)]"},
            {"grouped_by": "none"},
            {"account_journal_ids": [(6, 0, self.journal.ids)]},
        ]
        for vals in cases:
            wizard = self._wizard(**vals)
            self.assertEqual(
                wizard._qapps_contar_lineas(), self._report_lines(wizard), vals
            )

    def test_07_filtros_cambian_la_cuenta(self):
        self.assertEqual(self._wizard()._qapps_contar_lineas(), 6)
        self.assertEqual(self._wizard(target_move="all")._qapps_contar_lineas(), 8)
        self.assertEqual(
            self._wizard(date_to=date(2025, 12, 31))._qapps_contar_lineas(), 8
        )
        self.assertEqual(
            self._wizard(account_ids=[(6, 0, self.bank.ids)])._qapps_contar_lineas(),
            3,
        )
        self.assertEqual(
            self._wizard(domain="[('debit', '>', 600)]")._qapps_contar_lineas(), 2
        )

    def test_08_numeros_con_punto_de_miles(self):
        self._set_max("25000")
        wizard = self._wizard()
        contar = patch.object(type(wizard), "_qapps_contar_lineas", return_value=141739)
        with contar:
            with self.assertRaises(RedirectWarning) as ctx:
                wizard.button_export_html()
        self.assertIn("141.739 líneas", ctx.exception.args[0])
        self.assertIn("máximo es 25.000", ctx.exception.args[0])

    def test_09_usuario_contable_sin_permiso_de_parametros(self):
        user = self.env["res.users"].create(
            {
                "name": "Contable TLML",
                "login": "contable_tlml",
                "groups_id": [(6, 0, [self.env.ref("account.group_account_user").id])],
                "company_id": self.company.id,
                "company_ids": [(6, 0, self.company.ids)],
            }
        )
        self.assertFalse(user.has_group("base.group_system"))
        self._set_max("5")
        wizard = self._wizard().with_user(user)
        with self.assertRaises(RedirectWarning):
            wizard.button_export_html()
        self._set_max("6")
        self._assert_is_report(wizard.button_export_html(), "qweb-html")

    def test_10_pdf_con_maximo_propio_mas_bajo(self):
        self._set_max("10")
        self._set_max_pdf("5")
        wizard = self._wizard()
        self._assert_is_report(wizard.button_export_html(), "qweb-html")
        with self.assertRaises(RedirectWarning) as ctx:
            wizard.button_export_pdf()
        self.assertIn("en PDF el máximo es 5", ctx.exception.args[0])
        self._assert_is_report(wizard.button_export_xlsx(), "xlsx")

    def test_11_solo_maximo_de_pdf(self):
        self._set_max(False)
        self._set_max_pdf("5")
        wizard = self._wizard()
        self._assert_is_report(wizard.button_export_html(), "qweb-html")
        with self.assertRaises(RedirectWarning):
            wizard.button_export_pdf()

    def test_12_pdf_invalido_usa_el_general(self):
        self._set_max("5")
        wizard = self._wizard()
        for value in (False, "0", "abc", "-3"):
            self._set_max_pdf(value)
            self.assertEqual(wizard._qapps_max_lineas("qweb-pdf"), 5, value)
            with self.assertRaises(RedirectWarning) as ctx:
                wizard.button_export_pdf()
            self.assertIn("en PDF el máximo es 5", ctx.exception.args[0])

    def test_13_pdf_mas_alto_que_la_pantalla(self):
        self._set_max("5")
        self._set_max_pdf("6")
        wizard = self._wizard()
        with self.assertRaises(RedirectWarning):
            wizard.button_export_html()
        self._assert_is_report(wizard.button_export_pdf(), "qweb-pdf")
