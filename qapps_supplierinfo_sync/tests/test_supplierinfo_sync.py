# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestSupplierinfoSync(TransactionCase):
    """Recalculo de tarifas de proveedor desde la ultima compra confirmada.

    El core crea la tarifa una sola vez, con la moneda que tuviera el proveedor
    en ese momento, y convierte el precio: por eso quedan tarifas en la moneda
    de la compañia con un precio viejo congelado. El asistente corrige ese
    historico; que las compras nuevas no lo vuelvan a generar se prueba en
    test_sync_automatico.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        # La moneda de la compañia es la que Odoo le pone a una tarifa cuando el
        # proveedor no tiene moneda: se necesita otra distinta para probar.
        cls.uyu = cls.company.currency_id
        cls.usd = cls.env.ref("base.USD")
        if cls.usd == cls.uyu:
            cls.usd = cls.env.ref("base.EUR")
        cls.usd.active = True
        cls.proveedor = cls.env["res.partner"].create(
            {"name": "Proveedor del exterior", "supplier_rank": 1}
        )
        cls.producto = cls.env["product.product"].create(
            {"name": "Producto importado", "type": "consu", "purchase_ok": True}
        )

    def _crear_tarifa(self, moneda, precio, **valores):
        return self.env["product.supplierinfo"].create(
            dict(
                {
                    "partner_id": self.proveedor.id,
                    "product_tmpl_id": self.producto.product_tmpl_id.id,
                    "company_id": self.company.id,
                    "currency_id": moneda.id,
                    "price": precio,
                },
                **valores,
            )
        )

    def _congelar_tarifa(self, moneda, precio):
        """Deja la tarifa como la dejaba el core antes de este modulo.

        Con el modulo instalado la compra ya sincroniza la tarifa, asi que el
        estado que corrige el asistente —moneda ajena y precio viejo— solo puede
        venir de datos anteriores a la instalacion: se reproduce escribiendolo.
        """
        tarifa = self.producto.product_tmpl_id.seller_ids
        tarifa.ensure_one()
        tarifa.write({"currency_id": moneda.id, "price": precio})
        return tarifa

    def _crear_compra(self, moneda, precio, uom=None, cantidad=1, producto=None):
        producto = producto or self.producto
        orden = self.env["purchase.order"].create(
            {
                "partner_id": self.proveedor.id,
                "currency_id": moneda.id,
                "company_id": self.company.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": producto.id,
                            "name": producto.name,
                            "product_qty": cantidad,
                            "product_uom": (uom or producto.uom_po_id).id,
                            "price_unit": precio,
                            "date_planned": "2026-01-01",
                        },
                    )
                ],
            }
        )
        orden.button_confirm()
        return orden

    def _asistente(self, **valores):
        return self.env["qapps.supplierinfo.sync"].create(
            dict({"company_ids": [(6, 0, self.company.ids)]}, **valores)
        )

    def _lineas_de_tarifa(self, asistente):
        return asistente.line_ids.filtered(
            lambda l: l.tipo == "tarifa" and l.partner_id == self.proveedor
        )

    def test_propone_la_moneda_y_el_precio_de_la_compra(self):
        self._crear_compra(self.usd, 40.0)
        tarifa = self._congelar_tarifa(self.uyu, 1500.0)

        asistente = self._asistente()
        asistente.action_simular()
        lineas = self._lineas_de_tarifa(asistente)

        self.assertEqual(len(lineas), 1)
        self.assertEqual(lineas.supplierinfo_id, tarifa)
        self.assertEqual(lineas.currency_actual_id, self.uyu)
        self.assertEqual(lineas.currency_nueva_id, self.usd)
        self.assertEqual(lineas.precio_nuevo, 40.0)
        # Simular no escribe nada.
        self.assertEqual(tarifa.currency_id, self.uyu)
        self.assertEqual(tarifa.price, 1500.0)

    def test_aplicar_escribe_la_tarifa(self):
        self._crear_compra(self.usd, 40.0)
        tarifa = self._congelar_tarifa(self.uyu, 1500.0)

        asistente = self._asistente()
        asistente.action_simular()
        asistente.action_aplicar()

        self.assertEqual(tarifa.currency_id, self.usd)
        self.assertEqual(tarifa.price, 40.0)

    def test_toma_la_ultima_compra(self):
        self._crear_compra(self.usd, 40.0)
        ultima = self._crear_compra(self.usd, 45.0)
        tarifa = self._congelar_tarifa(self.uyu, 1500.0)

        asistente = self._asistente()
        asistente.action_simular()
        lineas = self._lineas_de_tarifa(asistente)

        self.assertEqual(lineas.precio_nuevo, 45.0)
        self.assertEqual(lineas.purchase_order_id, ultima)
        asistente.action_aplicar()
        self.assertEqual(tarifa.price, 45.0)

    def test_convierte_la_unidad_de_compra(self):
        docenas = self.env.ref("uom.product_uom_dozen")
        # Se compra 1 docena a 120: la tarifa se expresa en la unidad de compra
        # de la plantilla, o sea 10 por unidad.
        self._crear_compra(self.usd, 120.0, uom=docenas)
        self._congelar_tarifa(self.uyu, 1500.0)

        asistente = self._asistente()
        asistente.action_simular()

        self.assertEqual(self._lineas_de_tarifa(asistente).precio_nuevo, 10.0)

    def test_no_toca_las_que_ya_coinciden(self):
        # La compra ya deja la tarifa con su moneda y su precio.
        self._crear_compra(self.usd, 40.0)

        asistente = self._asistente()
        asistente.action_simular()

        self.assertFalse(self._lineas_de_tarifa(asistente))

    def test_con_la_opcion_apagada_tambien_actualiza_el_precio_viejo(self):
        self._crear_compra(self.usd, 40.0)
        tarifa = self._congelar_tarifa(self.usd, 30.0)

        asistente = self._asistente(solo_moneda_distinta=False)
        asistente.action_simular()
        lineas = self._lineas_de_tarifa(asistente)

        self.assertEqual(lineas.precio_nuevo, 40.0)
        asistente.action_aplicar()
        self.assertEqual(tarifa.price, 40.0)

    def test_ignora_las_tarifas_sin_compra(self):
        self._crear_tarifa(self.uyu, 1500.0)

        asistente = self._asistente()
        asistente.action_simular()

        self.assertFalse(self._lineas_de_tarifa(asistente))

    def test_ignora_los_presupuestos_sin_confirmar(self):
        self._crear_tarifa(self.uyu, 1500.0)
        self.env["purchase.order"].create(
            {
                "partner_id": self.proveedor.id,
                "currency_id": self.usd.id,
                "company_id": self.company.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.producto.id,
                            "name": self.producto.name,
                            "product_qty": 1,
                            "product_uom": self.producto.uom_po_id.id,
                            "price_unit": 40.0,
                            "date_planned": "2026-01-01",
                        },
                    )
                ],
            }
        )

        asistente = self._asistente()
        asistente.action_simular()

        self.assertFalse(self._lineas_de_tarifa(asistente))

    def _lineas_de_moneda(self, asistente):
        return asistente.line_ids.filtered(
            lambda l: l.tipo == "proveedor" and l.partner_id == self.proveedor
        )

    def test_completa_la_moneda_del_proveedor(self):
        self._crear_compra(self.usd, 40.0)
        # Estado previo al modulo: compras viejas sin que nadie completara la
        # moneda del proveedor.
        self.proveedor.with_company(self.company).property_purchase_currency_id = False
        self.assertFalse(self.proveedor.property_purchase_currency_id)

        asistente = self._asistente()
        asistente.action_simular()
        # La base puede traer compras de otros proveedores: se mira solo el propio.
        linea = self._lineas_de_moneda(asistente)

        self.assertEqual(len(linea), 1)
        self.assertEqual(linea.currency_nueva_id, self.usd)
        asistente.action_aplicar()
        self.assertEqual(
            self.proveedor.with_company(self.company).property_purchase_currency_id,
            self.usd,
        )

    def test_no_propone_moneda_si_ya_esta_cargada(self):
        self.proveedor.with_company(self.company).property_purchase_currency_id = self.usd
        self._crear_compra(self.usd, 40.0)

        asistente = self._asistente()
        asistente.action_simular()

        self.assertFalse(self._lineas_de_moneda(asistente))

    def test_aplicar_sin_simular_avisa(self):
        asistente = self._asistente()
        with self.assertRaises(UserError):
            asistente.action_aplicar()

    def _producto_con_variantes(self):
        atributo = self.env["product.attribute"].create(
            {
                "name": "Color de prueba",
                "value_ids": [(0, 0, {"name": "Rojo"}), (0, 0, {"name": "Azul"})],
            }
        )
        plantilla = self.env["product.template"].create(
            {
                "name": "Producto con variantes",
                "type": "consu",
                "purchase_ok": True,
                "attribute_line_ids": [
                    (
                        0,
                        0,
                        {
                            "attribute_id": atributo.id,
                            "value_ids": [(6, 0, atributo.value_ids.ids)],
                        },
                    )
                ],
            }
        )
        self.assertEqual(len(plantilla.product_variant_ids), 2)
        return plantilla.product_variant_ids

    def _propuestas(self, asistente):
        return {
            linea.supplierinfo_id: (linea.currency_nueva_id, linea.precio_nuevo)
            for linea in self._lineas_de_tarifa(asistente)
        }

    def test_escalas_cada_una_toma_su_ultima_compra(self):
        self._crear_compra(self.usd, 5.0, cantidad=1)
        self._crear_compra(self.usd, 4.0, cantidad=20)
        ultima = self._crear_compra(self.usd, 4.5, cantidad=30)
        self.producto.product_tmpl_id.seller_ids.unlink()
        de_1, de_10, de_100 = (
            self._crear_tarifa(self.uyu, precio, min_qty=minimo)
            for minimo, precio in ((1, 100.0), (10, 90.0), (100, 80.0))
        )

        asistente = self._asistente()
        asistente.action_simular()

        # A la de 100 nunca se llego: queda como esta.
        self.assertEqual(
            self._propuestas(asistente),
            {de_1: (self.usd, 5.0), de_10: (self.usd, 4.5)},
        )
        linea = asistente.line_ids.filtered(lambda l: l.supplierinfo_id == de_10)
        self.assertEqual(linea.purchase_order_id, ultima)
        self.assertEqual(linea.min_qty, 10)
        asistente.action_aplicar()
        self.assertEqual([de_1.price, de_10.price, de_100.price], [5.0, 4.5, 80.0])
        self.assertEqual(de_100.currency_id, self.uyu)

    def test_variantes_cada_una_toma_su_ultima_compra(self):
        roja, azul = self._producto_con_variantes()
        self._crear_compra(self.usd, 7.0, producto=azul)
        self._crear_compra(self.usd, 5.0, producto=roja)
        plantilla = roja.product_tmpl_id
        plantilla.seller_ids.unlink()
        comun = {"product_tmpl_id": plantilla.id}
        de_todas = self._crear_tarifa(self.uyu, 50.0, **comun)
        de_roja = self._crear_tarifa(self.uyu, 100.0, product_id=roja.id, **comun)
        de_azul = self._crear_tarifa(self.uyu, 200.0, product_id=azul.id, **comun)

        asistente = self._asistente()
        asistente.action_simular()

        self.assertEqual(
            self._propuestas(asistente),
            {de_roja: (self.usd, 5.0), de_azul: (self.usd, 7.0)},
        )
        linea = asistente.line_ids.filtered(lambda l: l.supplierinfo_id == de_roja)
        self.assertEqual(linea.product_id, roja)
        asistente.action_aplicar()
        self.assertEqual(
            [de_todas.price, de_roja.price, de_azul.price], [50.0, 5.0, 7.0]
        )

    def test_tarifa_compartida_toma_la_compra_mas_reciente(self):
        self._crear_compra(self.usd, 40.0)
        self.producto.product_tmpl_id.seller_ids.unlink()
        compartida = self._crear_tarifa(self.uyu, 1500.0, company_id=False)

        asistente = self._asistente()
        asistente.action_simular()

        self.assertEqual(self._propuestas(asistente), {compartida: (self.usd, 40.0)})
