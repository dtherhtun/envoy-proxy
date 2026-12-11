# Version Policy and Changes since v1.38

Target: v1.40.x (checked against v1.40.2). Sources, all from envoyproxy:
- https://www.envoyproxy.io/docs/envoy/latest/version_history/version_history
- `changelogs/1.39.0.yaml`, `changelogs/1.40.0.yaml` in github.com/envoyproxy/envoy

Release line: 1.39.0 (July 14, 2026), 1.40.0 to 1.40.2 (current). Older lines get security
patch releases for about a year; read `server.version` or `GET /server_info` before advising.

## Breaking or behavior changes that affect configs

### v1.39
- **Extensions are resolved only by `typed_config` `@type`.** The runtime guard
  `envoy.reloadable_features.no_extension_lookup_by_name` and lookup by `name` are removed.
  A filter, access logger, tracer or transport socket without `typed_config` is rejected.
- **TLS:** `UpstreamTlsContext.enforce_rsa_key_usage` is deprecated and ignored. keyUsage in
  peer certificates is always enforced.
- **tls_inspector:** enforces client TLS versions 1.0 to 1.3. Revert guard:
  `envoy.reloadable_features.tls_inspector_enforce_client_tls_version`.
- **Tracing (OpenTelemetry):** honors Envoy's own sampling decision (`overall_sampling`, etc.)
  even when an incoming `traceparent` says sampled.
- **Router:** upstream TLS failure reasons are no longer sent in the response body to clients;
  they stay in `%UPSTREAM_TRANSPORT_FAILURE_REASON%`.
- **Header matching:** `HeaderMatcher` on a header with several values now matches each value,
  not the comma-joined string.
- **Wasm:** upstream HTTP Wasm stats moved from the cluster scope to the root scope.
- **TLS:** brotli certificate compression is off by default
  (`envoy.reloadable_features.tls_certificate_compression_brotli`).

### v1.40
- **HTTP/2:** unset options always use safe defaults (1024 concurrent streams, 16 MiB stream
  window, 24 MiB connection window). The `safe_http2_options` guard is gone.
- **mcp_router:** new `McpBackend.header_forwarding`; the default no longer forwards all
  downstream request headers upstream. Check MCP gateways that relied on that.
- **OAuth2:** flow cookies (`OauthHMAC`, `OauthExpires`, `RefreshToken`, `OauthNonce`,
  `CodeVerifier`) are always stripped before forwarding upstream.
- **local_ratelimit:** an exhausted `shadow_mode` descriptor no longer short-circuits the
  others, so some requests that passed before can now be limited.
- **Wasm:** `PluginConfig.capability_restriction_config` is deprecated; use
  `VmConfig.capability_restriction_config`.
- **reverse_tunnel:** `auto_close_connections` deprecated and ignored.
- **Admin:** non-graceful `/drain_listeners` now starts a real drain sequence.
- **Access log:** JSON logs render integer operators (`%BYTES_SENT%`, `%DURATION%`) as
  integers; `%COALESCE()%` returns a present-but-empty value instead of skipping it.
- More than 20 runtime guards removed (HTTP/2, QUIC, websocket, ext_authz, ext_proc, tcp_proxy,
  on_demand, tls `reject_empty_trusted_ca_file`, ...). Configs that set them in a runtime
  layer get no effect.
- Build only: bzlmod replaces WORKSPACE, Clang/libc++ default, AWS-LC removed, Wasm engine
  selected with `--@proxy-wasm-cpp-host//bazel:engine=<engine>`, Debian 11 packages dropped.

## New features worth knowing (1.39 and 1.40)

- HTTP filters: `bandwidth_share`, `filter_chain` (sub-chains per route), `upstream_rbac`,
  `body_size_limit` (1.40), `mcp_json_rest_bridge`.
- MCP filter: `reject_duplicate_keys`, `early_terminate_when_routable`, `NOOP` traffic mode,
  per-route config, `max_supported_protocol_version` (MCP `2026-07-28`).
- MCP router: elicitation/sampling passthrough, `lazy_initialization`.
- OAuth2: `PRIVATE_KEY_JWT` client auth, `forward_id_token`, `post_logout_redirect_uri`,
  `token_cookie_chunking`.
- TLS: per-certificate `tls_params`, `suppress_client_ca_list`, CNSA compliance policies,
  `%DOWNSTREAM_TLS_GROUP%` / `%UPSTREAM_TLS_GROUP%` (post-quantum key exchange visibility).
- Access log: `%LISTENER_NAME%`, `%UPSTREAM_SERVER_NAME%`, `%ROUTE_RESOLUTION_TIME_US%`,
  `COMMON_DURATION` points `DS_CX_BEG`, `DS_HS_BEG`, `DS_RX_HDR_END`.
- HCM: `drain_timeout_jitter`; `HttpProtocolOptions.max_connection_duration_jitter`.
- Upstream: several health checkers per cluster, UDP health checker, `per_worker_subset` LB.
- Stats: per-cluster and per-listener `stats_matcher`; admin `/stats?invert_filter`.
- Router: `RetryPolicy.refresh_cluster_on_retry`, `RedirectAction.path_rewrite`,
  `route_specifiers`, priority group cluster specifier.
- Admin: `/peak_heap_dump` (tcmalloc builds).

## API versioning rules

- v3 is the only API version. v2 type URLs (`envoy.config.listener.v2.*`, `envoy.api.v2.*`)
  are rejected.
- Deprecated v3 fields stay in the protos while v3 lives, but using one logs a warning and
  bumps `runtime.deprecated_feature_use`. Some are ignored outright (see above), so treat
  "deprecated" as "migrate now".
- Behavior changes ship behind `envoy.reloadable_features.*` runtime guards and the guard is
  removed in a later release. Never build on flipping a guard back.
- `config` (google.protobuf.Struct) is gone from v3; always `typed_config` (Any).
