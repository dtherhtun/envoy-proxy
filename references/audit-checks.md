# Audit Checks (v1.40)

Result: PASS / FAIL. FAIL on CRITICAL or HIGH = fix before production.

## Security

### SEC-001: Admin Interface Exposure (CRITICAL)

- `admin.address.socket_address.address` is `127.0.0.1` or `::1`
- Fail if `0.0.0.0`, `::` or an external IP without `admin.allow_paths` (a flat list of
  matchers, v1.37+). Non-listed paths then return 403.

### SEC-002: TLS Protocol Version (CRITICAL)

- `common_tls_context.tls_params.tls_minimum_protocol_version` absent (defaults to TLSv1_2),
  `TLSv1_2` or `TLSv1_3`
- Fail if `TLSv1_0` or `TLSv1_1`. Per-certificate `tls_params` (v1.40) can lower the floor:
  check those too.

### SEC-003: Listener Transport Socket (CRITICAL)

- Every external listener's filter chains have a `transport_socket` with
  `DownstreamTlsContext`
- Internal plaintext listeners: document why

### SEC-004: TLS Cipher Suites (MEDIUM)

- No RC4, DES, 3DES, MD5 in `tls_params.cipher_suites`; default list is fine for most

### SEC-005: Upstream Cert Validation (HIGH)

- Upstream TLS has `validation_context.trusted_ca` and a SAN matcher
  (`match_typed_subject_alt_names`)
- Fail if `trust_chain_verification: ACCEPT_UNTRUSTED` or no `validation_context`
- `enforce_rsa_key_usage` is ignored since v1.39: drop it

### SEC-006: SNI (MEDIUM)

- Upstream: `UpstreamTlsContext.sni` set, or `upstream_http_protocol_options.auto_sni: true`
  in the cluster's `HttpProtocolOptions`
- Downstream: `tls_inspector` present when chains match on `server_names`

## Resilience

### RES-001: Cluster Connect Timeout (LOW)

- `connect_timeout` set explicitly; default is 5s
- Suggested: 1-2s internal, 2-5s external

### RES-002: Health Checks (HIGH)

- Every STATIC / DNS cluster with more than one host has `health_checks`
  (EDS clusters often get health from the control plane)
- `timeout`, `interval`, `unhealthy_threshold`, `healthy_threshold` set

### RES-003: Circuit Breakers (HIGH)

- `circuit_breakers.thresholds` with at least `max_connections` and `max_retries`
  (defaults are 1024 connections and 3 retries)

### RES-004: Outlier Detection (LOW)

- Recommended for clusters with 3+ endpoints: `consecutive_5xx`, `interval`,
  `base_ejection_time`, `max_ejection_percent`

### RES-005: Retry Policy (MEDIUM)

- Route or virtual host `retry_policy` with `retry_on`, `num_retries`, `per_try_timeout`

### RES-006: Route Timeouts (MEDIUM)

- Route `timeout` (default 15s) and HCM `stream_idle_timeout` set on purpose

## Operations

### OPS-001: Access Logging (HIGH)

- HCM `access_log` with at least one sink, using `log_format` (not deprecated `format` /
  `json_format` / `typed_json_format`)

### OPS-002: Deprecated Fields (MEDIUM)

- No deprecated fields: cluster `http2_protocol_options`, `dns_refresh_rate`,
  `dns_resolvers`, Wasm `PluginConfig.capability_restriction_config`, file access log
  `format`. Watch `runtime.deprecated_feature_use`.

### OPS-003: Graceful Draining (MEDIUM)

- HCM `drain_timeout` set; v1.39 `drain_timeout_jitter` spreads GOAWAYs across a fleet
- Shutdown hooks call `POST /drain_listeners?graceful` before stopping
