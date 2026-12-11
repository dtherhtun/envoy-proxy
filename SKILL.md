---
name: envoy-proxy
description: >
  Envoy proxy v1.40 (checked against v1.40.2): configuration validation, production-readiness
  auditing, xDS semantics, filter catalog, and troubleshooting. Covers static/dynamic config,
  listeners, HCM, clusters, TLS/mTLS/SDS, admin, observability, Wasm, MCP filters, and the
  1.39/1.40 breaking changes. Token-efficient references, not doc dumps.
tags:
  - envoy
  - proxy
  - xds
  - config-validation
  - networking
  - infrastructure
version: v1.40.2
---

# Envoy Proxy v1.40

Use for Envoy config validation, audits, filter lookups, xDS semantics, and troubleshooting.
Field names and type URLs here are checked against the v1.40.2 API protos. When in doubt, the
API reference at envoyproxy.io for the matching version wins.

## Mental Model

```
Bootstrap (node, admin, static_resources, dynamic_resources)
  ├── listeners          inbound entry points
  │   ├── listener_filters   (tls_inspector, proxy_protocol: before filter chain match)
  │   └── filter_chains  per-match filter sets (+ transport_socket for downstream TLS)
  │       └── filters    network filters (TCP layer)
  │           └── http_connection_manager (HCM, itself a network filter)
  │               ├── stat_prefix
  │               ├── route_config / rds
  │               └── http_filters  (HTTP layer, router last)
  └── clusters           upstream backends
      ├── load_assignment (cluster_name + endpoints)
      ├── health_checks
      ├── circuit_breakers
      ├── outlier_detection
      ├── typed_extension_protocol_options (upstream HTTP/2, HTTP/3)
      └── transport_socket (upstream TLS/mTLS/SDS)
```

**Critical invariants:**
- HCM `http_filters` must end with the router (`@type: type.googleapis.com/envoy.extensions.filters.http.router.v3.Router`).
- Since v1.39, every extension is resolved by the `@type` in `typed_config`. The `name` is only a label; a filter with a name and no `typed_config` is rejected.

## Workflow

### 1. Structural validation

Required keys, `typed_config` with a valid `@type`, HCM present, router last, route clusters defined.
Run `scripts/envoy-config-validator.py --path <file>`.

### 2. Security audit

Admin exposure, TLS versions and ciphers, SNI, upstream cert validation, access logging.

### 3. Resilience audit

connect_timeout, health_checks, circuit_breakers, outlier_detection, retry policy.
Run `scripts/envoy-auditor.py --path <file>`.

See `references/validation-checks.md`, `references/audit-checks.md`, `references/config-patterns.md`.
For filter `@type` URLs, read `references/filter-catalog.md`. For stats, access logs and tracing, read `references/observability.md`.
For anything that changed between versions, read `references/version-policy.md` first.

## Critical Pitfalls (hard-won)

| # | Pitfall | Symptom |
|---|---------|---------|
| 1 | `typeConfig` instead of `typed_config` | Unknown field, bootstrap rejected |
| 2 | Missing `typed_config` / `@type` | Rejected; name-only lookup removed in v1.39 |
| 3 | Router missing or not last in `http_filters` | Config rejected (terminal filter check) |
| 4 | Missing `stat_prefix` on HCM | Rejected (required field) |
| 5 | No `connect_timeout` on cluster | Defaults to 5s; often too long for internal hops |
| 6 | Admin on `0.0.0.0` without `allow_paths` | Every admin endpoint, incl. `/quitquitquit`, reachable |
| 7 | Route points to undefined cluster | 503 `NC` (no cluster) unless `validate_clusters` rejects it |
| 8 | Public listener without `transport_socket` | Plaintext traffic |
| 9 | Filter mutates headers after routing without `clearRouteCache()` | Stale route, possible auth bypass |
| 10 | Access log uses deprecated `format`/`json_format`/`typed_json_format` | Deprecation warnings; use `log_format` |
| 11 | Relying on `enforce_rsa_key_usage: false` | Ignored since v1.39; keyUsage always enforced |
| 12 | `http2_protocol_options` on a cluster | Deprecated; use `typed_extension_protocol_options` |

## Field Name Reference

Use these exact proto3 field names:

```
typed_config              (not typeConfig; always with "@type")
@type                     (type.googleapis.com/envoy.*)
stat_prefix
connect_timeout           (Duration string: "5s")
cluster_name              (ClusterLoadAssignment, envoy_grpc)
socket_address            {address, port_value}
listener_filters
filter_chains / filter_chain_match
http_filters
virtual_hosts             (inside route_config)
domains
routes
match                     {prefix | path | safe_regex | path_match_policy}
route                     (RouteAction; "route_action" is not a field)
cluster / weighted_clusters
request_headers_to_add / response_headers_to_add
transport_socket          {name: envoy.transport_sockets.tls, typed_config}
common_tls_context        (inside DownstreamTlsContext / UpstreamTlsContext)
tls_params                (inside common_tls_context)
tls_certificates          {certificate_chain, private_key}
tls_certificate_sds_secret_configs
validation_context        {trusted_ca, match_typed_subject_alt_names}
sni                       (UpstreamTlsContext)
log_format                {json_format | text_format_source}
allow_paths               (admin, flat list of StringMatcher, v1.37+)
typed_extension_protocol_options
```

`tls_context` (v2) does not exist in v3. Use `transport_socket`.

## xDS Quick Reference

| Resource | Type URL | Service |
|----------|----------|---------|
| Listener | `type.googleapis.com/envoy.config.listener.v3.Listener` | LDS |
| RouteConfiguration | `type.googleapis.com/envoy.config.route.v3.RouteConfiguration` | RDS |
| VirtualHost | `type.googleapis.com/envoy.config.route.v3.VirtualHost` | VHDS |
| Cluster | `type.googleapis.com/envoy.config.cluster.v3.Cluster` | CDS |
| ClusterLoadAssignment | `type.googleapis.com/envoy.config.endpoint.v3.ClusterLoadAssignment` | EDS |
| Secret | `type.googleapis.com/envoy.extensions.transport_sockets.tls.v3.Secret` | SDS |
| Runtime | `type.googleapis.com/envoy.service.runtime.v3.Runtime` | RTDS |

**Protocols:** SotW, incremental (delta) xDS, ADS, incremental ADS.
**Bootstrap:** the management-server cluster must be a static cluster in `static_resources`.
**File subscriptions:** watched with inotify/kqueue; no ACK/NACK. The last valid config stays, rejections show in stats and logs. SDS file sources can also poll (`poll_interval`, v1.40).

## Admin Interface

Bind to `127.0.0.1:9901` (or `::1`). **Never bind to `0.0.0.0` without `allow_paths`.**

Key endpoints:
- `GET /ready`: readiness probe (200 LIVE, 503 otherwise)
- `GET /server_info`: version, state, uptime
- `GET /clusters`: upstream hosts and health flags
- `GET /config_dump`: live config (`?resource=`, `?mask=`, `?include_eds`)
- `GET /stats?filter=<regex>`: metrics; `&invert_filter` excludes matches (v1.40)
- `GET /stats/prometheus`: Prometheus scrape target
- `POST /logging?level=debug`: change log levels
- `POST /drain_listeners[?graceful]`: since v1.40 a non-graceful drain also notifies connections

State-changing endpoints require POST; GET on them returns 405.

## Observability

**Stats:** `http.<stat_prefix>.*`, `cluster.<name>.*`, `listener.<address>.*`, `server.*`.
**Access log:** `log_format.json_format` for JSON, `log_format.text_format_source.inline_string` for text. Add a filter for noisy paths.
**Tracing:** Zipkin, OpenTelemetry, Datadog, configured on HCM `tracing.provider`. Since v1.39 the OTel tracer honors HCM sampling decisions over an incoming `traceparent`.

## Security Priority Order

1. **CRITICAL**: admin exposed, TLS below 1.2, public listener without TLS
2. **HIGH**: no health_checks, no circuit_breakers, no access_log, `trust_chain_verification: ACCEPT_UNTRUSTED`
3. **MEDIUM**: no SNI on upstream TLS, no upstream cert validation, no retry policy
4. **LOW**: LB strategy, outlier thresholds, connect_timeout left at the 5s default
