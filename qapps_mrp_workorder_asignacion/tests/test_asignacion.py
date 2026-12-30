# Copyright 2026 QEI SRL (Polpo)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).
"""Cada orden de trabajo tiene un operario asignado, independiente del
responsable de la fabricacion, y cada operario encuentra sus tareas con el
filtro Mis ordenes de trabajo aunque no haya registrado tiempo."""
from lxml import etree

from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools.safe_eval import safe_eval

OPERARIO = "base.group_user,mrp.group_mrp_user"
JEFE = "base.group_user,mrp.group_mrp_manager"


@tagged("post_install", "-at_install")
class TestAsignacionOrdenesTrabajo(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ana = new_test_user(cls.env, login="wo_asig_ana", groups=OPERARIO)
        cls.beto = new_test_user(cls.env, login="wo_asig_beto", groups=OPERARIO)
        cls.jefe = new_test_user(cls.env, login="wo_asig_jefe", groups=JEFE)
        workcenter = cls.env["mrp.workcenter"].create({"name": "wo asig planta"})
        producto = cls.env["product.product"].create(
            {"name": "wo asig pintura 18 lt", "type": "product"})
        bom = cls.env["mrp.bom"].create({
            "product_tmpl_id": producto.product_tmpl_id.id,
            "product_qty": 1.0,
            "operation_ids": [
                (0, 0, {"name": "wo asig fabricacion", "workcenter_id": workcenter.id}),
                (0, 0, {"name": "wo asig envasado", "workcenter_id": workcenter.id}),
                (0, 0, {"name": "wo asig etiquetado", "workcenter_id": workcenter.id}),
            ],
        })
        cls.mo = cls.env["mrp.production"].create({
            "product_id": producto.id,
            "product_qty": 10.0,
            "bom_id": bom.id,
            "user_id": cls.jefe.id,
        })
        cls.mo.action_confirm()
        wos = cls.mo.workorder_ids.sorted("id")
        assert len(wos) == 3, "la fabricacion de prueba tiene que tener tres tareas"
        cls.wo_fab, cls.wo_env, cls.wo_eti = wos
        cls.wo_fab.assigned_user_id = cls.ana
        cls.wo_env.assigned_user_id = cls.beto
        cls.vista_busqueda = cls.env.ref("mrp.view_mrp_production_workorder_form_view_filter")

    def _arch(self, user, tipo, vista):
        res = self.env["mrp.workorder"].with_user(user).get_views([(vista.id, tipo)])
        return etree.fromstring(res["views"][tipo]["arch"])

    def _filtro(self, user, nombre):
        nodos = self._arch(user, "search", self.vista_busqueda).xpath(
            "//filter[@name='%s']" % nombre)
        self.assertEqual(len(nodos), 1, "falta el filtro %s" % nombre)
        return nodos[0]

    def _buscar_con_filtro(self, user, nombre):
        dominio = safe_eval(self._filtro(user, nombre).get("domain"), {"uid": user.id})
        dominio = dominio + [("production_id", "=", self.mo.id)]
        return self.env["mrp.workorder"].with_user(user).search(dominio)

    def test_cada_operario_ve_su_tarea_sin_registrar_tiempo(self):
        self.assertFalse(self.mo.workorder_ids.time_ids)
        self.assertEqual(self._buscar_con_filtro(self.ana, "mis_ordenes"), self.wo_fab)
        self.assertEqual(self._buscar_con_filtro(self.beto, "mis_ordenes"), self.wo_env)

    def test_tareas_no_iniciadas_entran_en_mis_ordenes(self):
        self.assertNotIn(self.wo_fab.state, ("progress", "done", "cancel"))
        self.assertIn(self.wo_fab, self._buscar_con_filtro(self.ana, "mis_ordenes"))

    def test_responsable_de_la_fabricacion_no_es_el_asignado(self):
        self.assertEqual(self.mo.user_id, self.jefe)
        self.assertFalse(self._buscar_con_filtro(self.jefe, "mis_ordenes"))

    def test_reasignar_mueve_la_tarea(self):
        self.wo_fab.with_user(self.jefe).assigned_user_id = self.beto
        self.assertFalse(self._buscar_con_filtro(self.ana, "mis_ordenes"))
        self.assertEqual(
            self._buscar_con_filtro(self.beto, "mis_ordenes"), self.wo_fab | self.wo_env)

    def test_sin_asignar(self):
        self.assertEqual(self._buscar_con_filtro(self.ana, "sin_asignar"), self.wo_eti)
        self.assertNotIn(self.wo_eti, self._buscar_con_filtro(self.ana, "mis_ordenes"))
        self.assertNotIn(self.wo_eti, self._buscar_con_filtro(self.beto, "mis_ordenes"))

    def test_agrupar_por_asignado(self):
        filtro = self._filtro(self.ana, "asignado")
        self.assertEqual(
            safe_eval(filtro.get("context")).get("group_by"), "assigned_user_id")
        grupos = self.env["mrp.workorder"].with_user(self.jefe).read_group(
            [("production_id", "=", self.mo.id)], ["assigned_user_id"], ["assigned_user_id"])
        conteo = {
            g["assigned_user_id"] and g["assigned_user_id"][0]: g["assigned_user_id_count"]
            for g in grupos
        }
        self.assertEqual(conteo, {self.ana.id: 1, self.beto.id: 1, False: 1})

    def test_el_asignado_se_ve_en_listas_formulario_y_kanban(self):
        vistas = [
            ("tree", self.env.ref("mrp.mrp_production_workorder_tree_editable_view")),
            ("tree", self.env.ref("mrp.mrp_production_workorder_tree_view")),
            ("form", self.env.ref("mrp.mrp_production_workorder_form_view_inherit")),
            ("kanban", self.env.ref("mrp.workcenter_line_kanban")),
        ]
        for tipo, vista in vistas:
            arch = self._arch(self.ana, tipo, vista)
            self.assertTrue(
                arch.xpath("//field[@name='assigned_user_id']"),
                "falta Asignado a en %s" % vista.xml_id)
        self.assertTrue(self._arch(
            self.ana, "kanban", self.env.ref("mrp.workcenter_line_kanban")
        ).xpath("//span[hasclass('o_qapps_wo_asignado')]"))

    def test_mis_ordenes_se_combina_con_y_con_los_estados_y_con_atrasadas(self):
        # El buscador combina con O los filtros de un mismo grupo (sin separator
        # entre ellos) y con Y los de grupos distintos. Mis ordenes tiene que ir
        # en un grupo propio: si cae en el de los estados o en el de Atrasadas,
        # al prenderlo junto con ellos trae tareas ajenas.
        search = self._arch(self.ana, "search", self.vista_busqueda)
        grupos, actual = [], []
        for nodo in search.iter("filter", "separator", "group"):
            if nodo.tag == "filter":
                if not nodo.get("context"):
                    actual.append(nodo.get("name"))
                continue
            if actual:
                grupos.append(actual)
            actual = []
        if actual:
            grupos.append(actual)
        grupo = next(g for g in grupos if "mis_ordenes" in g)
        self.assertEqual(sorted(grupo), ["mis_ordenes", "sin_asignar"])

    def test_el_tiempo_queda_a_nombre_de_quien_ejecuta(self):
        # Beto cubre la tarea asignada a Ana: el registro real es de Beto y la
        # asignacion no cambia.
        self.wo_fab.with_user(self.beto).button_start()
        self.assertEqual(self.wo_fab.time_ids.user_id, self.beto)
        self.assertEqual(self.wo_fab.working_user_ids, self.beto)
        self.wo_fab.with_user(self.beto).button_pending()
        self.assertEqual(self.wo_fab.last_working_user_id, self.beto)
        self.assertEqual(self.wo_fab.assigned_user_id, self.ana)
        self.assertEqual(self._buscar_con_filtro(self.ana, "mis_ordenes"), self.wo_fab)
