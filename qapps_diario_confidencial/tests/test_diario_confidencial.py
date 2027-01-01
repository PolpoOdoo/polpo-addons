# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

import json

from lxml import etree

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged
from odoo.tools import convert_file

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestDiarioConfidencial(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        # El usuario de las pruebas contables no es superusuario: para marcar diarios
        # necesita el permiso, como cualquier otro.
        cls.env.user.sudo().groups_id += cls.env.ref("qapps_diario_confidencial.group_diario_confidencial")
        company = cls.company_data["company"]
        cls.diario_sueldos = cls.env["account.journal"].create(
            {"name": "Sueldos", "code": "SUELD", "type": "general", "company_id": company.id}
        )
        cls.diario_otro = cls.company_data["default_journal_misc"]
        comun = {"company_id": company.id, "company_ids": [(6, 0, company.ids)]}
        # Administrador de contabilidad SIN el permiso nuevo: el caso mas fuerte, porque
        # tiene todos los grupos contables y aun asi no tiene que ver los confidenciales.
        cls.usuario_sin = new_test_user(
            cls.env, login="conf_sin", groups="base.group_user,account.group_account_manager", **comun
        )
        cls.usuario_con = new_test_user(
            cls.env,
            login="conf_con",
            groups="base.group_user,account.group_account_manager,"
            "qapps_diario_confidencial.group_diario_confidencial",
            **comun,
        )
        cls.asiento_sueldos = cls._asiento(cls.diario_sueldos, 1000.0)
        cls.asiento_otro = cls._asiento(cls.diario_otro, 500.0)

    @classmethod
    def _asiento(cls, diario, importe):
        asiento = cls.env["account.move"].create(
            {
                "journal_id": diario.id,
                "date": "2026-11-01",
                "line_ids": [
                    (0, 0, {"account_id": cls.company_data["default_account_expense"].id, "debit": importe}),
                    (0, 0, {"account_id": cls.company_data["default_account_revenue"].id, "credit": importe}),
                ],
            }
        )
        asiento.action_post()
        return asiento

    def _reglas(self):
        """Todas las reglas que carga el modulo, leidas de la base y no de REGLAS: una
        regla del XML que falte en esa lista quedaria apagada para siempre."""
        datos = self.env["ir.model.data"].sudo().search(
            [("module", "=", "qapps_diario_confidencial"), ("model", "=", "ir.rule")]
        )
        self.assertEqual(len(datos), 7)
        return self.env["ir.rule"].with_context(active_test=False).browse(datos.mapped("res_id"))

    def _ve(self, usuario, asiento):
        movimientos = self.env["account.move"].with_user(usuario).search([("id", "=", asiento.id)])
        apuntes = self.env["account.move.line"].with_user(usuario).search([("move_id", "=", asiento.id)])
        return bool(movimientos), len(apuntes)

    def test_apagado_por_defecto(self):
        """Sin ningun diario confidencial las reglas quedan inactivas y todos ven todo."""
        self.assertFalse(any(self._reglas().mapped("active")))
        self.assertEqual(self._ve(self.usuario_sin, self.asiento_sueldos), (True, 2))

    def test_marcar_oculta_a_quien_no_tiene_el_permiso(self):
        self.diario_sueldos.confidencial = True
        self.assertTrue(all(self._reglas().mapped("active")))
        self.assertEqual(self._ve(self.usuario_sin, self.asiento_sueldos), (False, 0))
        with self.assertRaises(AccessError):
            self.asiento_sueldos.with_user(self.usuario_sin).read(["name"])
        with self.assertRaises(AccessError):
            self.asiento_sueldos.line_ids[0].with_user(self.usuario_sin).read(["balance"])

    def test_quien_tiene_el_permiso_ve_todo(self):
        self.diario_sueldos.confidencial = True
        self.assertEqual(self._ve(self.usuario_con, self.asiento_sueldos), (True, 2))

    def test_los_demas_diarios_no_cambian(self):
        self.diario_sueldos.confidencial = True
        self.assertEqual(self._ve(self.usuario_sin, self.asiento_otro), (True, 2))

    def test_informe_agrupado_no_suma_lo_confidencial(self):
        """read_group respeta las reglas: quien no tiene el permiso no suma sueldos."""
        self.diario_sueldos.confidencial = True
        dominio = [("move_id", "in", (self.asiento_sueldos | self.asiento_otro).ids), ("debit", ">", 0)]
        total_sin = self.env["account.move.line"].with_user(self.usuario_sin).read_group(dominio, ["debit:sum"], [])
        total_con = self.env["account.move.line"].with_user(self.usuario_con).read_group(dominio, ["debit:sum"], [])
        self.assertEqual(total_sin[0]["debit"], 500.0)
        self.assertEqual(total_con[0]["debit"], 1500.0)

    def test_desmarcar_el_ultimo_vuelve_a_apagar(self):
        self.diario_sueldos.confidencial = True
        self.diario_sueldos.confidencial = False
        self.assertFalse(any(self._reglas().mapped("active")))
        self.assertEqual(self._ve(self.usuario_sin, self.asiento_sueldos), (True, 2))

    def test_diario_archivado_sigue_ocultando(self):
        self.diario_sueldos.confidencial = True
        self.diario_sueldos.action_archive()
        # Archivar no resincroniza; un -u u otro diario que se desmarca si, y tienen que
        # contar el archivado.
        self.assertTrue(self.env["account.journal"]._sincronizar_reglas_confidencial())
        self.assertTrue(all(self._reglas().mapped("active")))
        self.assertEqual(self._ve(self.usuario_sin, self.asiento_sueldos), (False, 0))

    def test_sincronizar_repone_reglas_tras_un_update(self):
        """Un -u recarga las reglas con active=False desde el XML; la funcion del final
        del XML las vuelve a prender si hay diarios confidenciales."""
        self.diario_sueldos.confidencial = True
        self._reglas().write({"active": False})
        self.assertTrue(self.env["account.journal"]._sincronizar_reglas_confidencial())
        self.assertTrue(all(self._reglas().mapped("active")))

    def test_update_del_modulo_no_apaga_las_reglas(self):
        """Recarga security.xml como lo hace un -u: el XML deja las reglas en active=False
        y el <function> del final las tiene que volver a prender."""
        self.diario_sueldos.confidencial = True
        convert_file(
            self.env, "qapps_diario_confidencial", "security/security.xml", {}, mode="update", kind="data"
        )
        self._reglas().invalidate_recordset(["active"])
        self.assertTrue(all(self._reglas().mapped("active")))
        self.assertEqual(self._ve(self.usuario_sin, self.asiento_sueldos), (False, 0))

    # ------------------------------------------------------------------ analitica
    def _lineas_analiticas(self):
        plan = self.env["account.analytic.plan"].create({"name": "Plan de prueba"})
        cuenta = self.env["account.analytic.account"].create(
            {"name": "Obra de prueba", "plan_id": plan.id, "company_id": False}
        )
        lineas = {}
        for clave, diario in (("sueldos", self.diario_sueldos), ("otro", self.diario_otro)):
            asiento = self.env["account.move"].create(
                {
                    "journal_id": diario.id,
                    "date": "2026-11-02",
                    "line_ids": [
                        (0, 0, {
                            "account_id": self.company_data["default_account_expense"].id,
                            "debit": 70.0,
                            "analytic_distribution": {str(cuenta.id): 100},
                        }),
                        (0, 0, {
                            "account_id": self.company_data["default_account_revenue"].id,
                            "credit": 70.0,
                        }),
                    ],
                }
            )
            asiento.action_post()
            lineas[clave] = asiento.line_ids.analytic_line_ids
            self.assertEqual(len(lineas[clave]), 1)
        lineas["a_mano"] = self.env["account.analytic.line"].create(
            {
                "name": "Carga a mano",
                "account_id": cuenta.id,
                "amount": -5.0,
                "company_id": self.company_data["company"].id,
            }
        )
        self.assertFalse(lineas["a_mano"].move_line_id)
        return lineas

    def test_lineas_analiticas(self):
        lineas = self._lineas_analiticas()
        todas = lineas["sueldos"] | lineas["otro"] | lineas["a_mano"]
        Linea = self.env["account.analytic.line"]
        dominio = [("id", "in", todas.ids)]
        self.assertEqual(Linea.with_user(self.usuario_sin).search(dominio), todas)

        self.diario_sueldos.confidencial = True

        self.assertEqual(
            Linea.with_user(self.usuario_sin).search(dominio), lineas["otro"] | lineas["a_mano"]
        )
        with self.assertRaises(AccessError):
            lineas["sueldos"].with_user(self.usuario_sin).read(["amount"])
        self.assertEqual(Linea.with_user(self.usuario_con).search(dominio), todas)

    # ------------------------------------------------------------------ pagos y extractos
    def _pago(self, diario, importe=300.0, **valores):
        pago = self.env["account.payment"].create(
            dict(
                {
                    "journal_id": diario.id,
                    "amount": importe,
                    "payment_type": "outbound",
                    "partner_type": "supplier",
                    "partner_id": self.partner_a.id,
                    "date": "2026-11-03",
                },
                **valores,
            )
        )
        pago.action_post()
        return pago

    def _extracto(self, diario, importe=900.0):
        extracto = self.env["account.bank.statement"].create(
            {
                "name": "Extracto %s" % diario.code,
                "balance_start": 0.0,
                "balance_end_real": importe,
                "line_ids": [
                    (0, 0, {
                        "journal_id": diario.id,
                        "date": "2026-11-04",
                        "payment_ref": "Movimiento de prueba",
                        "amount": importe,
                    })
                ],
            }
        )
        self.assertEqual(extracto.journal_id, diario)
        return extracto

    def _especificacion(self, usuario, modelo, vista):
        """Los campos que pide el navegador para abrir esa vista con ese usuario."""
        vista_id = vista and self.env.ref(vista).id
        res = self.env[modelo].with_user(usuario).get_views([(vista_id, "tree")])
        spec = {}
        for nombre in res["models"][modelo]:
            campo = self.env[modelo]._fields[nombre]
            spec[nombre] = {"fields": {"display_name": {}}} if campo.type == "many2one" else {}
        return spec

    def test_pagos_y_extractos_de_banco(self):
        banco = self.company_data["default_journal_bank"]
        caja = self.company_data["default_journal_cash"]
        ocultos = {
            "account.payment": self._pago(banco),
            "account.bank.statement": self._extracto(banco),
        }
        visibles = {
            "account.payment": self._pago(caja),
            "account.bank.statement": self._extracto(caja),
        }
        for registros in (ocultos, visibles):
            registros["account.bank.statement.line"] = registros["account.bank.statement"].line_ids
        vistas = {
            "account.payment": "account.view_account_payment_tree",
            "account.bank.statement": "account.view_bank_statement_tree",
            # Community no trae una lista propia: vale la que arma Odoo.
            "account.bank.statement.line": None,
        }
        banco.confidencial = True
        for modelo, vista in vistas.items():
            with self.subTest(modelo=modelo):
                dominio = [("id", "in", (ocultos[modelo] | visibles[modelo]).ids)]
                Modelo = self.env[modelo]
                # La lista abre, sin error, y no trae lo confidencial.
                self.env.invalidate_all()
                res = Modelo.with_user(self.usuario_sin).web_search_read(
                    dominio, self._especificacion(self.usuario_sin, modelo, vista)
                )
                self.assertEqual([r["id"] for r in res["records"]], visibles[modelo].ids)
                self.assertEqual(res["length"], 1)
                self.env.invalidate_all()
                with self.assertRaises(AccessError):
                    ocultos[modelo].with_user(self.usuario_sin).read(["display_name"])
                self.assertEqual(
                    Modelo.with_user(self.usuario_con).search_count(dominio), 2
                )

    def test_transferencia_interna_con_un_banco_confidencial(self):
        """La pata del diario comun se sigue abriendo, con el enlace a la otra."""
        banco = self.company_data["default_journal_bank"]
        caja = self.company_data["default_journal_cash"]
        pata_caja = self._pago(
            caja,
            is_internal_transfer=True,
            destination_journal_id=banco.id,
            partner_id=self.company_data["company"].partner_id.id,
        )
        pata_banco = pata_caja.paired_internal_transfer_payment_id
        self.assertEqual(pata_banco.journal_id, banco)
        banco.confidencial = True
        self.env.invalidate_all()
        Pago = self.env["account.payment"].with_user(self.usuario_sin)
        self.assertEqual(Pago.search([("id", "in", (pata_caja | pata_banco).ids)]), pata_caja)
        datos = pata_caja.with_user(self.usuario_sin).web_read(
            {
                "amount": {},
                "state": {},
                "paired_internal_transfer_payment_id": {"fields": {"display_name": {}}},
            }
        )
        self.assertEqual(datos[0]["paired_internal_transfer_payment_id"]["id"], pata_banco.id)

    def test_factura_cobrada_por_un_banco_confidencial_se_abre(self):
        banco = self.company_data["default_journal_bank"]
        factura = self.init_invoice(
            "out_invoice", partner=self.partner_a, amounts=[250.0], post=True
        )
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=factura.ids
        ).create({"journal_id": banco.id})._create_payments()
        banco.confidencial = True
        self.env.invalidate_all()
        datos = factura.with_user(self.usuario_sin).read(
            ["name", "payment_state", "invoice_payments_widget", "amount_residual"]
        )[0]
        self.assertIn(datos["payment_state"], ("paid", "in_payment"))
        self.assertEqual(len(datos["invoice_payments_widget"]["content"]), 1)

    def test_sin_el_permiso_no_se_registra_un_pago_en_el_diario(self):
        banco = self.company_data["default_journal_bank"]
        factura = self.init_invoice(
            "out_invoice", partner=self.partner_a, amounts=[250.0], post=True
        )
        banco.confidencial = True
        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            self.env["account.payment.register"].with_user(self.usuario_sin).with_context(
                active_model="account.move", active_ids=factura.ids
            ).create({"journal_id": banco.id})._create_payments()

    def test_analisis_de_facturas(self):
        ventas = self.company_data["default_journal_sale"]
        factura = self.init_invoice(
            "out_invoice", partner=self.partner_a, amounts=[250.0], post=True
        )
        self.assertEqual(factura.journal_id, ventas)
        self.env.flush_all()
        dominio = [("move_id", "=", factura.id)]
        Informe = self.env["account.invoice.report"]
        self.assertEqual(Informe.with_user(self.usuario_sin).search_count(dominio), 1)
        ventas.confidencial = True
        self.assertEqual(Informe.with_user(self.usuario_sin).search_count(dominio), 0)
        self.assertEqual(Informe.with_user(self.usuario_con).search_count(dominio), 1)

    # ------------------------------------------------------------------ tablero
    def _tarjeta(self, diario, usuario):
        self.env.invalidate_all()
        datos = diario.with_user(usuario).read(
            ["kanban_dashboard", "kanban_dashboard_graph", "json_activity_data",
             "current_statement_balance"]
        )[0]
        return (
            json.loads(datos["kanban_dashboard"]),
            json.loads(datos["kanban_dashboard_graph"]),
            datos["current_statement_balance"],
        )

    def test_tablero_sin_importes_para_quien_no_tiene_el_permiso(self):
        banco = self.company_data["default_journal_bank"]
        ventas = self.company_data["default_journal_sale"]
        self._extracto(banco)
        self.init_invoice("out_invoice", partner=self.partner_a, amounts=[250.0], post=True)
        diarios = banco | ventas
        diarios.confidencial = True

        tarjeta, grafico, saldo = self._tarjeta(banco, self.usuario_con)
        self.assertIn("900", tarjeta["account_balance"])
        self.assertTrue(grafico[0]["values"])
        self.assertEqual(saldo, 900.0)
        self.assertTrue(banco.with_user(self.usuario_con).last_statement_id)
        tarjeta, grafico, saldo = self._tarjeta(ventas, self.usuario_con)
        self.assertEqual(tarjeta["number_waiting"], 1)

        for diario in diarios:
            tarjeta, grafico, saldo = self._tarjeta(diario, self.usuario_sin)
            self.assertEqual(set(tarjeta), {"currency_id", "show_company"})
            self.assertFalse(grafico[0]["values"])
            self.assertFalse(saldo)
            self.assertFalse(diario.with_user(self.usuario_sin).last_statement_id)

        # Los demas diarios conservan su tarjeta, tambien al abrir todos juntos.
        todos = diarios | self.company_data["default_journal_cash"] | self.diario_otro
        self.env.invalidate_all()
        for datos in todos.with_user(self.usuario_sin).read(["kanban_dashboard"]):
            tarjeta = json.loads(datos["kanban_dashboard"])
            if datos["id"] == self.company_data["default_journal_cash"].id:
                self.assertIn("account_balance", tarjeta)

    # ------------------------------------------------------------------ quien marca
    def test_sin_el_permiso_no_se_desmarca_ni_se_marca(self):
        self.diario_sueldos.confidencial = True
        with self.assertRaises(AccessError):
            self.diario_sueldos.with_user(self.usuario_sin).write({"confidencial": False})
        self.assertTrue(self.diario_sueldos.confidencial)
        self.assertEqual(self._ve(self.usuario_sin, self.asiento_sueldos), (False, 0))
        with self.assertRaises(AccessError):
            self.diario_otro.with_user(self.usuario_sin).write({"confidencial": True})
        valores = {"name": "Nuevo", "code": "NVO", "type": "general"}
        Diario = self.env["account.journal"].with_user(self.usuario_sin)
        with self.assertRaises(AccessError):
            Diario.create(dict(valores, confidencial=True))
        with self.assertRaises(AccessError):
            Diario.with_context(default_confidencial=True).create(valores)

    def test_sin_el_permiso_se_edita_el_resto_del_diario(self):
        self.diario_sueldos.confidencial = True
        diario = self.diario_sueldos.with_user(self.usuario_sin)
        # El mismo valor no es un cambio: una importacion o un guardado lo repiten.
        diario.write({"name": "Sueldos y jornales", "confidencial": True})
        self.assertEqual(self.diario_sueldos.name, "Sueldos y jornales")
        nuevo = self.env["account.journal"].with_user(self.usuario_sin).create(
            {"name": "Nuevo", "code": "NVO", "type": "general", "confidencial": False}
        )
        self.assertFalse(nuevo.confidencial)

    def test_con_el_permiso_se_marca_y_se_desmarca(self):
        diario = self.diario_sueldos.with_user(self.usuario_con)
        diario.confidencial = True
        self.assertTrue(all(self._reglas().mapped("active")))
        diario.confidencial = False
        self.assertFalse(any(self._reglas().mapped("active")))

    def test_el_superusuario_carga_datos_sin_el_permiso(self):
        diario = self.diario_sueldos.with_user(self.usuario_sin).sudo()
        diario.confidencial = True
        self.assertTrue(all(self._reglas().mapped("active")))
        diario.confidencial = False
        self.assertFalse(any(self._reglas().mapped("active")))

    def test_la_casilla_es_de_solo_lectura_sin_el_permiso(self):
        vista = self.env.ref("account.view_account_journal_form")
        for usuario, solo_lectura in ((self.usuario_sin, True), (self.usuario_con, False)):
            arch = self.env["account.journal"].with_user(usuario).get_view(vista.id, "form")["arch"]
            nodos = etree.fromstring(arch).xpath("//field[@name='confidencial']")
            self.assertEqual(len(nodos), 1)
            self.assertEqual(nodos[0].get("readonly") in ("1", "True"), solo_lectura)
