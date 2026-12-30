# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

TIPO_TARIFA = "tarifa"
TIPO_PROVEEDOR = "proveedor"


class QappsSupplierinfoSync(models.TransientModel):
    _name = "qapps.supplierinfo.sync"
    _description = "Recalcular tarifas de proveedor desde la última compra"

    company_ids = fields.Many2many(
        "res.company",
        string="Compañías",
        required=True,
        default=lambda self: self.env.companies,
        help="La moneda del proveedor se guarda por compañía: hay que revisar "
        "cada una por separado.",
    )
    partner_ids = fields.Many2many(
        "res.partner",
        string="Proveedores",
        domain=[("supplier_rank", ">", 0)],
        help="Vacío = todos los proveedores con compras confirmadas.",
    )
    solo_moneda_distinta = fields.Boolean(
        string="Solo las tarifas que están en otra moneda",
        default=True,
        help="Sin esta opción también se actualiza el precio de las tarifas que "
        "ya están en la moneda correcta pero quedaron con un precio viejo.",
    )
    completar_moneda_proveedor = fields.Boolean(
        string="Completar la moneda del proveedor cuando falte",
        default=True,
        help="Deduce la moneda de la que más usan al comprarle. Es lo que evita "
        "que se sigan creando tarifas en la moneda de la compañía.",
    )
    line_ids = fields.One2many(
        "qapps.supplierinfo.sync.line", "wizard_id", string="Cambios propuestos"
    )
    state = fields.Selection(
        [("init", "Parámetros"), ("preview", "Vista previa")],
        default="init",
        required=True,
    )

    # -------------------------------------------------------------------------
    # Acciones
    # -------------------------------------------------------------------------

    def action_simular(self):
        self.ensure_one()
        self.line_ids.unlink()
        self.write(
            {
                "line_ids": [(0, 0, vals) for vals in self._calcular_cambios()],
                "state": "preview",
            }
        )
        return self._reabrir()

    def action_volver(self):
        self.ensure_one()
        self.state = "init"
        return self._reabrir()

    def action_aplicar(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(
                _(
                    "No hay cambios para aplicar. Primero hay que simular para ver "
                    "qué se va a modificar."
                )
            )
        self.line_ids._aplicar()
        return {"type": "ir.actions.act_window_close"}

    def _reabrir(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Sincronizar tarifas de proveedor"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": {"dialog_size": "extra-large"},
        }

    # -------------------------------------------------------------------------
    # Cálculo
    # -------------------------------------------------------------------------

    def _calcular_cambios(self):
        self.ensure_one()
        ultimas, monedas = self._ultimas_compras()
        vals = self._cambios_de_tarifa(ultimas)
        if self.completar_moneda_proveedor:
            vals += self._cambios_de_moneda_proveedor(monedas)
        return vals

    def _dominio_ordenes(self):
        dominio = [
            ("state", "in", ("purchase", "done")),
            ("company_id", "in", self.company_ids.ids),
        ]
        if self.partner_ids:
            dominio.append(("partner_id", "child_of", self.partner_ids.ids))
        return dominio

    def _ultimas_compras(self):
        """Recorre las compras confirmadas de la más vieja a la más nueva.

        Devuelve la última compra que corresponde a cada tarifa y, aparte, con qué
        frecuencia se le compró a cada proveedor en cada moneda. A qué tarifa
        corresponde una línea lo decide el mismo método que al confirmar, así que
        cada variante y cada escala de cantidad toma el precio de sus compras. Al
        recorrer en orden ascendente, la última que se escribe es la que vale.
        """
        ultimas = {}
        monedas = {}
        ordenes = self.env["purchase.order"].search(
            self._dominio_ordenes(), order="date_order asc, id asc"
        )
        for orden in ordenes:
            # El core cuelga la tarifa de la empresa madre, no del contacto que
            # figura en la orden: hay que agrupar igual o no se encuentra.
            partner = orden.partner_id.parent_id or orden.partner_id
            clave_moneda = (partner.id, orden.company_id.id)
            conteo = monedas.setdefault(clave_moneda, {"conteo": {}, "ultima": False})
            conteo["conteo"][orden.currency_id.id] = (
                conteo["conteo"].get(orden.currency_id.id, 0) + 1
            )
            conteo["ultima"] = orden.currency_id.id
            for linea in orden.order_line:
                if linea.display_type or not linea.product_id:
                    continue
                compra = {
                    "precio": linea._qapps_precio_de_tarifa(),
                    "currency_id": orden.currency_id.id,
                    "order_id": orden.id,
                    "fecha": orden.date_order,
                }
                for tarifa in linea._qapps_tarifas_de_la_linea():
                    ultimas[tarifa.id] = compra
        return ultimas, monedas

    def _dominio_tarifas(self):
        # company_id vacío = tarifa compartida por todas las compañías.
        dominio = [("company_id", "in", self.company_ids.ids + [False])]
        if self.partner_ids:
            dominio.append(("partner_id", "child_of", self.partner_ids.ids))
        return dominio

    def _cambios_de_tarifa(self, ultimas):
        vals = []
        precision = self.env["decimal.precision"].precision_get("Product Price")
        for tarifa in self.env["product.supplierinfo"].search(self._dominio_tarifas()):
            compra = ultimas.get(tarifa.id)
            if not compra:
                # Sin una compra que le corresponda no hay de dónde sacar precio ni
                # moneda: queda como está.
                continue
            misma_moneda = tarifa.currency_id.id == compra["currency_id"]
            if self.solo_moneda_distinta and misma_moneda:
                continue
            mismo_precio = (
                float_compare(
                    tarifa.price, compra["precio"], precision_digits=precision
                )
                == 0
            )
            if misma_moneda and mismo_precio:
                continue
            vals.append(
                {
                    "tipo": TIPO_TARIFA,
                    "supplierinfo_id": tarifa.id,
                    "partner_id": tarifa.partner_id.id,
                    "product_tmpl_id": tarifa.product_tmpl_id.id,
                    "company_id": tarifa.company_id.id,
                    "currency_actual_id": tarifa.currency_id.id,
                    "currency_nueva_id": compra["currency_id"],
                    "precio_actual": tarifa.price,
                    "precio_nuevo": compra["precio"],
                    "purchase_order_id": compra["order_id"],
                    "fecha_compra": compra["fecha"],
                }
            )
        return vals

    @api.model
    def _moneda_mas_usada(self, datos):
        """La más frecuente; si empatan, la de la compra más reciente."""
        maximo = max(datos["conteo"].values())
        candidatas = [
            moneda_id for moneda_id, veces in datos["conteo"].items() if veces == maximo
        ]
        if datos["ultima"] in candidatas:
            return datos["ultima"]
        return candidatas[0]

    def _cambios_de_moneda_proveedor(self, monedas):
        vals = []
        for (partner_id, compania_id), datos in monedas.items():
            compania = self.env["res.company"].browse(compania_id)
            partner = self.env["res.partner"].browse(partner_id)
            if partner.with_company(compania).property_purchase_currency_id:
                continue
            vals.append(
                {
                    "tipo": TIPO_PROVEEDOR,
                    "partner_id": partner_id,
                    "company_id": compania_id,
                    "currency_nueva_id": self._moneda_mas_usada(datos),
                }
            )
        return vals


class QappsSupplierinfoSyncLine(models.TransientModel):
    _name = "qapps.supplierinfo.sync.line"
    _description = "Cambio propuesto sobre una tarifa de proveedor"
    _order = "tipo, partner_id, id"

    wizard_id = fields.Many2one(
        "qapps.supplierinfo.sync", required=True, ondelete="cascade"
    )
    tipo = fields.Selection(
        [(TIPO_TARIFA, "Tarifa"), (TIPO_PROVEEDOR, "Moneda del proveedor")],
        required=True,
    )
    supplierinfo_id = fields.Many2one(
        "product.supplierinfo", string="Tarifa", ondelete="cascade"
    )
    partner_id = fields.Many2one("res.partner", string="Proveedor")
    product_tmpl_id = fields.Many2one("product.template", string="Producto")
    product_id = fields.Many2one(
        related="supplierinfo_id.product_id", string="Variante"
    )
    min_qty = fields.Float(related="supplierinfo_id.min_qty", string="Cantidad mínima")
    company_id = fields.Many2one("res.company", string="Compañía")
    currency_actual_id = fields.Many2one("res.currency", string="Moneda actual")
    currency_nueva_id = fields.Many2one("res.currency", string="Moneda nueva")
    precio_actual = fields.Float(string="Precio actual", digits="Product Price")
    precio_nuevo = fields.Float(string="Precio nuevo", digits="Product Price")
    purchase_order_id = fields.Many2one("purchase.order", string="Última compra")
    fecha_compra = fields.Datetime(string="Fecha de compra")

    def _aplicar(self):
        for linea in self:
            if linea.tipo == TIPO_TARIFA:
                linea.supplierinfo_id.write(
                    {
                        "price": linea.precio_nuevo,
                        "currency_id": linea.currency_nueva_id.id,
                    }
                )
            else:
                partner = linea.partner_id.with_company(linea.company_id)
                partner.property_purchase_currency_id = linea.currency_nueva_id
