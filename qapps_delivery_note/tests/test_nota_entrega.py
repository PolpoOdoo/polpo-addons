# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestNotaEntrega(TransactionCase):
    """La nota escrita en el pedido tiene que llegar a quien entrega.

    El nativo no la propaga: la nota de la entrega es interna y solo se imprime en
    la hoja de operaciones, no en la orden de entrega que ve el cliente.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cliente = cls.env["res.partner"].create({"name": "Cliente de prueba"})
        cls.producto = cls.env["product.product"].create(
            {"name": "Producto entregable", "type": "product"}
        )

    def _pedido(self, nota=False):
        return self.env["sale.order"].create(
            {
                "partner_id": self.cliente.id,
                "nota_entrega": nota,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.producto.id,
                            "product_uom_qty": 1,
                        },
                    )
                ],
            }
        )

    def test_la_nota_del_pedido_viaja_a_la_entrega(self):
        pedido = self._pedido("Entregar por la puerta de atrás")

        pedido.action_confirm()

        self.assertTrue(pedido.picking_ids)
        self.assertEqual(
            pedido.picking_ids.nota_entrega, "Entregar por la puerta de atrás"
        )

    def test_escribirla_despues_de_confirmar_tambien_la_propaga(self):
        pedido = self._pedido()
        pedido.action_confirm()
        self.assertFalse(pedido.picking_ids.nota_entrega)

        pedido.nota_entrega = "Llamar antes de salir"

        self.assertEqual(pedido.picking_ids.nota_entrega, "Llamar antes de salir")

    def test_corregirla_actualiza_la_entrega_pendiente(self):
        pedido = self._pedido("Original")
        pedido.action_confirm()

        pedido.nota_entrega = "Corregida"

        self.assertEqual(pedido.picking_ids.nota_entrega, "Corregida")

    def test_no_toca_las_entregas_cerradas(self):
        pedido = self._pedido("Original")
        pedido.action_confirm()
        entrega = pedido.picking_ids
        entrega.action_cancel()

        pedido.nota_entrega = "Corregida"

        self.assertEqual(entrega.state, "cancel")
        self.assertEqual(entrega.nota_entrega, "Original")

    def test_no_toca_la_entrega_hecha_y_si_la_pendiente(self):
        pedido = self._pedido("Original")
        pedido.order_line.product_uom_qty = 2
        pedido.action_confirm()
        hecha = pedido.picking_ids
        hecha.move_ids.quantity_done = 1
        hecha._action_done()
        pendiente = pedido.picking_ids - hecha
        self.assertEqual(hecha.state, "done")
        self.assertTrue(pendiente)

        pedido.nota_entrega = "Corregida"

        self.assertEqual(hecha.nota_entrega, "Original")
        self.assertEqual(pendiente.nota_entrega, "Corregida")

    def test_un_pedido_sin_nota_no_escribe_nada(self):
        pedido = self._pedido()

        pedido.action_confirm()

        self.assertFalse(pedido.picking_ids.nota_entrega)

    def test_no_pisa_la_nota_interna_de_la_entrega(self):
        pedido = self._pedido("Para el cliente")
        pedido.action_confirm()
        entrega = pedido.picking_ids
        entrega.note = "<p>Anotación del depósito</p>"

        pedido.nota_entrega = "Corregida"

        self.assertEqual(entrega.nota_entrega, "Corregida")
        self.assertIn("Anotación del depósito", entrega.note)

    def test_sale_impresa_en_la_orden_de_entrega(self):
        pedido = self._pedido("Dejar en portería")
        pedido.action_confirm()

        html = self.env["ir.actions.report"]._render_qweb_html(
            "stock.report_deliveryslip", pedido.picking_ids.ids
        )[0]

        self.assertIn("Dejar en portería", html.decode())
