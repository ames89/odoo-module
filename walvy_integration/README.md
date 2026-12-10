# walvy_integration (Odoo 20)

Conector Odoo ↔ Backend Walvy según el **contrato de los tres servicios** (borrador 08/12/2026, PDF de Luis) y la **guía de implementación** (09/12/2026). Este árbol es el **paquete 0 (scaffold)**: la infraestructura compartida queda lista y la lógica de negocio de cada servicio queda en stubs con nombres y firmas fijos, para que varios agentes trabajen en paralelo sin pisarse.

| Servicio | Dirección | Ruta (provisoria, configurable) | Paquete |
|---|---|---|---|
| 1. Contratación | Odoo → Walvy | `POST /integrations/odoo/v1/contracts/events` | 1 |
| 2. Beneficiarios (lotes) | Odoo → Walvy | `POST /integrations/odoo/v1/beneficiaries/batches` | 2 |
| 3. Activaciones y avisos | Walvy → Odoo | `POST /walvy/v1/events` | 3 |

## Arquitectura

```
Negocio (contrato / beneficiario)           Walvy worker
   │ misma transacción                        │ HTTPS + HMAC v1
   ▼                                          ▼
walvy.outbox ──cron _cron_dispatch──►  Backend Walvy      controllers/events.py
   │ firma bytes exactos (http_client)                     │ 1 tamaño 2 firma 3 nonce
   │ walvy.outbox.attempt por intento                      │ 4 JSON 5 idempotencia
   ▼                                                       ▼
_walvy_on_outbox_result() del modelo origen     services/event_handlers.HANDLERS
                                                  walvy.inbox (respuesta guardada)
```

Reglas que el scaffold ya hace cumplir:

- El evento se encola en la misma transacción que el cambio de negocio. Nunca hay llamadas de red en `create`/`write`.
- El payload se serializa **una sola vez** (`json.dumps(ensure_ascii=False, separators=(",", ":"))`) y esos bytes se firman y se reenvían intactos en cada reintento.
- Cada intento lleva timestamp, `X-Request-Id` y firma nuevos, y la misma `Idempotency-Key` (`walvy.outbox.event_uuid`).
- Un solo evento en vuelo por contrato (`contract_model` + `contract_id`); contratos distintos van en paralelo.
- Reintentos según 2.9: 6 intentos, espera 60/300/900/3600/14400 s, `Retry-After` en 429, `409 REQUEST_IN_PROGRESS` reintentable, 4xx definitivos a `failed`.
- El receptor autentica **antes** de parsear JSON y falla cerrado: mientras un handler sea stub responde 501 sin escribir nada de negocio (Walvy reintenta).
- Las claves HMAC **no** viven en la base ni en el código.

## Árbol

```
walvy_integration/
├── __manifest__.py              depends: ['base'] (agregar sale/suscripciones tras inventario)
├── controllers/events.py        [P0 hecho · P3 completa] POST /walvy/v1/events
├── models/
│   ├── walvy_outbox.py          [P0] cola saliente + cron + _enqueue()
│   ├── walvy_outbox_attempt.py  [P0] registro de intentos
│   ├── walvy_inbox.py           [P0] idempotencia entrante
│   ├── walvy_request_nonce.py   [P0] anti-replay X-Request-Id
│   ├── res_config_settings.py   [P0] Ajustes > Walvy
│   ├── res_partner.py           [P1] empresa cliente (walvy_company_id)
│   ├── sale_order.py            [P1] contrato: stub vacío hasta confirmar el modelo real
│   ├── walvy_beneficiary.py     [P2 · P3 actualiza estado]
│   └── walvy_beneficiary_batch.py [P2] lote + _cron_build_batches + _walvy_on_outbox_result
├── wizards/beneficiary_import.py [P2] importación CSV/Excel
├── services/
│   ├── hmac_signer.py           [P0] firma/verificación v1 (Python puro)
│   ├── secrets.py               [P0] claves desde entorno / odoo.conf
│   ├── http_client.py           [P0] POST firmado, sin lógica de negocio
│   ├── retry_policy.py          [P0] clasificación 2.6 y espera 2.9
│   ├── errors.py                [P0] códigos estables y forma de respuesta 2.5
│   ├── serializers.py           [P1/P2] payloads de los servicios 1 y 2
│   └── event_handlers.py        [P3] un handler por event_type
├── security/                    grupos group_walvy_operator / group_walvy_manager + ir.access.csv (formato Odoo 20: model_id por nombre, operation ⊂ "crud")
├── data/ir_config_parameter.xml valores iniciales (noupdate)
├── data/ir_cron.xml             3 crons, todos inactivos
├── views/                       monitor de envíos y avisos, ajustes, beneficiarios, menús
└── tests/                       common.py, mock_walvy.py + tests de P0
```

## Interfaces para los demás paquetes

### Encolar un envío (paquetes 1 y 2)

```python
self.env["walvy.outbox"]._enqueue(
    service="contract",            # o "beneficiary_batch"
    event_type="contract.created",
    record=contract,               # origen; recibe el resultado
    payload_dict=payload,          # de services.serializers
    contract=contract,             # serializa por contrato (2.8)
    contract_version=version,      # solo servicio 1
    event_uuid=batch.batch_id,     # opcional; en lotes, batch_id == Idempotency-Key
)
```

### Recibir el resultado (paquetes 1 y 2)

El modelo origen implementa:

```python
def _walvy_on_outbox_result(self, outbox, http_status, response_json):
    ...  # guardar walvy_*_id, resultados por operación, contract_quota
```

Se llama cuando el evento termina en `done` o `failed` (no en reintentos).

### Handler de aviso entrante (paquete 3)

```python
# services/event_handlers.py
def handle_activated(env, payload, inbox):
    # env usa walvy.service_user_id. Lanzar WalvyError(code, msg, http_status) para rechazar.
    return {"event_type": "beneficiary.activated", "applied": True, ...}

HANDLERS["beneficiary.activated"] = handle_activated
```

Pendiente del paquete 3 en el controller (marcado `TODO`): reservar la `Idempotency-Key` con `INSERT ... ON CONFLICT` para carreras concurrentes y validar el esquema de cada aviso.

## Configuración

Parámetros `ir.config_parameter` (Ajustes > Walvy): `walvy.base_url`, `walvy.path_contracts`, `walvy.path_batches`, `walvy.timeout`, `walvy.max_attempts`, `walvy.backoff`, `walvy.batch_size`, `walvy.dispatch_enabled`, `walvy.inbound_enabled`, `walvy.timestamp_window`, `walvy.nonce_ttl`, `walvy.retention_days`, `walvy.max_body_bytes`, `walvy.service_user_id`.

Claves HMAC (variable de entorno, que gana, u opción en `odoo.conf`):

```ini
[options]
walvy_out_key_id = odoo-to-walvy-dev-01
walvy_out_secret = <secreto Odoo→Walvy>
walvy_in_keys = walvy-to-odoo-dev-01:<secreto>,walvy-to-odoo-dev-02:<secreto-nuevo>
```

`WALVY_OUT_KEY_ID`, `WALVY_OUT_SECRET` y `WALVY_IN_KEYS` funcionan igual. `walvy_in_keys` admite varias claves a la vez para rotar sin corte.

nginx (Erick): exponer solo `location = /walvy/v1/events` hacia Odoo, con límite de tamaño y `proxy_read_timeout 35s` (guía paso 9).

## Activar

1. Instalar: `odoo-bin -c odoo.conf -d <bd> -i walvy_integration --stop-after-init`.
2. Configurar las claves en `odoo.conf` y reiniciar.
3. Ajustes > Walvy: URL base, usuario de servicio e interruptores.
4. Ajustes > Técnico > Acciones planificadas: activar los crons "Walvy: ...".

## Particularidades de Odoo 20 (verificadas instalando en 20.0)

Cosas que cambiaron respecto de versiones anteriores y que todos los paquetes deben respetar:

- **ACL**: ya no existe `ir.model.access`. Se usa `security/ir.access.csv` con columnas `id,name,model_id,group_id/id,operation,domain`; `model_id` es el nombre del modelo (`walvy.outbox`) y `operation` un subconjunto de `crud` (`r`, `cru`, `crud`...). Admite `domain` (reemplaza a las record rules simples).
- **Parámetros**: `ir.config_parameter` ya no tiene `get_param`/`set_param`. Usar `get_str`, `get_int`, `get_bool`, `get_float` y `set_*`.
- **Restricciones SQL**: `models.Constraint(...)` como atributo de clase (no `_sql_constraints`).
- **Acciones**: `target="inline"` ya no es válido en `ir.actions.act_window`.
- **Grupos**: `res.groups` usa `privilege_id` (no `category_id`).
- **Nombres reservados**: no llamar `_register` a un método de modelo (choca con un atributo interno del ORM).
- Vistas: `<list>` (no `<tree>`) e `invisible="expr"` (no `attrs`).

## Tests

```bash
odoo-bin -c odoo.conf -d <bd_test> -i walvy_integration --test-tags /walvy_integration --stop-after-init
```

23 tests, todos verdes en Odoo 20.0 (commit 9b4c03e de la rama 20.0, Community, PostgreSQL 16): vector de firma oficial del contrato (sección 6), rotación de claves, política de reintentos, cola saliente (bytes exactos, reintento, error definitivo, reenvío manual con la misma clave, un evento por contrato, despacho con `MockWalvy`) y receptor (503 apagado, 401 por firma/clave/replay, 400 tipo desconocido, 501 con handler stub, replay idempotente con `replayed: true` y 409 `IDEMPOTENCY_CONFLICT`).

## Puntos abiertos que afectan el código

- La firma v1 no cubre `Idempotency-Key` (guía p. 11). No cambiar sin acuerdo con Erick y Backend.
- Modelo real del contrato y dependencias Enterprise: pendiente del inventario (G1/G4).
- Política de bajas, cupo tras invitación vencida y suspensión individual: puntos abiertos 4, 6 y 7 del contrato.
- El RUT de ejemplo del contrato (76.123.456-7) no pasa el módulo 11; usar fixtures válidos.
