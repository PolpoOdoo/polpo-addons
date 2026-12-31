# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

import json
import os
import subprocess
from unittest.mock import patch

import psutil

from odoo import Command
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user

_send_signal = subprocess.Popen.send_signal
_wait_procs = psutil.wait_procs


def _send_signal_windows(proceso, sig):
    # ChromeBrowser pregunta si Chrome sigue vivo con send_signal(0). En Windows signal.CTRL_C_EVENT
    # vale 0, asi que eso manda un Ctrl+C a la consola y, sin consola, falla con WinError 233 antes
    # de abrir la pagina. La senal 0 es solo un chequeo de vida: se resuelve con poll().
    if sig == 0:
        if proceso.poll() is not None:
            raise ProcessLookupError
        return None
    return _send_signal(proceso, sig)


def _wait_procs_windows(procs, timeout=None, callback=None):
    # Al cerrar, ChromeBrowser consulta y mata los procesos de Chrome que siguen vivos tras 15
    # segundos. Con la PC cargada alguno termina solo justo ahi, y el test ya aprobado falla con
    # NoSuchProcess. Se los mata aca, tolerando al que ya termino.
    terminados, vivos = _wait_procs(procs, timeout, callback)
    for proceso in vivos:
        try:
            proceso.kill()
        except psutil.NoSuchProcess:
            pass
    otros, vivos = _wait_procs(vivos, 10, callback)
    return terminados + otros, vivos


# Renderiza la accion cliente en el navegador: si el template OWL no compila, el input no aparece.
# Comprueba que el input del codigo arranca sin teclado en pantalla y que el boton lo alterna.
JS_TECLADO = """
const esperar = (sel) => new Promise((ok, mal) => {
    let n = 0;
    const t = setInterval(() => {
        const el = document.querySelector(sel);
        if (el) { clearInterval(t); ok(el); }
        else if (++n > 150) { clearInterval(t); mal(new Error("no aparece " + sel)); }
    }, 100);
});
// Avisar con la pagina a medio cargar hace que Chrome se cierre sin contestar y el test falle al cerrarlo.
const cargada = () => document.fonts.ready.then(() => new Promise((ok) => setTimeout(ok, 2000)));
const pausa = () => new Promise((ok) => setTimeout(ok, 300));
const modo = () => document.querySelector(".o_escaner .o_escaner_codigo").getAttribute("inputmode");
(async () => {
    await esperar(".o_escaner .o_escaner_codigo");
    if (modo() !== "none") { throw new Error("arranca con inputmode " + modo()); }
    document.querySelector(".o_escaner .o_escaner_teclado").click();
    await pausa();
    if (modo() !== "text") { throw new Error("el boton no habilita el teclado: " + modo()); }
    document.querySelector(".o_escaner .o_escaner_teclado").click();
    await pausa();
    if (modo() !== "none") { throw new Error("el segundo toque no lo apaga: " + modo()); }
    await cargada();
    console.log("test successful");
})().catch((e) => console.error(e.message));
"""


# Con mas de una pagina de operaciones aparecen Anteriores y Siguientes; al abrir una operacion con
# algo controlado, «Pasar lo controlado» esta habilitado y pasa lo controlado a la operacion.
JS_PAGINAS_Y_PASAR = """
const esperar = (sel, cond) => new Promise((ok, mal) => {
    let n = 0;
    const t = setInterval(() => {
        const el = document.querySelector(sel);
        if (el && (!cond || cond(el))) { clearInterval(t); ok(el); }
        else if (++n > 150) { clearInterval(t); mal(new Error("no aparece " + sel)); }
    }, 100);
});
// Avisar con la pagina a medio cargar hace que Chrome se cierre sin contestar y el test falle al cerrarlo.
const cargada = () => document.fonts.ready.then(() => new Promise((ok) => setTimeout(ok, 2000)));
const botones = () => document.querySelectorAll(".o_escaner_paginas button");
(async () => {
    await esperar(".o_escaner .o_escaner_paginas");
    if (!botones()[0].disabled) { throw new Error("Anteriores habilitado en la primera pagina"); }
    botones()[1].click();
    await esperar(".o_escaner_paginas button", (el) => !el.disabled);
    const input = await esperar(".o_escaner .o_escaner_codigo");
    input.value = %(nombre)s;
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    const pasar = await esperar(".o_escaner .o_escaner_pasar", (el) => !el.disabled);
    pasar.click();
    await esperar(".o_escaner .o_escaner_aviso.alert-success");
    await cargada();
    console.log("test successful");
})().catch((e) => console.error(e.message));
"""


@tagged("post_install", "-at_install")
class TestEscanerPantalla(HttpCase):
    def setUp(self):
        super().setUp()
        new_test_user(
            self.env, login="escaner_pantalla", password="escaner_pantalla", groups="stock.group_stock_user"
        )

    def test_pantalla_carga_y_alterna_el_teclado(self):
        self._abrir_pantalla(JS_TECLADO)

    def test_pantalla_pagina_y_pasa_lo_controlado(self):
        producto = self.env["product.product"].create(
            {"name": "Artículo pantalla", "type": "product", "barcode": "7790000000042"}
        )
        tipo = self.env.ref("stock.picking_type_in")
        proveedores = self.env.ref("stock.stock_location_suppliers")
        stock = self.env.ref("stock.stock_location_stock")
        recepciones = self.env["stock.picking"]
        # una pagina son 30: con 31 recepciones propias siempre hay una segunda
        for n in range(31):
            recepciones |= self.env["stock.picking"].create({
                "picking_type_id": tipo.id,
                "location_id": proveedores.id,
                "location_dest_id": stock.id,
                "origin": "P-ESC-PANT-%s" % n,
                "move_ids": [Command.create({
                    "name": producto.name, "product_id": producto.id, "product_uom_qty": 5,
                    "product_uom": producto.uom_id.id, "location_id": proveedores.id,
                    "location_dest_id": stock.id,
                })],
            })
        recepciones.action_confirm()
        recepcion = recepciones[0]
        self.assertEqual(recepcion.state, "assigned")
        self.assertTrue(recepcion.escaner_escanear("7790000000042", 2)["ok"])
        self._abrir_pantalla(JS_PAGINAS_Y_PASAR % {"nombre": json.dumps(recepcion.name)})
        recepcion.invalidate_recordset()
        self.assertEqual(recepcion.move_ids.quantity, 2, "la pantalla paso lo controlado a la operacion")

    def _abrir_pantalla(self, js):
        if os.name == "nt":
            with (
                patch.object(subprocess.Popen, "send_signal", _send_signal_windows),
                patch.object(psutil, "wait_procs", _wait_procs_windows),
            ):
                self._browser_js(js)
        else:
            self._browser_js(js)

    def _browser_js(self, js):
        self.browser_js(
            "/web#action=qapps_escaner_stock.action_escaner_stock",
            js,
            login="escaner_pantalla",
        )
