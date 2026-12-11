# Filter Catalog v1.40

Compact cross-reference. `name` is a label; Envoy picks the extension by `@type` (v1.39+).
Full docs at envoyproxy.io.

## Listener Filters (`listeners[].listener_filters[]`)

| Name | @type | Purpose |
|------|-------|---------|
| TLS Inspector | `envoy.extensions.filters.listener.tls_inspector.v3.TlsInspector` | SNI/ALPN for chain match |
| Proxy Protocol | `envoy.extensions.filters.listener.proxy_protocol.v3.ProxyProtocol` | PROXY v1/v2 |
| Original Dst | `envoy.extensions.filters.listener.original_dst.v3.OriginalDst` | Transparent proxy |
| HTTP Inspector | `envoy.extensions.filters.listener.http_inspector.v3.HttpInspector` | Detect HTTP/1 vs 2 |

## Network Filters (`filter_chains[].filters[]`)

| Name | @type | Purpose |
|------|-------|---------|
| `envoy.filters.network.http_connection_manager` | `envoy.extensions.filters.network.http_connection_manager.v3.HttpConnectionManager` | L7 HTTP |
| `envoy.filters.network.tcp_proxy` | `envoy.extensions.filters.network.tcp_proxy.v3.TcpProxy` | L4 proxy |
| `envoy.filters.network.ratelimit` | `envoy.extensions.filters.network.ratelimit.v3.RateLimit` | Global RL |
| `envoy.filters.network.local_ratelimit` | `envoy.extensions.filters.network.local_ratelimit.v3.LocalRateLimit` | Local RL |
| `envoy.filters.network.connection_limit` | `envoy.extensions.filters.network.connection_limit.v3.ConnectionLimit` | Max conns |
| `envoy.filters.network.ext_authz` | `envoy.extensions.filters.network.ext_authz.v3.ExtAuthz` | L4 authz (`shadow_mode` 1.40) |
| `envoy.filters.network.rbac` | `envoy.extensions.filters.network.rbac.v3.RBAC` | L4 RBAC |
| `envoy.filters.network.direct_response` | `envoy.extensions.filters.network.direct_response.v3.Config` | Fixed reply |
| `envoy.filters.network.wasm` | `envoy.extensions.filters.network.wasm.v3.Wasm` | Wasm L4 |
| `envoy.filters.network.ext_proc` | `envoy.extensions.filters.network.ext_proc.v3.NetworkExternalProcessor` | L4 ext_proc |
| `envoy.filters.network.golang` | contrib: `envoy.extensions.filters.network.golang.v3alpha.Config` | Go, contrib image only |

## HTTP Filters (HCM `http_filters[]`)

**Ordering:** the router is the terminal filter and MUST be last. Envoy rejects other orders.

| Name | @type | Placement |
|------|-------|-----------|
| `envoy.filters.http.router` | `envoy.extensions.filters.http.router.v3.Router` | LAST, required |
| `envoy.filters.http.cors` | `envoy.extensions.filters.http.cors.v3.Cors` | Early |
| `envoy.filters.http.jwt_authn` | `envoy.extensions.filters.http.jwt_authn.v3.JwtAuthentication` | Before authz |
| `envoy.filters.http.oauth2` | `envoy.extensions.filters.http.oauth2.v3.OAuth2` | Before authz |
| `envoy.filters.http.ext_authz` | `envoy.extensions.filters.http.ext_authz.v3.ExtAuthz` | After authn |
| `envoy.filters.http.rbac` | `envoy.extensions.filters.http.rbac.v3.RBAC` | After authn |
| `envoy.filters.http.local_ratelimit` | `envoy.extensions.filters.http.local_ratelimit.v3.LocalRateLimit` | After auth |
| `envoy.filters.http.ratelimit` | `envoy.extensions.filters.http.ratelimit.v3.RateLimit` | After auth |
| `envoy.filters.http.ext_proc` | `envoy.extensions.filters.http.ext_proc.v3.ExternalProcessor` | Varies |
| `envoy.filters.http.lua` | `envoy.extensions.filters.http.lua.v3.Lua` | Varies |
| `envoy.filters.http.wasm` | `envoy.extensions.filters.http.wasm.v3.Wasm` | Varies |
| `envoy.filters.http.golang` | contrib: `envoy.extensions.filters.http.golang.v3alpha.Config` | Contrib image only |
| `envoy.filters.http.header_mutation` | `envoy.extensions.filters.http.header_mutation.v3.HeaderMutation` | Varies |
| `envoy.filters.http.grpc_json_transcoder` | `envoy.extensions.filters.http.grpc_json_transcoder.v3.GrpcJsonTranscoder` | Before router |
| `envoy.filters.http.grpc_web` | `envoy.extensions.filters.http.grpc_web.v3.GrpcWeb` | Before router |
| `envoy.filters.http.fault` | `envoy.extensions.filters.http.fault.v3.HTTPFault` | Testing |
| `envoy.filters.http.adaptive_concurrency` | `envoy.extensions.filters.http.adaptive_concurrency.v3.AdaptiveConcurrency` | Early |
| `envoy.filters.http.bandwidth_limit` | `envoy.extensions.filters.http.bandwidth_limit.v3.BandwidthLimit` | Per route |
| `envoy.filters.http.bandwidth_share` | `envoy.extensions.filters.http.bandwidth_share.v3.BandwidthShare` | New in 1.39 |
| `envoy.filters.http.body_size_limit` | `envoy.extensions.filters.http.body_size_limit.v3.BodySizeLimit` | New in 1.40, early |
| `envoy.filters.http.filter_chain` | `envoy.extensions.filters.http.filter_chain.v3.FilterChain` | New in 1.39 |
| `envoy.filters.http.cache_v2` | `envoy.extensions.filters.http.cache_v2.v3.CacheV2Config` | Before router |
| `envoy.filters.http.mcp` | `envoy.extensions.filters.http.mcp.v3.Mcp` | Before mcp_router |
| `envoy.filters.http.mcp_router` | `envoy.extensions.filters.http.mcp_router.v3.McpRouter` | MCP gateway |
| `envoy.filters.http.mcp_json_rest_bridge` | see API docs | MCP to REST |

Upstream HTTP filters (cluster `typed_extension_protocol_options` → `http_filters`):
`envoy.filters.http.upstream_rbac` (1.39) checks RBAC against the chosen upstream host.

## Filter Pitfalls

- A filter that changes headers used for routing (Lua, ext_proc, header_mutation) must clear
  the route cache, or the request keeps the route picked before the change.
- `ext_authz` with `failure_mode_allow: true` lets traffic through when the authz service is
  down. Only set it on purpose.
- `wasm` and `golang` filters load code at startup; a bad module path or VM config rejects the
  listener. Golang filters exist only in the contrib image.
- Wasm (1.40): put `capability_restriction_config` on `vm_config`, not on the plugin config.

## HTTP/2 and gRPC notes

- Downstream HTTP/2: HCM `http2_protocol_options` (plus `codec_type: AUTO` or `HTTP2`).
- Upstream HTTP/2: cluster `typed_extension_protocol_options` with
  `envoy.extensions.upstreams.http.v3.HttpProtocolOptions`
  (`explicit_http_config.http2_protocol_options`). Cluster-level `http2_protocol_options`
  is deprecated.
- Browser gRPC: `grpc_web`. `grpc_http1_bridge` is for HTTP/1.1 clients calling gRPC, not gRPC-Web.
- `grpc_json_transcoder` needs `proto_descriptor` (or `proto_descriptor_bin`) and `services`.
