# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged
from odoo.tests.common import TransactionCase, new_test_user


def _modulo_instalado(env, nombre):
    return bool(env["ir.module.module"].search_count([("name", "=", nombre), ("state", "=", "installed")]))


@tagged("post_install", "-at_install")
class TestEscanerStock(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.stock = cls.env.ref("stock.stock_location_stock")
        cls.clientes = cls.env.ref("stock.stock_location_customers")
        cls.tipo_salida = cls.env.ref("stock.picking_type_out")
        cls.prod_a = cls.env["product.product"].create(
            {"name": "Artículo A", "type": "product", "default_code": "ESC-A", "barcode": "7790000000011"}
        )
        cls.prod_b = cls.env["product.product"].create(
            {"name": "Artículo B", "type": "product", "default_code": "ESC-B", "barcode": "7790000000028"}
        )
        cls.prod_otro = cls.env["product.product"].create(
            {"name": "Artículo fuera", "type": "product", "barcode": "7790000000035"}
        )
        cls.picking = cls._entrega([(cls.prod_a, 3), (cls.prod_b, 1)], "S-ESC-001")

    @classmethod
    def _entrega(cls, lineas, origen):
        """lineas: (producto, cantidad) o (producto, cantidad, valores extra del movimiento)."""
        moves = []
        for linea in lineas:
            producto, cantidad = linea[:2]
            valores = {
                "name": producto.name, "product_id": producto.id, "product_uom_qty": cantidad,
                "product_uom": producto.uom_id.id, "location_id": cls.stock.id, "location_dest_id": cls.clientes.id,
            }
            valores.update(linea[2] if len(linea) > 2 else {})
            moves.append(Command.create(valores))
        picking = cls.env["stock.picking"].create({
            "picking_type_id": cls.tipo_salida.id,
            "location_id": cls.stock.id,
            "location_dest_id": cls.clientes.id,
            "origin": origen,
            "move_ids": moves,
        })
        picking.action_confirm()
        return picking

    def _linea(self, datos, producto):
        return next(x for x in datos["lineas"] if x["codigo"] == producto.default_code)

    def test_buscar_por_pedido_y_por_nombre(self):
        self.assertEqual([x["id"] for x in self.env["stock.picking"].escaner_buscar("s-esc-001")], [self.picking.id])
        self.assertEqual([x["id"] for x in self.env["stock.picking"].escaner_buscar(self.picking.name)], [self.picking.id])
        self.assertFalse(self.env["stock.picking"].escaner_buscar("NO-EXISTE"))

    def test_escanear_suma_y_no_toca_la_cantidad_del_movimiento(self):
        cantidad_antes = self.picking.move_ids.mapped("quantity")
        res = self.picking.escaner_escanear("7790000000011", 2)
        self.assertTrue(res["ok"])
        linea = self._linea(res["datos"], self.prod_a)
        self.assertEqual((linea["escaneada"], linea["pendiente"]), (2, 1))
        self.assertEqual(self.picking.move_ids.mapped("quantity"), cantidad_antes)
        self.assertFalse(any(self.picking.move_ids.mapped("picked")))
        self.assertFalse(res["datos"]["completo"])

    def test_completo(self):
        self.picking.escaner_escanear("7790000000011", 3)
        res = self.picking.escaner_escanear("ESC-B", 1)
        self.assertTrue(res["datos"]["completo"])

    def test_articulo_que_no_corresponde(self):
        res = self.picking.escaner_escanear("7790000000035", 1)
        self.assertFalse(res["ok"])
        self.assertFalse(any(x["escaneada"] for x in res["datos"]["lineas"]))

    def test_codigo_desconocido(self):
        res = self.picking.escaner_escanear("000", 1)
        self.assertFalse(res["ok"])

    def test_no_deja_pasarse_de_lo_pedido(self):
        self.picking.escaner_escanear("7790000000011", 2)
        res = self.picking.escaner_escanear("7790000000011", 2)
        self.assertFalse(res["ok"])
        self.assertEqual(self._linea(res["datos"], self.prod_a)["escaneada"], 2)

    def test_avisos_sin_decimales_de_mas(self):
        """Las unidades enteras van sin decimales; las que se fraccionan los conservan."""
        res = self.picking.escaner_escanear("ESC-A", 1)
        self.assertIn("Artículo A: 1. Faltan 2.", res["mensaje"])
        res = self.picking.escaner_escanear("ESC-A", 10)
        self.assertIn("Quedan 2 y se escanearon 10.", res["mensaje"])

        kilo = self.env.ref("uom.product_uom_kgm")
        granel = self.env["product.product"].create({
            "name": "Granel", "type": "product", "default_code": "ESC-KG", "uom_id": kilo.id, "uom_po_id": kilo.id,
        })
        entrega = self._entrega([(granel, 20.25)], "S-ESC-KG")
        res = entrega.escaner_escanear("ESC-KG", 1.5)
        self.assertIn("Granel: 1.5. Faltan 18.75.", res["mensaje"])
        res = entrega.escaner_escanear("ESC-KG", 18.75)
        self.assertIn("Granel: 18.75. Faltan 0.", res["mensaje"])

    def test_aviso_al_validar_sin_decimales_de_mas(self):
        self._con_stock()
        self.picking.action_assign()
        self.picking.escaner_escanear("ESC-A", 1)
        with self.assertRaisesRegex(UserError, r"Artículo A: controlado 1, a procesar 3\n"):
            self.picking.button_validate()

    def test_deshacer_y_reiniciar(self):
        res = self.picking.escaner_escanear("7790000000011", 2)
        res = self.picking.escaner_deshacer(res["move_id"], 2)
        self.assertEqual(self._linea(res["datos"], self.prod_a)["escaneada"], 0)
        self.picking.escaner_escanear("7790000000028", 1)
        res = self.picking.escaner_reiniciar()
        self.assertFalse(any(x["escaneada"] for x in res["datos"]["lineas"]))

    def test_operacion_cerrada(self):
        self.picking.action_cancel()
        with self.assertRaises(UserError):
            self.picking.escaner_escanear("7790000000011", 1)

    def test_codigo_adicional_de_product_multi_barcode(self):
        if not _modulo_instalado(self.env, "product_multi_barcode"):
            self.skipTest("product_multi_barcode no está instalado en esta base")
        self.prod_a.barcode_ids = [Command.create({"name": "ESC-CAJA-A", "sequence": 10})]
        self.assertEqual(self.prod_a.barcode, "7790000000011", "el código principal sigue siendo el mismo")
        res = self.picking.escaner_escanear("ESC-CAJA-A", 1)
        self.assertTrue(res["ok"], res["mensaje"])
        self.assertEqual(self._linea(res["datos"], self.prod_a)["escaneada"], 1)

    def test_mismo_producto_en_dos_movimientos(self):
        picking = self._entrega(
            [(self.prod_a, 2, {"description_picking": "primera"}), (self.prod_a, 3, {"description_picking": "segunda"})],
            "S-ESC-002",
        )
        primero, segundo = picking.move_ids.sorted("id")
        self.assertEqual(len(picking.move_ids), 2, "los dos movimientos no se tienen que fusionar al confirmar")
        res = picking.escaner_escanear("7790000000011", 3)
        self.assertTrue(res["ok"])
        self.assertEqual((primero.escaner_cantidad, segundo.escaner_cantidad), (2, 1))
        self.assertEqual(res["move_id"], segundo.id)
        res = picking.escaner_escanear("7790000000011", 3)
        self.assertFalse(res["ok"], "quedan 2 entre los dos movimientos: 3 se pasa")
        self.assertEqual((primero.escaner_cantidad, segundo.escaner_cantidad), (2, 1))
        res = picking.escaner_escanear("7790000000011", 2)
        self.assertTrue(res["datos"]["completo"])
        self.assertEqual((primero.escaner_cantidad, segundo.escaner_cantidad), (2, 3))
        picking.escaner_deshacer(res["move_id"], 2)
        picking.escaner_deshacer(segundo.id, 3)
        self.assertEqual(
            (primero.escaner_cantidad, segundo.escaner_cantidad), (0, 0),
            "deshacer un escaneo repartido entre dos movimientos lo deshace entero",
        )

    def test_unidad_del_movimiento_distinta_de_la_del_producto(self):
        docena = self.env.ref("uom.product_uom_dozen")
        picking = self._entrega([(self.prod_a, 1, {"product_uom": docena.id})], "S-ESC-003")
        res = picking.escaner_escanear("7790000000011", 1)
        linea = self._linea(res["datos"], self.prod_a)
        self.assertEqual((linea["pedida"], linea["escaneada"], linea["pendiente"]), (12, 1, 11))
        res = picking.escaner_escanear("7790000000011", 12)
        self.assertFalse(res["ok"], "quedan 11 unidades de la docena")
        self.assertTrue(picking.escaner_escanear("7790000000011", 11)["datos"]["completo"])
        self.assertEqual(picking.move_ids.product_uom_qty, 1)

    def test_cantidad_cero_negativa_o_invalida(self):
        for cantidad in (0, -1, "abc", None):
            res = self.picking.escaner_escanear("7790000000011", cantidad)
            self.assertFalse(res["ok"], cantidad)
        self.assertFalse(any(self.picking.move_ids.mapped("escaner_cantidad")))
        res = self.picking.escaner_escanear("7790000000011", 1)
        res = self.picking.escaner_deshacer(res["move_id"], -5)
        self.assertFalse(res["ok"])
        self.assertEqual(self._linea(res["datos"], self.prod_a)["escaneada"], 1, "deshacer en negativo no suma")

    def test_usuario_sin_acceso_a_la_entrega(self):
        otra = self.env["res.company"].create({"name": "Compañía del escáner"})
        tipo_otra = self.env["stock.picking.type"].search(
            [("code", "=", "outgoing"), ("company_id", "=", otra.id)], limit=1
        )
        picking_otra = self.env["stock.picking"].with_company(otra).create({
            "picking_type_id": tipo_otra.id,
            "location_id": tipo_otra.default_location_src_id.id,
            "location_dest_id": self.clientes.id,
            "origin": "S-ESC-OTRA",
            "move_ids": [Command.create({
                "name": self.prod_a.name, "product_id": self.prod_a.id, "product_uom_qty": 1,
                "product_uom": self.prod_a.uom_id.id, "location_id": tipo_otra.default_location_src_id.id,
                "location_dest_id": self.clientes.id, "company_id": otra.id,
            })],
        })
        picking_otra.action_confirm()
        usuario = new_test_user(
            self.env, login="escaner_deposito", groups="stock.group_stock_user",
            company_id=self.env.company.id, company_ids=[Command.set(self.env.company.ids)],
        )
        Picking = self.env["stock.picking"].with_user(usuario)
        # control: el mismo usuario sí puede controlar una entrega de su compañía
        self.assertTrue(self.picking.with_user(usuario).escaner_escanear("7790000000011", 1)["ok"])
        self.assertFalse(Picking.escaner_buscar("S-ESC-OTRA"))
        self.assertNotIn(picking_otra.id, [x["id"] for x in Picking.escaner_pendientes_pagina(0, 1000)["items"]])
        with self.assertRaises(AccessError):
            picking_otra.with_user(usuario).escaner_datos()
        with self.assertRaises(AccessError):
            picking_otra.with_user(usuario).escaner_escanear("7790000000011", 1)
        self.assertFalse(picking_otra.move_ids.escaner_cantidad)

    def _validar(self, picking):
        picking.action_assign()
        self.assertEqual(picking.state, "assigned")
        res = picking.button_validate()
        self.assertIs(res, True, "valida directo, sin asistente de entrega parcial")
        self.assertEqual(picking.state, "done")
        self.assertFalse(picking.backorder_ids)
        return sorted((m.product_id.id, m.quantity, m.state) for m in picking.move_ids)

    def _con_stock(self):
        Quant = self.env["stock.quant"]
        for producto in (self.prod_a, self.prod_b):
            Quant._update_available_quantity(producto, self.stock, 20)

    def test_sin_controlar_valida_como_siempre(self):
        # caso hermano: una operacion que nadie escaneo (ventas de mostrador) no cambia
        self._con_stock()
        sin_controlar = self._entrega([(self.prod_a, 3), (self.prod_b, 1)], "S-ESC-004")
        self.assertFalse(sin_controlar.escaner_controlado)
        self.assertEqual(
            self._validar(sin_controlar),
            sorted([(self.prod_a.id, 3, "done"), (self.prod_b.id, 1, "done")]),
        )

    def test_controlado_completo_valida_directo(self):
        self._con_stock()
        self.picking.action_assign()
        self.picking.escaner_escanear("7790000000011", 3)
        self.picking.escaner_escanear("7790000000028", 1)
        self._validar(self.picking)

    def test_no_valida_mas_de_lo_controlado(self):
        self._con_stock()
        self.picking.action_assign()
        self.picking.escaner_escanear("7790000000011", 1)
        self.assertTrue(self.picking.escaner_controlado)
        with self.assertRaisesRegex(UserError, "Artículo A: controlado 1"):
            self.picking.button_validate()
        self.assertEqual(self.picking.state, "assigned")

    def test_articulo_sin_escanear_se_carga_a_mano(self):
        # B no se escanea (por ejemplo, no tiene codigo): su cantidad a mano no la frena el control
        self._con_stock()
        self.picking.action_assign()
        self.picking.escaner_escanear("7790000000011", 3)
        self._validar(self.picking)

    def test_pasar_lo_controlado_y_dejar_pendiente(self):
        self._con_stock()
        picking = self.picking
        picking.action_assign()
        picking.escaner_escanear("7790000000011", 1)
        res = picking.escaner_aplicar()
        self.assertTrue(res["ok"])
        mov_a = picking.move_ids.filtered(lambda m: m.product_id == self.prod_a)
        mov_b = picking.move_ids.filtered(lambda m: m.product_id == self.prod_b)
        self.assertEqual((mov_a.quantity, mov_b.quantity), (1, 0))
        accion = picking.button_validate()
        self.assertIsInstance(accion, dict, "con lo controlado incompleto ofrece dejar pendiente")
        Form(self.env[accion["res_model"]].with_context(accion["context"])).save().process()
        self.assertEqual(picking.state, "done")
        self.assertEqual(
            sorted((m.product_id.id, m.quantity) for m in picking.move_ids if m.state == "done"),
            [(self.prod_a.id, 1)],
        )
        pendiente = picking.backorder_ids
        self.assertEqual(
            sorted((m.product_id.id, m.product_uom_qty) for m in pendiente.move_ids),
            sorted([(self.prod_a.id, 2), (self.prod_b.id, 1)]),
        )

    def test_pasar_lo_controlado_en_la_unidad_del_movimiento(self):
        docena = self.env.ref("uom.product_uom_dozen")
        picking = self._entrega([(self.prod_a, 1, {"product_uom": docena.id})], "S-ESC-005")
        picking.escaner_escanear("7790000000011", 6)
        picking.escaner_aplicar()
        self.assertAlmostEqual(picking.move_ids.quantity, 0.5)

    def test_pasar_sin_nada_controlado(self):
        self.assertFalse(self.picking.escaner_aplicar()["ok"])
        with self.assertRaises(UserError):
            self.picking.action_escaner_aplicar()

    def test_reiniciar_desde_la_operacion_libera_la_validacion(self):
        self._con_stock()
        self.picking.action_assign()
        self.picking.escaner_escanear("7790000000011", 1)
        self.picking.action_escaner_reiniciar()
        self.assertFalse(self.picking.escaner_controlado)
        self._validar(self.picking)

    def _pasar_y_reiniciar(self):
        """Escanea 1 de 3 de A, pasa lo controlado (A queda en 1, B en 0) y reinicia el control."""
        self._con_stock()
        picking = self.picking
        picking.action_assign()
        picking.escaner_escanear("7790000000011", 1)
        picking.escaner_aplicar()
        picking.action_escaner_reiniciar()
        mov_a = picking.move_ids.filtered(lambda m: m.product_id == self.prod_a)
        mov_b = picking.move_ids.filtered(lambda m: m.product_id == self.prod_b)
        self.assertEqual((mov_a.escaner_cantidad, mov_a.quantity), (0, 1))
        return picking, mov_a, mov_b

    def test_reiniciar_despues_de_pasar_no_valida_lo_pasado(self):
        # la cantidad que ya se paso queda despues del reinicio y ya no tiene control que la respalde
        picking, mov_a, _mov_b = self._pasar_y_reiniciar()
        self.assertTrue(mov_a.escaner_aplicado)
        with self.assertRaisesRegex(UserError, "Artículo A: controlado 0"):
            picking.button_validate()
        self.assertEqual(picking.state, "assigned")
        self.assertEqual(mov_a.quantity, 1, "no toca la cantidad ni la reserva")

    def test_reiniciar_despues_de_pasar_y_volver_a_escanear(self):
        picking, mov_a, _mov_b = self._pasar_y_reiniciar()
        picking.escaner_escanear("7790000000011", 2)
        picking.escaner_aplicar()
        self.assertEqual(mov_a.quantity, 2)
        accion = picking.button_validate()
        Form(self.env[accion["res_model"]].with_context(accion["context"])).save().process()
        self.assertEqual(
            sorted((m.product_id.id, m.quantity) for m in picking.move_ids if m.state == "done"),
            [(self.prod_a.id, 2)],
        )

    def test_reiniciar_despues_de_pasar_en_cero_queda_pendiente(self):
        # salida sin volver a escanear: A en cero queda pendiente; B, que nunca se escaneo, se carga a mano
        picking, mov_a, mov_b = self._pasar_y_reiniciar()
        self.assertFalse(mov_b.escaner_aplicado)
        mov_a.quantity = 0
        mov_b.quantity = 1
        accion = picking.button_validate()
        Form(self.env[accion["res_model"]].with_context(accion["context"])).save().process()
        self.assertEqual(
            sorted((m.product_id.id, m.quantity) for m in picking.move_ids if m.state == "done"),
            [(self.prod_b.id, 1)],
        )
        self.assertEqual(
            [(m.product_id.id, m.product_uom_qty) for m in picking.backorder_ids.move_ids],
            [(self.prod_a.id, 3)],
        )
        pendiente = picking.backorder_ids
        self.assertFalse(pendiente.move_ids.escaner_aplicado, "la marca no pasa a lo pendiente")
        pendiente.move_ids.quantity = 3
        pendiente.button_validate()
        self.assertEqual(pendiente.state, "done", "el pendiente se valida a mano sin escanear")

    def test_pasado_y_puesto_en_cero_el_control_no_viaja_al_pendiente(self):
        # lo controlado de un movimiento que no se proceso no salio: el pendiente se vuelve a controlar
        self._con_stock()
        picking = self.picking
        picking.action_assign()
        picking.escaner_escanear("7790000000011", 1)
        picking.escaner_aplicar()
        mov_a = picking.move_ids.filtered(lambda m: m.product_id == self.prod_a)
        mov_b = picking.move_ids.filtered(lambda m: m.product_id == self.prod_b)
        self.assertEqual((mov_a.escaner_cantidad, mov_a.quantity), (1, 1))
        mov_a.quantity = 0
        mov_b.quantity = 1
        accion = picking.button_validate()
        Form(self.env[accion["res_model"]].with_context(accion["context"])).save().process()
        pendiente = picking.backorder_ids
        self.assertEqual(pendiente.move_ids, mov_a, "Odoo mueve entero al pendiente el movimiento sin procesar")
        self.assertEqual(mov_a.escaner_cantidad, 0, "el control no viaja al pendiente")
        self.assertFalse(mov_a.escaner_aplicado)
        mov_a.quantity = 3
        pendiente.button_validate()
        self.assertEqual(pendiente.state, "done", "el pendiente se valida a mano sin escanear")

    def test_pendientes_por_pagina(self):
        self._con_stock()
        nuevas = self.env["stock.picking"]
        for n in range(3):
            nueva = self._entrega([(self.prod_a, 1)], "S-ESC-PAG-%s" % n)
            nueva.action_assign()
            nuevas |= nueva
        Picking = self.env["stock.picking"]
        total = Picking.search_count(
            [("state", "=", "assigned"), ("picking_type_code", "in", ("outgoing", "incoming"))]
        )
        vistos = []
        # tope de vueltas: si el offset no se respeta, hay_mas no baja nunca y el test no tiene que colgarse
        for offset in range(0, total + 2, 2):
            pagina = Picking.escaner_pendientes_pagina(offset, 2)
            self.assertEqual(pagina["offset"], offset)
            self.assertLessEqual(len(pagina["items"]), 2)
            vistos += [x["id"] for x in pagina["items"]]
            if not pagina["hay_mas"]:
                break
        self.assertFalse(pagina["hay_mas"], "la ultima pagina dice que no hay mas")
        self.assertEqual(len(vistos), total)
        self.assertEqual(len(set(vistos)), total, "sin repetidos entre paginas")
        self.assertTrue(set(nuevas.ids) <= set(vistos))

    def test_buscar_por_parte_del_numero(self):
        numero = self.picking.name.rsplit("/", 1)[-1]
        self.assertIn(self.picking.id, [x["id"] for x in self.env["stock.picking"].escaner_buscar(numero)])
        self.assertIn(self.picking.id, [x["id"] for x in self.env["stock.picking"].escaner_buscar("ESC-001")])
        # lo exacto gana: con el numero completo trae solo esa operacion
        otra = self._entrega([(self.prod_a, 1)], "S-ESC-0010")
        self.assertEqual(
            [x["id"] for x in self.env["stock.picking"].escaner_buscar("S-ESC-001")], [self.picking.id]
        )
        self.assertIn(otra.id, [x["id"] for x in self.env["stock.picking"].escaner_buscar("ESC-00")])
