"""PAQUETE 1 (Contratación) - contrato.

STUB sin clase a propósito: el modelo de contrato real (sale.order,
suscripción Enterprise u otro) se confirma con el inventario de la
instancia (guía G1/G4). Cuando se confirme:
  1. agregar la dependencia real en __manifest__.py ('sale_management', ...)
  2. definir aquí la clase con _inherit y los campos:
       walvy_contract_id, walvy_contract_version (monotónico, bajo bloqueo),
       walvy_access_status, walvy_access_changed_at, walvy_last_event_at
  3. en las transiciones de negocio reales llamar
       self.env['walvy.outbox']._enqueue('contract', event_type, self, payload, contract=self,
                                          contract_version=version)
  4. implementar _walvy_on_outbox_result(outbox, http_status, response_json)
     para guardar walvy_company_id / walvy_contract_id (3.3).
"""
