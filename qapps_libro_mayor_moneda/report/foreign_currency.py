# Copyright 2026 QEI SRL (Polpo)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
"""Acumulado en moneda extranjera del libro mayor.

amount_currency de un apunte en la moneda de la compania trae pesos. OCA lo suma
junto con los importes en moneda extranjera al armar el saldo inicial, asi que
en una cuenta sin moneda extranjera definida el acumulado arranca de una mezcla
de monedas. Aca esas cuentas se calculan solo con los apuntes en moneda
extranjera y por moneda. Es solo presentacion: no se escribe ningun asiento."""

from odoo import fields

# Id de la moneda de la compania del reporte. Ausente: el reporte no muestra
# moneda extranjera y no se calcula nada.
FOREIGN_CTX_KEY = "qapps_gl_company_currency_id"
# Ids de los asientos de cierre de ejercicio del periodo.
CLOSING_CTX_KEY = "qapps_gl_closing_move_ids"
# En los saldos y en las lineas centralizadas: {id de moneda: importe}.
FOREIGN_KEY = "qapps_foreign"
# En el saldo inicial: el importe en moneda extranjera antes de que OCA lo ponga en
# cero.
OWN_KEY = "qapps_bal_curr"
# En una linea centralizada: junta algun apunte de un cierre de ejercicio.
CLOSING_KEY = "qapps_has_closing"
# En cada linea: acumulado en la moneda de la linea; None en las que no son en
# moneda extranjera.
CUMUL_KEY = "qapps_cumul_curr"


def has_closings(env):
    """El tipo de cierre lo agrega account_fiscal_year_closing: sin ese modulo
    no hay asientos de cierre y el acumulado no se corta."""
    return "closing_type" in env["account.move"]._fields


def get_closing_move_ids(env, company_id, date_from, date_to):
    if not has_closings(env):
        return []
    domain = [
        ("closing_type", "=", "closing"),
        ("date", ">=", fields.Date.to_date(date_from)),
        ("date", "<=", fields.Date.to_date(date_to)),
    ]
    if company_id:
        domain.append(("company_id", "=", company_id))
    return env["account.move"].search(domain).ids


def get_foreign_initial(env, domain, company_currency_id, by_partner=False):
    """{(cuenta,) o (cuenta, contacto): {moneda: importe}} de los apuntes en
    moneda extranjera del saldo inicial, para las cuentas que no tienen una
    moneda extranjera definida (las que la tienen no mezclan).

    El cierre de ejercicio cancela esas cuentas en pesos, sin importe en moneda
    extranjera: lo anterior al ultimo cierre queda saldado y no se arrastra. El
    cierre se busca con el mismo dominio y la misma agrupacion que el saldo en
    pesos, asi que los dos saldos se cortan en los mismos casos."""
    groupby = ["account_id"] + (["partner_id"] if by_partner else [])
    line_model = env["account.move.line"]

    def key_of(row):
        return tuple(row[name][0] if row[name] else 0 for name in groupby)

    closings = {}
    if has_closings(env):
        closings = {
            key_of(row): fields.Date.to_date(row["date"])
            for row in line_model.read_group(
                domain + [("move_id.closing_type", "=", "closing")],
                ["date:max"],
                groupby,
                lazy=False,
            )
        }
    foreign_domain = domain + [
        ("currency_id", "!=", company_currency_id),
        "|",
        ("account_id.currency_id", "=", False),
        ("account_id.currency_id", "=", company_currency_id),
    ]
    result = {}
    for closing_date in {None, *closings.values()}:
        after_closing = [("date", ">", closing_date)] if closing_date else []
        for row in line_model.read_group(
            foreign_domain + after_closing,
            ["amount_currency:sum"],
            groupby + ["currency_id"],
            lazy=False,
        ):
            key = key_of(row)
            if closings.get(key) == closing_date:
                amounts = result.setdefault(key, {})
                amounts[row["currency_id"][0]] = row["amount_currency"]
    return result


def accumulate_lines(
    move_lines, initial, company_currency_id, closing_move_ids=(), starts=()
):
    """Escribe el acumulado por moneda en cada linea y devuelve el final.

    Vuelve a cero despues del dia de un cierre de ejercicio, con el mismo
    criterio que el saldo inicial: lo que se asento el dia del cierre queda
    saldado aunque se liste despues. Con starts (inicios de ejercicio) tambien
    vuelve a cero en cada uno, igual que el acumulado en pesos cuando se
    reinician los resultados por ejercicio."""
    cumul = dict(initial)
    pending = list(starts)
    closed_on = None
    # Las lineas comunes ya vienen por fecha; las centralizadas, por diario.
    for line in sorted(move_lines, key=lambda ln: fields.Date.to_date(ln["date"])):
        line_date = fields.Date.to_date(line["date"])
        if closed_on and line_date > closed_on:
            cumul = {}
            closed_on = None
        while pending and line_date >= pending[0]:
            pending.pop(0)
            cumul = {}
        currency_id = line["currency_id"][0] if line["currency_id"] else False
        line[CUMUL_KEY] = None
        if currency_id and currency_id != company_currency_id:
            cumul[currency_id] = cumul.get(currency_id, 0.0) + line["bal_curr"]
            line[CUMUL_KEY] = cumul[currency_id]
        else:
            # Una linea centralizada junta varios apuntes y no tiene moneda.
            for key, amount in (line.get(FOREIGN_KEY) or {}).items():
                cumul[key] = cumul.get(key, 0.0) + amount
        if closing_move_ids and (
            line.get(CLOSING_KEY) or line.get("entry_id") in closing_move_ids
        ):
            closed_on = line_date
    return {} if closed_on else cumul


def restore_own_balance(item):
    """OCA pone en cero el saldo inicial en moneda extranjera, tambien en las
    cuentas que tienen una definida, y lo descuenta del final. En esas cuentas el
    saldo no mezcla monedas: se repone lo que falte en los dos."""
    init_bal = item["init_bal"]
    missing = init_bal.get(OWN_KEY, init_bal["bal_curr"]) - init_bal["bal_curr"]
    init_bal["bal_curr"] += missing
    item["fin_bal"]["bal_curr"] += missing


def apply_foreign_currency(
    env, res, company_currency_id, closing_move_ids=(), starts=()
):
    """Aplica el acumulado sobre la salida de OCA, en el lugar.

    Las cuentas con moneda extranjera definida llevan sus propios saldos, con el
    inicial incluido, y el acumulado de cada linea. En las demas, el saldo inicial y el
    final pasan a ser los de la moneda extranjera de sus apuntes; si hay mas de
    una no existe un unico saldo y esas celdas quedan vacias. starts solo se
    aplica a las cuentas de resultado."""
    general_ledger = res["general_ledger"]
    accounts = env["account.account"].browse([acc["id"] for acc in general_ledger])
    pl_ids = set(accounts.filtered(lambda acc: not acc.include_initial_balance).ids)
    for account in general_ledger:
        own_currency_id = account["currency_id"]
        is_foreign = own_currency_id and own_currency_id != company_currency_id
        account_starts = starts if account["id"] in pl_ids else ()
        grouped = "list_grouped" in account
        if is_foreign:
            for item in [account, *(account["list_grouped"] if grouped else [])]:
                restore_own_balance(item)
        balances = []
        for item in account["list_grouped"] if grouped else [account]:
            if is_foreign:
                initial = {own_currency_id: item["init_bal"]["bal_curr"]}
            else:
                initial = item["init_bal"].get(FOREIGN_KEY) or {}
            final = accumulate_lines(
                item["move_lines"],
                initial,
                company_currency_id,
                # Con moneda propia el cierre ya trae el importe que la cancela.
                () if is_foreign else closing_move_ids,
                account_starts,
            )
            balances.append((item, initial, final))
        if is_foreign:
            continue
        currency_ids = set()
        for _item, initial, final in balances:
            currency_ids.update(initial, final)
        currency_id = currency_ids.pop() if len(currency_ids) == 1 else False
        for item, initial, final in balances:
            item["init_bal"]["bal_curr"] = initial.get(currency_id, 0.0)
            item["fin_bal"]["bal_curr"] = final.get(currency_id, 0.0)
        if grouped:
            for key in ("init_bal", "fin_bal"):
                account[key]["bal_curr"] = sum(
                    item[key]["bal_curr"] for item, _initial, _final in balances
                )
        # La pantalla y el PDF leen la moneda del saldo inicial y la del final de la
        # cuenta del libro; el Excel, cuando agrupa, de accounts_data.
        account["currency_id"] = currency_id
        account["fin_bal_currency_id"] = currency_id
        account_data = res["accounts_data"][account["id"]]
        account_data["currency_id"] = currency_id
        account_data["currency_name"] = (
            env["res.currency"].browse(currency_id).name if currency_id else False
        )
