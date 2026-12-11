# Validation Checks (v1.40)

Structural correctness. Run before any other check. Exit non-zero if any FAIL.
For a definitive answer, run the real binary: `envoy --mode validate -c envoy.yaml`.

## Top-level fields

```
node:      required when using xDS (id + cluster); recommended always
admin:     optional in Envoy, required by this skill's policy (bound to localhost)
static_resources / dynamic_resources
```

## Listener validation

- `name` non-empty and unique
- `address.socket_address` with `address` + `port_value`
- At least one `filter_chains` entry, each with `filters`
- Every filter, listener filter, access logger and transport socket has `typed_config`
  with an `@type` (name-only lookup removed in v1.39)
- `typed_config["@type"]` starts with `type.googleapis.com/envoy.` (or a contrib/udpa type)
- HCM (`...http_connection_manager.v3.HttpConnectionManager`): `stat_prefix` non-empty,
  `route_config` or `rds` present, `http_filters` ends with
  `type.googleapis.com/envoy.extensions.filters.http.router.v3.Router`

## Cluster validation

- `name` non-empty, unique across static + dynamic
- `type` one of STATIC, STRICT_DNS, LOGICAL_DNS, EDS, ORIGINAL_DST, or `cluster_type` (custom)
- `connect_timeout` parsable if set (default 5s)
- STATIC / STRICT_DNS / LOGICAL_DNS need `load_assignment` with `cluster_name` and at least
  one endpoint; EDS needs `eds_cluster_config`
- `transport_socket.typed_config["@type"]` is a TLS context type for TLS

## Cross-reference

- Every route `cluster` resolves to a defined cluster (static route_config validates this by
  default; RDS does not, and gives 503 `NC` at runtime)
- Every SDS secret name resolves
- xDS `envoy_grpc.cluster_name` points to a static cluster

## Common errors

| Field | Problem | Fix |
|------|--------|-----|
| `typeConfig` | Unknown field, bootstrap rejected | Rename to `typed_config` |
| Filter with only `name` | Rejected since v1.39 | Add `typed_config` with `@type` |
| v2 type URL (`envoy.config.*.v2`, `envoy.api.v2`) | Rejected | Use v3 type URL |
| Short type URL (`envoy.config.http.v3.Router`) | Unknown type, rejected | Full `envoy.extensions.filters.http.router.v3.Router` |
| `tls_context` | v2 field, gone | `transport_socket` with TLS context |
| `load_assignment` without `cluster_name` | Rejected (required) | Set to the cluster name |
| `expected_codes` in HTTP health check | Unknown field | `expected_statuses` (Int64Range) |
