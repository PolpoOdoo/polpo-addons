# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestSyncAutomatico(TransactionCase):
    """Al confirmar una compra, la tarifa y la moneda del proveedor la siguen.

    El core crea la tarifa una sola vez y despues la ignora: ni precio ni moneda.
    Estas pruebas cubren el comportamiento permanente; el asistente que corrige
    lo historico se prueba aparte.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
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

    def _compra(
        self, moneda, precio, uom=None, partner=None, cantidad=1, producto=None
    ):
        producto = producto or self.producto
        orden = self.env["purchase.order"].create(
            {
                "partner_id": (partner or self.proveedor).id,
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

    def _tarifas(self):
        return self.producto.product_tmpl_id.seller_ids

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

    def test_la_tarifa_nueva_nace_con_la_moneda_de_la_orden(self):
        # Sin este modulo el core la crearia en la moneda de la compañia y
        # convirtiendo el precio, porque el proveedor no tiene moneda cargada.
        self._compra(self.usd, 40.0)

        tarifa = self._tarifas()
        self.assertEqual(len(tarifa), 1)
        self.assertEqual(tarifa.currency_id, self.usd)
        self.assertEqual(tarifa.price, 40.0)

    def test_actualiza_la_tarifa_que_ya_existia(self):
        tarifa = self._crear_tarifa(self.uyu, 1500.0)

        self._compra(self.usd, 40.0)

        self.assertEqual(tarifa.currency_id, self.usd)
        self.assertEqual(tarifa.price, 40.0)

    def test_manda_siempre_la_ultima_compra(self):
        self._compra(self.usd, 40.0)

        self._compra(self.uyu, 1600.0)

        tarifa = self._tarifas()
        self.assertEqual(len(tarifa), 1)
        self.assertEqual(tarifa.currency_id, self.uyu)
        self.assertEqual(tarifa.price, 1600.0)

    def test_completa_la_moneda_del_proveedor(self):
        self.assertFalse(self.proveedor.property_purchase_currency_id)

        self._compra(self.usd, 40.0)

        self.assertEqual(
            self.proveedor.with_company(self.company).property_purchase_currency_id,
            self.usd,
        )

    def test_pisa_la_moneda_del_proveedor_ya_cargada(self):
        # La moneda de la ultima compra manda, este cargada o no.
        self.proveedor.with_company(self.company).property_purchase_currency_id = (
            self.uyu
        )

        self._compra(self.usd, 40.0)

        self.assertEqual(
            self.proveedor.with_company(self.company).property_purchase_currency_id,
            self.usd,
        )

    def test_no_toca_la_moneda_de_otra_compania(self):
        otra = self.env["res.company"].create({"name": "Otra compañía"})

        self._compra(self.usd, 40.0)

        self.assertFalse(
            self.proveedor.with_company(otra).property_purchase_currency_id
        )

    def test_expresa_el_precio_en_la_unidad_de_compra(self):
        docenas = self.env.ref("uom.product_uom_dozen")

        # Una docena a 120: la tarifa va en la unidad de compra, o sea 10.
        self._compra(self.usd, 120.0, uom=docenas)

        self.assertEqual(self._tarifas().price, 10.0)

    def test_la_tarifa_de_un_contacto_va_a_la_empresa_madre(self):
        contacto = self.env["res.partner"].create(
            {"name": "Compras", "parent_id": self.proveedor.id}
        )

        self._compra(self.usd, 40.0, partner=contacto)

        tarifa = self._tarifas()
        self.assertEqual(tarifa.partner_id, self.proveedor)
        self.assertEqual(
            self.proveedor.with_company(self.company).property_purchase_currency_id,
            self.usd,
        )

    def test_no_toca_las_tarifas_vencidas(self):
        # Una tarifa con vigencia cerrada es el precio de otro periodo: se deja.
        # El core tampoco crea una nueva, porque el proveedor ya figura en el
        # producto.
        vencida = self._crear_tarifa(self.uyu, 1500.0, date_end="2020-12-31")

        self._compra(self.usd, 40.0)

        self.assertEqual(vencida.currency_id, self.uyu)
        self.assertEqual(vencida.price, 1500.0)

    def test_no_toca_las_tarifas_de_otro_proveedor(self):
        otro = self.env["res.partner"].create({"name": "Otro", "supplier_rank": 1})
        ajena = self.env["product.supplierinfo"].create(
            {
                "partner_id": otro.id,
                "product_tmpl_id": self.producto.product_tmpl_id.id,
                "company_id": self.company.id,
                "currency_id": self.uyu.id,
                "price": 1500.0,
            }
        )

        self._compra(self.usd, 40.0)

        self.assertEqual(ajena.currency_id, self.uyu)
        self.assertEqual(ajena.price, 1500.0)
        self.assertFalse(otro.with_company(self.company).property_purchase_currency_id)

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

    def _crear_escalas(self):
        return [
            self._crear_tarifa(self.uyu, precio, min_qty=minimo)
            for minimo, precio in ((1, 100.0), (10, 90.0), (100, 80.0))
        ]

    def _assert_tarifas(self, tarifas, esperadas):
        self.assertEqual([(t.currency_id, t.price) for t in tarifas], esperadas)

    def test_escalas_solo_cambia_la_que_corresponde_a_la_cantidad(self):
        escalas = self._crear_escalas()

        self._compra(self.uyu, 105.0, cantidad=1)
        self._assert_tarifas(
            escalas, [(self.uyu, 105.0), (self.uyu, 90.0), (self.uyu, 80.0)]
        )

        self._compra(self.uyu, 95.0, cantidad=20)
        self._assert_tarifas(
            escalas, [(self.uyu, 105.0), (self.uyu, 95.0), (self.uyu, 80.0)]
        )

        self._compra(self.uyu, 85.0, cantidad=100)
        self._assert_tarifas(
            escalas, [(self.uyu, 105.0), (self.uyu, 95.0), (self.uyu, 85.0)]
        )

    def test_escalas_en_otra_moneda_no_se_eligen_por_precio(self):
        # La escala de 1 ya quedo en la otra moneda, con un numero mucho menor:
        # comprar 20 tiene que corregir la de 10, no volver a tocar la de 1.
        escalas = self._crear_escalas()
        self._compra(self.usd, 4.0, cantidad=1)

        self._compra(self.usd, 3.5, cantidad=20)

        self._assert_tarifas(
            escalas, [(self.usd, 4.0), (self.usd, 3.5), (self.uyu, 80.0)]
        )

    def test_escalas_la_cantidad_se_mide_en_la_unidad_de_compra(self):
        # Una docena son 12 unidades: alcanza la escala de 10. A 1140 la docena
        # son 95 por unidad.
        escalas = self._crear_escalas()
        docenas = self.env.ref("uom.product_uom_dozen")

        self._compra(self.uyu, 1140.0, uom=docenas, cantidad=1)

        self._assert_tarifas(
            escalas, [(self.uyu, 100.0), (self.uyu, 95.0), (self.uyu, 80.0)]
        )

    def test_sin_escala_que_alcance_no_cambia_nada(self):
        tarifa = self._crear_tarifa(self.uyu, 90.0, min_qty=10)

        self._compra(self.usd, 40.0, cantidad=1)

        self._assert_tarifas([tarifa], [(self.uyu, 90.0)])
        self.assertEqual(self._tarifas(), tarifa)

    def test_comprar_una_variante_no_pisa_las_otras(self):
        roja, azul = self._producto_con_variantes()
        comun = {"product_tmpl_id": roja.product_tmpl_id.id}
        de_todas = self._crear_tarifa(self.uyu, 50.0, **comun)
        de_roja = self._crear_tarifa(self.uyu, 100.0, product_id=roja.id, **comun)
        de_azul = self._crear_tarifa(self.uyu, 200.0, product_id=azul.id, **comun)

        self._compra(self.usd, 40.0, producto=roja)

        self._assert_tarifas(
            [de_todas, de_roja, de_azul],
            [(self.uyu, 50.0), (self.usd, 40.0), (self.uyu, 200.0)],
        )

    def test_variante_sin_tarifa_propia_usa_la_del_producto(self):
        roja, azul = self._producto_con_variantes()
        comun = {"product_tmpl_id": roja.product_tmpl_id.id}
        de_todas = self._crear_tarifa(self.uyu, 50.0, **comun)
        de_azul = self._crear_tarifa(self.uyu, 200.0, product_id=azul.id, **comun)

        self._compra(self.usd, 40.0, producto=roja)

        self._assert_tarifas([de_todas, de_azul], [(self.usd, 40.0), (self.uyu, 200.0)])

    def test_tarifa_propia_y_compartida_de_la_misma_escala(self):
        # Una de la compañia y otra sin compañia, en la misma escala: las dos
        # valen para la linea y si una queda vieja el core puede sugerirla.
        propia = self._crear_tarifa(self.uyu, 100.0)
        compartida = self._crear_tarifa(self.uyu, 90.0, company_id=False)

        self._compra(self.usd, 40.0)

        self._assert_tarifas(
            [propia, compartida], [(self.usd, 40.0), (self.usd, 40.0)]
        )
