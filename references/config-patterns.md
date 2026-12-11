# Config Patterns (v1.40)

## Minimal Static Bootstrap

```yaml
node:
  id: proxy-node-1
  cluster: ingress-cluster
admin:
  address:
    socket_address: {address: 127.0.0.1, port_value: 9901}
  allow_paths:            # v1.37+, flat list of StringMatcher
    - exact: /ready
    - prefix: /stats
static_resources:
  listeners:
    - name: ingress
      address:
        socket_address: {address: 0.0.0.0, port_value: 8080}
      filter_chains:
        - filters:
            - name: envoy.filters.network.http_connection_manager
              typed_config:
                "@type": type.googleapis.com/envoy.extensions.filters.network.http_connection_manager.v3.HttpConnectionManager
                stat_prefix: ingress_http
                route_config:
                  name: local_route
                  virtual_hosts:
                    - name: backend
                      domains: ["*"]
                      routes:
                        - match: {prefix: "/"}
                          route: {cluster: backend_api, timeout: 15s}
                http_filters:
                  - name: envoy.filters.http.router
                    typed_config:
                      "@type": type.googleapis.com/envoy.extensions.filters.http.router.v3.Router
  clusters:
    - name: backend_api
      connect_timeout: 2s
      type: STRICT_DNS
      lb_policy: ROUND_ROBIN
      load_assignment:
        cluster_name: backend_api          # required
        endpoints:
          - lb_endpoints:
              - endpoint:
                  address:
                    socket_address: {address: backend.example.com, port_value: 8080}
```

## Dynamic Resources (ADS over gRPC)

```yaml
dynamic_resources:
  ads_config:
    api_type: GRPC
    transport_api_version: V3
    grpc_services:
      - envoy_grpc: {cluster_name: xds_cluster}
  cds_config: {ads: {}, resource_api_version: V3}
  lds_config: {ads: {}, resource_api_version: V3}
static_resources:
  clusters:
    - name: xds_cluster              # management server must be static
      type: STRICT_DNS
      connect_timeout: 1s
      typed_extension_protocol_options:
        envoy.extensions.upstreams.http.v3.HttpProtocolOptions:
          "@type": type.googleapis.com/envoy.extensions.upstreams.http.v3.HttpProtocolOptions
          explicit_http_config:
            http2_protocol_options: {}   # gRPC needs HTTP/2
      load_assignment:
        cluster_name: xds_cluster
        endpoints:
          - lb_endpoints:
              - endpoint:
                  address:
                    socket_address: {address: xds.example.com, port_value: 18000}
```

## Downstream TLS (listener)

```yaml
filter_chains:
  - transport_socket:
      name: envoy.transport_sockets.tls
      typed_config:
        "@type": type.googleapis.com/envoy.extensions.transport_sockets.tls.v3.DownstreamTlsContext
        common_tls_context:
          tls_params:
            tls_minimum_protocol_version: TLSv1_2   # default is already TLSv1_2
          tls_certificates:
            - certificate_chain: {filename: /certs/server.crt}
              private_key: {filename: /certs/server.key}
    filters: [...]
```

Put `envoy.filters.listener.tls_inspector` in `listener_filters` when chains match on
`server_names` or ALPN.

## mTLS Upstream

```yaml
transport_socket:
  name: envoy.transport_sockets.tls
  typed_config:
    "@type": type.googleapis.com/envoy.extensions.transport_sockets.tls.v3.UpstreamTlsContext
    sni: api.internal.example.com
    common_tls_context:
      tls_certificates:
        - certificate_chain: {filename: /certs/client.crt}
          private_key: {filename: /certs/client.key}
      validation_context:
        trusted_ca: {filename: /certs/ca.crt}
        match_typed_subject_alt_names:
          - san_type: DNS
            matcher: {suffix: ".internal.example.com"}
```

With SDS, replace `tls_certificates` with `tls_certificate_sds_secret_configs` and
`validation_context` with `validation_context_sds_secret_config`.

## Circuit Breakers

```yaml
circuit_breakers:
  thresholds:
    - priority: DEFAULT
      max_connections: 1024
      max_pending_requests: 1024
      max_requests: 1024
      max_retries: 3
  per_host_thresholds:
    - priority: DEFAULT
      max_connections: 256
```

Request rate limits are filters (`local_ratelimit`, `ratelimit`), not circuit breakers.

## Retry Policy (route or virtual host)

```yaml
route:
  cluster: backend_api
  retry_policy:
    retry_on: "5xx,connect-failure,refused-stream,reset"
    num_retries: 2
    per_try_timeout: 2s
```

## Health Check (active) + Outlier Detection (passive)

```yaml
health_checks:
  - timeout: 2s
    interval: 5s
    unhealthy_threshold: 2
    healthy_threshold: 2
    http_health_check:
      path: /healthz
      expected_statuses:          # Int64Range, end is exclusive
        - start: 200
          end: 300
outlier_detection:
  consecutive_5xx: 5
  interval: 2s
  base_ejection_time: 30s
  max_ejection_percent: 50
```

Since v1.40 a cluster may list several health checks; a host is healthy only if all pass.
