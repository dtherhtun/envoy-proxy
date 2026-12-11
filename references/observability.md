# Observability Quick Reference (v1.40)

## Stats Naming

```
cluster.<name>.upstream_cx_total           total upstream connections
cluster.<name>.upstream_rq_total           total upstream requests
cluster.<name>.upstream_rq_5xx             upstream 5xx
cluster.<name>.upstream_rq_pending_overflow  circuit breaker tripped (pending)
cluster.<name>.upstream_cx_overflow        circuit breaker tripped (connections)
http.<stat_prefix>.downstream_rq_total     HCM requests
http.<stat_prefix>.downstream_rq_2xx/4xx/5xx
listener.<address>.downstream_cx_total     listener connections
server.live / server.state / server.uptime
runtime.deprecated_feature_use             deprecated fields in use
```

Prometheus: scrape admin `GET /stats/prometheus` (behind `allow_paths`). Push sinks:
`envoy.stat_sinks.statsd`, `envoy.stat_sinks.dog_statsd`, `envoy.stat_sinks.metrics_service`
(gRPC), `envoy.stat_sinks.open_telemetry`. v1.40 adds per-cluster/per-listener `stats_matcher`.

## Access Log (JSON)

```yaml
access_log:
  - name: envoy.access_loggers.file
    typed_config:
      "@type": type.googleapis.com/envoy.extensions.access_loggers.file.v3.FileAccessLog
      path: /dev/stdout
      log_format:
        json_format:
          start_time: "%START_TIME%"
          method: "%REQ(:METHOD)%"
          path: "%REQ(X-ENVOY-ORIGINAL-PATH?:PATH)%"
          protocol: "%PROTOCOL%"
          response_code: "%RESPONSE_CODE%"
          response_flags: "%RESPONSE_FLAGS%"
          bytes_received: "%BYTES_RECEIVED%"
          bytes_sent: "%BYTES_SENT%"
          duration: "%DURATION%"
          upstream_host: "%UPSTREAM_HOST%"
          upstream_failure: "%UPSTREAM_TRANSPORT_FAILURE_REASON%"
          listener: "%LISTENER_NAME%"          # v1.40
          request_id: "%REQ(X-REQUEST-ID)%"
```

`format`, `json_format` and `typed_json_format` directly on `FileAccessLog` are deprecated.
Text logs: `log_format.text_format_source.inline_string`.
Since v1.40 integer operators render as JSON integers, which can change downstream parsers.

Useful operators added in 1.39/1.40: `%UPSTREAM_SERVER_NAME%`, `%DOWNSTREAM_TLS_GROUP%`,
`%UPSTREAM_TLS_GROUP%`, `%ROUTE_RESOLUTION_TIME_US%`, `%COMMON_DURATION(DS_HS_BEG:DS_HS_END:ms)%`.

## Tracing (HCM `tracing.provider`)

OpenTelemetry:

```yaml
tracing:
  provider:
    name: envoy.tracers.opentelemetry
    typed_config:
      "@type": type.googleapis.com/envoy.config.trace.v3.OpenTelemetryConfig
      grpc_service:
        envoy_grpc: {cluster_name: otel_collector}
      service_name: ingress-envoy
```

Zipkin:

```yaml
tracing:
  provider:
    name: envoy.tracers.zipkin
    typed_config:
      "@type": type.googleapis.com/envoy.config.trace.v3.ZipkinConfig
      collector_cluster: zipkin
      collector_endpoint: /api/v2/spans
      collector_endpoint_version: HTTP_JSON
```

v1.39: the OTel tracer follows Envoy's sampling (`random_sampling`, `overall_sampling`) even
if an incoming `traceparent` is sampled.

## Triage Signals

1. `upstream_rq_pending_overflow` or `upstream_cx_overflow` rising: circuit breaker limits hit.
2. `upstream_rq_5xx` spike with response flag `UF`/`URX`: upstream or connect failures;
   `NR`: no route; `NC`: no cluster; `UH`: no healthy host.
3. `downstream_cx_destroy_remote_active_rq`: clients aborting mid-request.
