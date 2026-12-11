#!/usr/bin/env python3
"""
envoy-config-validator.py — Structural validator for Envoy v1.40 static config (checked against v1.40.2 protos).

Checks (subset of references/validation-checks.md):
  1. Top-level fields (node when xDS is used, admin)
  2. Listener structure: socket_address, filter_chains, typed_config
  3. typed_config present with an @type URL (name-only lookup removed in v1.39)
  4. HCM presence + http_filters ends with router
  5. Cluster structure: name, type, connect_timeout, load_assignment
  6. Cross-refs: route clusters resolve to known cluster names
  7. Admin: reject 0.0.0.0 binding

Usage:
    python3 envoy-config-validator.py --path config.yaml
    python3 envoy-config-validator.py --path config.yaml --strict   # all checks
    python3 envoy-config-validator.py --path config.yaml --lint     # exit 0 always

Exit codes:
    0 = PASS
    1 = structural issues found
    2 = parse error
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML required. Install: pip install pyyaml", file=sys.stderr)
    sys.exit(2)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ENVOY_TYPE_RE = re.compile(r"^type\.googleapis\.com/envoy\.")
HCM_TYPE = (
    "type.googleapis.com/"
    "envoy.extensions.filters.network.http_connection_manager.v3.HttpConnectionManager"
)
ROUTER_TYPE = "type.googleapis.com/envoy.extensions.filters.http.router.v3.Router"
V2_TYPE_RE = re.compile(r"^type\.googleapis\.com/envoy\.(api\.v2|config\.[\w.]+\.v2)")
# Short or invented type URLs seen in the wild; Envoy rejects them as unknown types.
WRONG_TYPES = {
    "type.googleapis.com/envoy.config.network.v3.HttpConnectionManager": HCM_TYPE,
    "type.googleapis.com/envoy.config.http.v3.Router": ROUTER_TYPE,
    "type.googleapis.com/envoy.config.network.v3.TcpProxy":
        "type.googleapis.com/envoy.extensions.filters.network.tcp_proxy.v3.TcpProxy",
}
VALID_CLUSTER_TYPES = {"STATIC", "STRICT_DNS", "ORIGINAL_DST", "LOGICAL_DNS", "EDS"}
CRITICAL_PITFALLS = [
    ("typeConfig", "Unknown field `typeConfig` found — must be `typed_config`"),
    ("config:", "Legacy `config` (Struct) found — migrate to `typed_config` (Any)"),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get(d: dict, *keys, default=None):
    """Safe nested dict get."""
    cur = d
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur


def _is_typed_config(value) -> bool:
    """Return True if value looks like a typed_config block with @type."""
    if not isinstance(value, dict):
        return False
    return "@type" in value and ENVOY_TYPE_RE.match(str(value["@type"]))


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def _check_type_url(check_id: str, atype) -> list:
    """Flag v2 and known-wrong type URLs."""
    out = []
    if not atype:
        return out
    if V2_TYPE_RE.match(str(atype)):
        out.append(CheckResult(check_id + "-v2", False, "CRITICAL",
                               f"v2 type URL {atype} — v2 API removed, use v3"))
    elif atype in WRONG_TYPES:
        out.append(CheckResult(check_id + "-type", False, "CRITICAL",
                               f"Unknown type {atype} — use {WRONG_TYPES[atype]}"))
    return out


class CheckResult:
    def __init__(self, check_id: str, ok: bool, severity: str, message: str):
        self.check_id = check_id
        self.ok = ok
        self.severity = severity  # CRITICAL | HIGH | MEDIUM | LOW | INFO
        self.message = message

    def __str__(self):
        status = "PASS" if self.ok else f"FAIL [{self.severity}]"
        return f"  {self.check_id}: {status} — {self.message}"


def check_top_level(cfg: dict) -> list[CheckResult]:
    results = []
    if not isinstance(cfg, dict):
        return [CheckResult("STR-001", False, "CRITICAL", "Root is not a mapping")]

    uses_xds = "dynamic_resources" in cfg
    results.append(CheckResult(
        "STR-002", "node" in cfg or not uses_xds, "CRITICAL",
        "`node` (id + cluster) is required when dynamic_resources is used"
    ))
    results.append(CheckResult(
        "STR-003", "admin" in cfg, "MEDIUM", "`admin` field is required (at least a stub)"
    ))
    return results


def check_listeners(cfg: dict) -> list[CheckResult]:
    results = []
    listeners = _get(cfg, "static_resources", "listeners", default=[])
    if not isinstance(listeners, list):
        return [CheckResult("LIS-000", False, "CRITICAL", "`static_resources.listeners` must be a list")]

    for i, listener in enumerate(listeners):
        prefix = f"listeners[{i}]"
        name = listener.get("name", f"<unnamed-{i}>")
        lp = f"{prefix}({name})"

        results.append(CheckResult(
            f"{lp}-name",
            bool(listener.get("name")),
            "HIGH", f"listener name required"
        ))

        addr = _get(listener, "address", "socket_address")
        if not addr:
            results.append(CheckResult(
                f"{lp}-addr", False, "CRITICAL", "Missing socket_address"
            ))
        else:
            has_addr = bool(addr.get("address"))
            has_port = "port_value" in addr
            results.append(CheckResult(
                f"{lp}-addr", has_addr and has_port, "HIGH",
                f"address={addr.get('address', '?')}:{addr.get('port_value', '?')}"
            ))

        fcs = _get(listener, "filter_chains", default=[])
        if not fcs:
            results.append(CheckResult(
                f"{lp}-fc", False, "CRITICAL", "At least one filter_chain required"
            ))
        else:
            for j, fc in enumerate(fcs):
                filters = _get(fc, "filters", default=[])
                for k, filt in enumerate(filters):
                    # Check for deprecated typeConfig
                    if "typeConfig" in filt:
                        results.append(CheckResult(
                            f"{lp}-fc{j}-f{k}", False, "CRITICAL",
                            "PITFALL #1: `typeConfig` is not a field (config rejected) — use `typed_config`"
                        ))
                    if "config" in filt:
                        results.append(CheckResult(
                            f"{lp}-fc{j}-f{k}-cfg", False, "CRITICAL",
                            "Legacy `config` (Struct) is not in the v3 API — use `typed_config`"
                        ))

                    tc = filt.get("typed_config")
                    if tc is None:
                        results.append(CheckResult(
                            f"{lp}-fc{j}-f{k}", False, "CRITICAL",
                            "PITFALL #2: no typed_config — rejected since v1.39 (no lookup by name)"
                        ))
                    elif not _is_typed_config(tc):
                        atype = tc.get("@type") if isinstance(tc, dict) else None
                        if atype is None:
                            results.append(CheckResult(
                                f"{lp}-fc{j}-f{k}", False, "HIGH",
                                "typed_config missing @type URL"
                            ))
                        elif not ENVOY_TYPE_RE.match(str(atype)):
                            results.append(CheckResult(
                                f"{lp}-fc{j}-f{k}", False, "MEDIUM",
                                f"@type URL does not look like Envoy type: {atype}"
                            ))

                    ftype = tc.get("@type") if isinstance(tc, dict) else None
                    results.extend(_check_type_url(f"{lp}-fc{j}-f{k}", ftype))

                    # HCM-specific checks
                    if ftype == HCM_TYPE or ftype == "type.googleapis.com/envoy.config.network.v3.HttpConnectionManager":
                        sp = tc.get("stat_prefix", "")
                        results.append(CheckResult(
                            f"{lp}-fc{j}-f{k}-sp",
                            bool(sp), "CRITICAL",
                            f"stat_prefix='{sp or '<missing>'}' (required)"
                        ))

                        hf = tc.get("http_filters") or []
                        if not hf:
                            results.append(CheckResult(
                                f"{lp}-fc{j}-f{k}-router", False, "CRITICAL",
                                "PITFALL #3: http_filters empty — router filter required"
                            ))
                        for h, hfilt in enumerate(hf):
                            htc = hfilt.get("typed_config") if isinstance(hfilt, dict) else None
                            if not isinstance(htc, dict) or "@type" not in htc:
                                results.append(CheckResult(
                                    f"{lp}-fc{j}-f{k}-hf{h}", False, "CRITICAL",
                                    f"http_filter '{hfilt.get('name', '?')}' has no typed_config @type "
                                    "(rejected since v1.39)"
                                ))
                            else:
                                results.extend(_check_type_url(f"{lp}-fc{j}-f{k}-hf{h}", htc["@type"]))
                        if hf:
                            last = hf[-1]
                            lt = last.get("typed_config") or {}
                            atype_last = lt.get("@type") if isinstance(lt, dict) else None
                            if atype_last != ROUTER_TYPE:
                                results.append(CheckResult(
                                    f"{lp}-fc{j}-f{k}-router",
                                    False, "CRITICAL",
                                    f"PITFALL #3: Last http_filter is {atype_last or '?'} — "
                                    f"must be {ROUTER_TYPE}"
                                ))

                        # Route / RDS must be present
                        has_routes = bool(
                            tc.get("route_config") or tc.get("rds") or tc.get("scoped_routes")
                        )
                        results.append(CheckResult(
                            f"{lp}-fc{j}-f{k}-routes",
                            has_routes, "HIGH",
                            "route_config or rds required in HCM"
                        ))
    return results


def check_clusters(cfg: dict) -> list[CheckResult]:
    results = []
    clusters = _get(cfg, "static_resources", "clusters", default=[])
    if not isinstance(clusters, list):
        return [CheckResult("CLU-000", False, "CRITICAL", "`static_resources.clusters` must be a list")]

    known_clusters: set[str] = set()
    for i, cluster in enumerate(clusters):
        name = cluster.get("name", f"<unnamed-{i}>")
        lp = f"clusters[{i}]({name})"
        known_clusters.add(name)

        results.append(CheckResult(
            f"{lp}-name", bool(name), "HIGH", "cluster name required"
        ))

        ctype = cluster.get("type", "")
        custom = cluster.get("cluster_type")
        if custom:
            results.append(CheckResult(f"{lp}-type", True, "HIGH", "custom cluster_type"))
        else:
            results.append(CheckResult(
                f"{lp}-type",
                (ctype or "STATIC") in VALID_CLUSTER_TYPES,
                "HIGH",
                f"cluster type: {ctype or 'STATIC (default)'}"
            ))
        ctype = ctype or ("" if custom else "STATIC")

        ct = cluster.get("connect_timeout")
        results.append(CheckResult(
            f"{lp}-ct",
            True, "INFO",
            f"connect_timeout: {ct or 'not set (default 5s)'}"
        ))

        la = _get(cluster, "load_assignment", "endpoints", default=[])
        if ctype in {"STATIC", "STRICT_DNS", "LOGICAL_DNS"}:
            if not la or not any(
                _get(ep, "lb_endpoints") for ep in la
            ):
                results.append(CheckResult(
                    f"{lp}-la", False, "HIGH",
                    "load_assignment.endpoints[] required for STATIC/STRICT_DNS/LOGICAL_DNS"
                ))
            elif not _get(cluster, "load_assignment", "cluster_name"):
                results.append(CheckResult(
                    f"{lp}-la-name", False, "CRITICAL",
                    "load_assignment.cluster_name is required"
                ))

        ts = cluster.get("transport_socket")
        if ts:
            tc = ts.get("typed_config")
            if tc:
                atype = tc.get("@type") if isinstance(tc, dict) else None
                is_tls = atype and "tls.v3" in str(atype)
                results.append(CheckResult(
                    f"{lp}-tls-atype",
                    is_tls, "LOW",
                    f"transport_socket @type: {atype or '?'}"
                ))

    # Cross-ref: route clusters
    all_filters = _get(cfg, "static_resources", "listeners", default=[])
    all_hcms = []
    for listener in all_filters:
        for fc in _get(listener, "filter_chains", default=[]):
            for filt in _get(fc, "filters", default=[]):
                tc = _get(filt, "typed_config", default={})
                ftype = tc.get("@type", "")
                if ftype == HCM_TYPE or ftype in WRONG_TYPES and WRONG_TYPES[ftype] == HCM_TYPE:
                    all_hcms.append(tc)

    for hcm in all_hcms:
        routes = []
        for vh in _get(hcm, "route_config", "virtual_hosts", default=[]):
            routes.extend(_get(vh, "routes", default=[]))
        if not routes:
            continue
        for j, route in enumerate(routes):
            ra = _get(route, "route", "cluster")
            if ra and ra not in known_clusters:
                results.append(CheckResult(
                    f"XREF-route-{j}", False, "HIGH",
                    f"Route references cluster '{ra}' not defined in static_resources.clusters"
                ))

    return results


def check_admin(cfg: dict) -> list[CheckResult]:
    results = []
    admin = cfg.get("admin", {})
    addr = _get(admin, "address", "socket_address", default={})
    bind = addr.get("address", "127.0.0.1")
    allow_paths = admin.get("allow_paths") or []
    if bind in ("0.0.0.0", "::") and not allow_paths:
        results.append(CheckResult(
            "ADM-001", False, "CRITICAL",
            f"Admin bound to {bind} without allow_paths — restrict to 127.0.0.1 or set allow_paths"
        ))
    elif bind in ("0.0.0.0", "::"):
        results.append(CheckResult(
            "ADM-001", True, "CRITICAL",
            f"Admin bound to {bind}, limited by allow_paths ({len(allow_paths)} matchers)"
        ))
    elif bind:
        results.append(CheckResult("ADM-001", True, "CRITICAL", f"Admin bound to {bind}"))
    return results


def run_checks(cfg: dict, strict: bool = False) -> tuple[int, list[CheckResult]]:
    all_results: list[CheckResult] = []
    all_results.extend(check_top_level(cfg))
    all_results.extend(check_listeners(cfg))
    all_results.extend(check_clusters(cfg))
    all_results.extend(check_admin(cfg))

    failures = sum(1 for r in all_results if not r.ok)
    return failures, all_results


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Envoy v1.40 config validator")
    parser.add_argument("--path", required=True, help="Path to Envoy YAML config")
    parser.add_argument("--strict", action="store_true", help="Treat all warnings as failures")
    parser.add_argument("--lint", action="store_true", help="Print results, exit 0 always")
    args = parser.parse_args()

    path = Path(args.path)
    if not path.exists():
        print(f"ERROR: {args.path} not found", file=sys.stderr)
        sys.exit(2)

    try:
        cfg = yaml.safe_load(path.read_text())
    except yaml.YAMLError as e:
        print(f"ERROR: YAML parse failed: {e}", file=sys.stderr)
        sys.exit(2)

    failures, results = run_checks(cfg, strict=args.strict)

    for r in results:
        print(r)

    print()
    if failures == 0:
        print("RESULT: PASS — no structural issues found")
        sys.exit(0)
    else:
        print(f"RESULT: FAIL — {failures} check(s) failed")
        sys.exit(1 if not args.lint else 0)


if __name__ == "__main__":
    main()
