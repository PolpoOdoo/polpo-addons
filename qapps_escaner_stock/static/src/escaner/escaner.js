/** @odoo-module **/

/**
 * Verificacion de entregas y recepciones con el escaner del colector.
 * El lector escribe como teclado y termina con Enter. Sin operacion abierta,
 * lo escaneado se busca como numero de entrega o de pedido; con una abierta,
 * como codigo de barras del articulo. Lo controlado se guarda en el servidor
 * en cada escaneo; la validacion se hace en Odoo como siempre.
 * Los escaneos van a una cola y se mandan de a uno: el lector puede leer el
 * siguiente codigo antes de que vuelva la respuesta del anterior, y ese codigo
 * no se puede perder.
 */

import { Component, onMounted, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

let audioCtx = null;

function sonar(ok) {
    try {
        audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
        const osc = audioCtx.createOscillator();
        const gain = audioCtx.createGain();
        osc.type = "square";
        osc.frequency.value = ok ? 1400 : 220;
        gain.gain.value = 0.15;
        osc.connect(gain);
        gain.connect(audioCtx.destination);
        osc.start();
        osc.stop(audioCtx.currentTime + (ok ? 0.08 : 0.6));
        if (!ok && navigator.vibrate) {
            navigator.vibrate([200, 100, 200]);
        }
    } catch {
        // sin audio en el navegador: queda el aviso de color
    }
}

export class EscanerStock extends Component {
    static template = "qapps_escaner_stock.Pantalla";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.input = useRef("codigo");
        this.cola = [];
        this.state = useState({
            picking: null,
            pendientes: [],
            offset: 0,
            hayMas: false,
            cantidad: 1,
            mensaje: "",
            nivel: "info",
            ultimo: null,
            ocupado: false,
            teclado: false,
        });
        onMounted(async () => {
            await this.cargarPendientes();
            this.foco();
        });
    }

    foco() {
        setTimeout(() => this.input.el && this.input.el.focus(), 0);
    }

    /**
     * El input del codigo va con inputmode="none": el lector escribe igual y
     * Android no abre el teclado en pantalla en cada foco, que en 4 pulgadas
     * tapa la tabla. El boton Teclado lo habilita para tipear a mano.
     */
    ponerTeclado(visible) {
        this.state.teclado = visible;
        const el = this.input.el;
        if (el) {
            // Android solo relee inputmode al volver a tomar el foco.
            el.setAttribute("inputmode", visible ? "text" : "none");
            el.blur();
        }
        this.foco();
    }

    alternarTeclado() {
        this.ponerTeclado(!this.state.teclado);
    }

    avisar(nivel, mensaje) {
        this.state.nivel = nivel;
        this.state.mensaje = mensaje;
        if (nivel !== "info") {
            sonar(nivel === "ok");
        }
    }

    claseFila(linea) {
        if (linea.excedida) {
            return "table-danger";
        }
        if (linea.pendiente <= 0) {
            return "table-success";
        }
        return linea.escaneada > 0 ? "table-warning" : "";
    }

    async cargarPendientes(offset = 0) {
        const res = await this.orm.call("stock.picking", "escaner_pendientes_pagina", [offset, 30]);
        this.state.pendientes = res.items;
        this.state.offset = res.offset;
        this.state.hayMas = res.hay_mas;
    }

    async paginaSiguiente() {
        await this.cargarPendientes(this.state.offset + 30);
        this.foco();
    }

    async paginaAnterior() {
        await this.cargarPendientes(Math.max(this.state.offset - 30, 0));
        this.foco();
    }

    async abrir(id) {
        this.state.picking = await this.orm.call("stock.picking", "escaner_datos", [[id]]);
        this.state.ultimo = null;
        this.state.cantidad = 1;
        this.avisar("info", _t("Escanee los artículos."));
        this.ponerTeclado(false);
    }

    async onKeydown(ev) {
        if (ev.key !== "Enter") {
            return;
        }
        ev.preventDefault();
        const codigo = ev.target.value.trim();
        ev.target.value = "";
        if (!codigo) {
            return;
        }
        // La cantidad se toma al leer el codigo: es la que el usuario cargo para ese escaneo.
        this.cola.push({ codigo, cantidad: this.leerCantidad() });
        this.state.cantidad = 1;
        if (this.state.ocupado) {
            return;
        }
        this.state.ocupado = true;
        try {
            while (this.cola.length) {
                const item = this.cola.shift();
                await this.procesar(item.codigo, item.cantidad);
            }
        } catch (error) {
            this.cola = [];
            throw error;
        } finally {
            this.state.ocupado = false;
            this.foco();
        }
    }

    onKeydownCantidad(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.foco();
        }
    }

    leerCantidad() {
        // Campo vacio = 1; cero o negativo se manda igual para que el servidor lo rechace con aviso.
        const valor = parseFloat(String(this.state.cantidad).replace(",", "."));
        return Number.isNaN(valor) ? 1 : valor;
    }

    async procesar(codigo, cantidad) {
        if (!this.state.picking) {
            const encontrados = await this.orm.call("stock.picking", "escaner_buscar", [codigo]);
            if (encontrados.length === 1) {
                await this.abrir(encontrados[0].id);
            } else if (!encontrados.length) {
                this.avisar("error", _t("No hay ninguna operación pendiente con ese número:") + " " + codigo);
            } else {
                this.state.pendientes = encontrados;
                this.state.offset = 0;
                this.state.hayMas = false;
                this.avisar("info", _t("Hay varias operaciones con ese número: elija una."));
            }
            return;
        }
        const res = await this.orm.call("stock.picking", "escaner_escanear", [
            [this.state.picking.id],
            codigo,
            cantidad,
        ]);
        this.state.picking = res.datos;
        if (res.ok) {
            this.state.ultimo = { move_id: res.move_id, cantidad };
        }
        this.avisar(res.ok ? "ok" : "error", res.mensaje);
        if (res.ok && res.datos.completo) {
            this.state.mensaje += " " + _t("Operación completa: ya se puede validar en Odoo.");
        }
    }

    async deshacer() {
        if (!this.state.ultimo) {
            return;
        }
        const res = await this.orm.call("stock.picking", "escaner_deshacer", [
            [this.state.picking.id],
            this.state.ultimo.move_id,
            this.state.ultimo.cantidad,
        ]);
        this.state.picking = res.datos;
        this.state.ultimo = null;
        this.avisar("info", res.mensaje);
        this.foco();
    }

    async pasarControlado() {
        const res = await this.orm.call("stock.picking", "escaner_aplicar", [[this.state.picking.id]]);
        this.state.picking = res.datos;
        this.avisar(res.ok ? "ok" : "error", res.mensaje);
        this.foco();
    }

    async otra() {
        this.state.picking = null;
        this.state.ultimo = null;
        this.state.mensaje = "";
        await this.cargarPendientes();
        this.ponerTeclado(false);
    }

    async abrirEnOdoo() {
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "stock.picking",
            res_id: this.state.picking.id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("qapps_escaner_stock.pantalla", EscanerStock);
