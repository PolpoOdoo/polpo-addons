# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

# Verificacion de entregas y recepciones con el escaner. Escanear solo escribe
# stock.move.escaner_cantidad; la cantidad del movimiento cambia recien con «Pasar lo controlado»
# (escaner_aplicar). Una operacion con algun articulo controlado no se valida procesando de ese
# articulo mas de lo controlado: hay que pasar lo controlado (lo que falta queda pendiente) o
# reiniciar el control. Lo no escaneado se sigue pudiendo cargar a mano en Odoo.
# Reiniciar borra lo controlado pero no la cantidad que ya se paso: esos movimientos quedan marcados
# (stock.move.escaner_aplicado) y no se validan por encima de lo controlado hasta volver a escanear
# y pasar, o poner su cantidad en cero. Asi no se toca la reserva de las entregas.
# Todo se cuenta en la unidad del producto (un escaneo es una unidad fisica) y se compara contra
# stock.move.product_qty, que es lo pedido convertido a esa unidad.
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero, float_repr, float_round

ESTADOS_ABIERTOS = ("confirmed", "waiting", "assigned")


class StockPicking(models.Model):
    _inherit = "stock.picking"

    escaner_controlado = fields.Boolean(
        string="Controlado con escáner",
        compute="_compute_escaner_controlado",
        help="Algún artículo de la operación tiene cantidad controlada con el escáner.",
    )

    @api.depends("move_ids.escaner_cantidad", "move_ids.state")
    def _compute_escaner_controlado(self):
        for picking in self:
            picking.escaner_controlado = any(
                m.escaner_cantidad > 0
                for m in picking.move_ids
                if m.state not in ("cancel", "done")
            )

    @api.model
    def _escaner_resumen(self, picking):
        return {
            "id": picking.id,
            "name": picking.name,
            "origin": picking.origin or "",
            "partner": picking.partner_id.display_name or "",
            "tipo": picking.picking_type_id.display_name,
            "fecha": picking.scheduled_date
            and picking.scheduled_date.strftime("%d/%m/%Y")
            or "",
        }

    @api.model
    def escaner_pendientes_pagina(self, offset=0, limite=30):
        """Lista de operaciones para controlar, de a una pagina: el colector no puede cargar cientos."""
        dominio = [
            ("state", "=", "assigned"),
            ("picking_type_code", "in", ("outgoing", "incoming")),
        ]
        offset = max(int(offset or 0), 0)
        limite = max(int(limite or 30), 1)
        pickings = self.search(
            dominio, order="scheduled_date, id", offset=offset, limit=limite + 1
        )
        return {
            "items": [self._escaner_resumen(p) for p in pickings[:limite]],
            "offset": offset,
            "hay_mas": len(pickings) > limite,
        }

    @api.model
    def escaner_buscar(self, codigo):
        """Busca por numero de operacion o de pedido. Primero exacto (lo que lee el lector del
        impreso); si no hay, por una parte del numero, por ejemplo 03557 para WH/OUT/03557."""
        codigo = (codigo or "").strip()
        if not codigo:
            return []
        base = [("state", "in", ESTADOS_ABIERTOS)]
        pickings = self.search(
            base + ["|", ("name", "=ilike", codigo), ("origin", "=ilike", codigo)],
            order="scheduled_date, id",
            limit=10,
        )
        if not pickings:
            pickings = self.search(
                base + ["|", ("name", "ilike", codigo), ("origin", "ilike", codigo)],
                order="scheduled_date, id",
                limit=10,
            )
        return [self._escaner_resumen(p) for p in pickings]

    def _escaner_moves(self):
        self.ensure_one()
        return self.move_ids.filtered(
            lambda m: m.state not in ("cancel", "done") and m.product_id
        ).sorted(lambda m: (m.sequence, m.id))

    @staticmethod
    def _escaner_libre(move):
        return max(move.product_qty - move.escaner_cantidad, 0.0)

    @staticmethod
    def _escaner_numero(cantidad, uom):
        """Cantidad para un aviso: con los decimales que tenga, sin ceros de mas (1, no 1.0)."""
        cantidad = float_round(cantidad, precision_rounding=uom.rounding)
        return float_repr(cantidad, 6).rstrip("0").rstrip(".")

    def escaner_datos(self):
        self.ensure_one()
        lineas = []
        completas = []
        total_pedido = total_escaneado = 0.0
        for move in self._escaner_moves():
            rounding = move.product_id.uom_id.rounding
            pedida = float_round(move.product_qty, precision_rounding=rounding)
            escaneada = float_round(move.escaner_cantidad, precision_rounding=rounding)
            pendiente = float_round(
                self._escaner_libre(move), precision_rounding=rounding
            )
            lineas.append(
                {
                    "move_id": move.id,
                    "codigo": move.product_id.default_code or "",
                    "descripcion": move.product_id.name,
                    "barcode": move.product_id.barcode or "",
                    "pedida": pedida,
                    "escaneada": escaneada,
                    "pendiente": pendiente,
                    "uom": move.product_id.uom_id.name,
                    "excedida": float_compare(
                        escaneada, pedida, precision_rounding=rounding
                    )
                    > 0,
                }
            )
            completas.append(float_is_zero(pendiente, precision_rounding=rounding))
            total_pedido += pedida
            total_escaneado += min(escaneada, pedida)
        datos = self._escaner_resumen(self)
        datos.update(
            {
                "state": self.state,
                "lineas": lineas,
                "total_pedido": float_round(total_pedido, precision_digits=4),
                "total_escaneado": float_round(total_escaneado, precision_digits=4),
                "completo": bool(completas) and all(completas),
            }
        )
        return datos

    @api.model
    def _escaner_productos(self, codigo):
        # Con product_multi_barcode instalado, buscar por barcode ya busca en todos los codigos del
        # articulo (su _search lo pasa a barcode_ids.name).
        Product = self.env["product.product"]
        productos = Product.search([("barcode", "=", codigo)])
        return productos or Product.search([("default_code", "=", codigo)])

    def _escaner_resultado(self, ok, mensaje, move=False):
        return {
            "ok": ok,
            "mensaje": mensaje,
            "move_id": move and move.id or False,
            "datos": self.escaner_datos(),
        }

    def escaner_escanear(self, codigo, cantidad=1.0):
        self.ensure_one()
        if self.state not in ESTADOS_ABIERTOS:
            raise UserError(_("La operación %s ya no está pendiente.", self.name))
        codigo = (codigo or "").strip()
        try:
            cantidad = float(cantidad)
        except (TypeError, ValueError):
            cantidad = 0.0
        if cantidad <= 0:
            return self._escaner_resultado(
                False, _("La cantidad tiene que ser mayor que cero.")
            )
        productos = self._escaner_productos(codigo)
        if not productos:
            return self._escaner_resultado(
                False, _("El código %s no corresponde a ningún artículo.", codigo)
            )
        moves = self._escaner_moves().filtered(lambda m: m.product_id in productos)
        if not moves:
            return self._escaner_resultado(
                False,
                _("%s no corresponde a esta operación.", productos[0].display_name),
            )
        # Si el codigo matchea mas de un articulo de la operacion (default_code repetido), se carga
        # en el primero que todavia tenga pendiente: nunca se suman pendientes de articulos distintos.
        con_pendiente = moves.filtered(
            lambda m: not float_is_zero(
                self._escaner_libre(m), precision_rounding=m.product_id.uom_id.rounding
            )
        )
        producto = (con_pendiente or moves)[0].product_id
        moves = moves.filtered(lambda m: m.product_id == producto)
        rounding = producto.uom_id.rounding
        pendiente = sum(self._escaner_libre(m) for m in moves)
        if float_compare(cantidad, pendiente, precision_rounding=rounding) > 0:
            return self._escaner_resultado(
                False,
                _(
                    "%(producto)s: se pasa de lo pedido. Quedan %(pendiente)s y se escanearon %(cantidad)s.",
                    producto=producto.display_name,
                    pendiente=self._escaner_numero(pendiente, producto.uom_id),
                    cantidad=self._escaner_numero(cantidad, producto.uom_id),
                ),
            )
        restante = cantidad
        ultimo = moves[0]
        for move in moves:
            libre = self._escaner_libre(move)
            if float_is_zero(libre, precision_rounding=rounding):
                continue
            tomar = min(libre, restante)
            move.escaner_cantidad += tomar
            restante -= tomar
            ultimo = move
            if float_is_zero(restante, precision_rounding=rounding):
                break
        return self._escaner_resultado(
            True,
            _(
                "%(producto)s: %(cantidad)s. Faltan %(falta)s.",
                producto=producto.display_name,
                cantidad=self._escaner_numero(cantidad, producto.uom_id),
                falta=self._escaner_numero(
                    max(pendiente - cantidad, 0.0), producto.uom_id
                ),
            ),
            ultimo,
        )

    def escaner_deshacer(self, move_id, cantidad):
        """Resta cantidad de lo controlado del articulo de move_id, del ultimo movimiento hacia atras:
        un escaneo que se repartio entre dos movimientos del mismo articulo se deshace entero."""
        self.ensure_one()
        moves = self._escaner_moves()
        move = moves.filtered(lambda m: m.id == move_id)
        try:
            cantidad = float(cantidad or 0.0)
        except (TypeError, ValueError):
            cantidad = 0.0
        if not move or cantidad <= 0:
            return self._escaner_resultado(False, _("No hay nada para deshacer."))
        restante = cantidad
        for m in reversed(moves.filtered(lambda x: x.product_id == move.product_id)):
            quitar = min(m.escaner_cantidad, restante)
            if quitar > 0:
                m.escaner_cantidad -= quitar
                restante -= quitar
            if float_is_zero(
                restante, precision_rounding=move.product_id.uom_id.rounding
            ):
                break
        return self._escaner_resultado(
            True, _("Se deshizo el último escaneo de %s.", move.product_id.display_name)
        )

    def escaner_aplicar(self):
        """Pasa lo controlado a la cantidad de cada movimiento, en su unidad: lo no escaneado queda
        en cero para cargarlo a mano si hace falta, y al validar Odoo ofrece dejar pendiente lo que
        falta, como en cualquier entrega o recepcion parcial."""
        self.ensure_one()
        if self.state not in ESTADOS_ABIERTOS:
            raise UserError(_("La operación %s ya no está pendiente.", self.name))
        moves = self._escaner_moves()
        if not any(m.escaner_cantidad > 0 for m in moves):
            return self._escaner_resultado(
                False, _("No hay nada controlado en %s.", self.name)
            )
        for move in moves:
            cantidad = move.product_id.uom_id._compute_quantity(
                move.escaner_cantidad, move.product_uom, rounding_method="HALF-UP"
            )
            move.escaner_aplicado = move.escaner_cantidad > 0
            move.quantity = cantidad
            move.picked = True
        return self._escaner_resultado(
            True,
            _(
                "Se pasó lo controlado a %s. Al validar en Odoo, lo que falta puede quedar pendiente.",
                self.name,
            ),
        )

    def action_escaner_aplicar(self):
        res = self.escaner_aplicar()
        if not res["ok"]:
            raise UserError(res["mensaje"])
        return True

    def _escaner_excedidos(self):
        """Movimientos controlados con el escaner que se procesarian por encima de lo controlado."""
        excedidos = self.env["stock.move"]
        for move in self._escaner_moves():
            if move.escaner_cantidad <= 0 and not move.escaner_aplicado:
                continue
            uom = move.product_id.uom_id
            cantidad = move.product_uom._compute_quantity(move.quantity, uom)
            if (
                float_compare(
                    cantidad, move.escaner_cantidad, precision_rounding=uom.rounding
                )
                > 0
            ):
                excedidos |= move
        return excedidos

    def button_validate(self):
        for picking in self:
            excedidos = picking._escaner_excedidos()
            if excedidos:
                detalle = "\n".join(
                    "- %s: controlado %s, a procesar %s"
                    % (
                        m.product_id.display_name,
                        self._escaner_numero(m.escaner_cantidad, m.product_id.uom_id),
                        self._escaner_numero(
                            m.product_uom._compute_quantity(
                                m.quantity, m.product_id.uom_id
                            ),
                            m.product_id.uom_id,
                        ),
                    )
                    for m in excedidos
                )
                raise UserError(
                    _(
                        "En %(picking)s se está por procesar más de lo controlado con el escáner:\n%(detalle)s\n\n"
                        "Use «Pasar lo controlado» para procesar solo lo controlado (lo que falta queda "
                        "pendiente), o «Reiniciar control» si el control no corresponde. Si lo controlado "
                        "ya se había pasado y después se reinició, vuelva a escanear esos artículos o ponga "
                        "su cantidad en cero para dejarlos pendientes.",
                        picking=picking.name,
                        detalle=detalle,
                    )
                )
        return super().button_validate()

    def _create_backorder(self):
        # Odoo mueve entero al pendiente el movimiento que no se proceso (no lo copia), asi que
        # copy=False no alcanza: el control y la marca son de esta operacion. Lo controlado de ese
        # movimiento no salio, y el pendiente se vuelve a controlar cuando se prepare.
        backorders = super()._create_backorder()
        backorders.move_ids.filtered(
            lambda m: m.escaner_aplicado or m.escaner_cantidad
        ).write({"escaner_aplicado": False, "escaner_cantidad": 0.0})
        return backorders

    def action_escaner_reiniciar(self):
        self.escaner_reiniciar()
        return True

    def escaner_reiniciar(self):
        self.ensure_one()
        self._escaner_moves().write({"escaner_cantidad": 0.0})
        return self._escaner_resultado(
            True, _("Se borró lo controlado en %s.", self.name)
        )
