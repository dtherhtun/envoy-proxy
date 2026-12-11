# Envoy Proxy Skill (v1.40)

AI-engineering skill for Envoy proxy v1.40 (checked against v1.40.2): validate configs, audit production readiness, and query reference docs — token-efficient and model-friendly.

## Install / Use

**A. As an AI skill (e.g. Hermes, OpenCode, Claude Code)**

Clone the repo and copy or symlink it into your skills path as `envoy-proxy`:

```bash
git clone https://github.com/dtherhtun/envoy-ai-skills.git
cp -r envoy-ai-skills /path/to/skills/envoy-proxy
# or
ln -s "$PWD/envoy-ai-skills" /path/to/skills/envoy-proxy
```

The skill is driven by `SKILL.md`. Reference files under `references/` are loaded on demand, keeping token cost low. Scripts under `scripts/` are executable validators/auditors — run them directly or let the model invoke them.

**B. Validator / Auditor CLI (standalone)**

```bash
python3 scripts/envoy-config-validator.py --path assets/config-good.yaml
python3 scripts/envoy-auditor.py         --path assets/config-bad.yaml
```

Requires `PyYAML 6+`:

```bash
# uv
uv tool install pyyaml

# or pip (install into same venv as your agent)
python3 -m pip install pyyaml
```

## Quick Start

```bash
# Structural check — must-pass gate before deployment
python3 scripts/envoy-config-validator.py --path envoy.yaml

# Production readiness audit — lint for security/resilience gaps
python3 scripts/envoy-auditor.py --path envoy.yaml

# Exit codes: 0 = pass, 1 = fail, 2 = parse error. Human-readable report to stdout.
# These are fast linters. For a definitive answer run: envoy --mode validate -c envoy.yaml
```

## What It Checks

**Validator (structural)**

- `node` present when xDS is used, `admin` present
- No `typeConfig` / legacy `config`; every filter has `typed_config` with `@type`
  (name-only lookup was removed in v1.39)
- No v2 or invented short type URLs
- HCM has `stat_prefix`, routes, and `http_filters` ending with the router type URL
- Clusters have a valid type and `load_assignment` with `cluster_name`
- Admin bound to `127.0.0.1`, or limited by `allow_paths`

**Auditor (readiness)**

- Security: admin exposure, TLS minimum version (incl. per-certificate `tls_params`),
  plaintext on TLS ports, upstream cert validation
- Resilience: `connect_timeout`, `circuit_breakers`, `health_checks`, `outlier_detection`
- Operations: `access_log` present, deprecated fields (`typed_json_format`,
  cluster `http2_protocol_options`, `enforce_rsa_key_usage`)

Checks are tiered: `CRITICAL` / `HIGH` / `MEDIUM` / `LOW`.

## File Layout

```
envoy-ai-skills/   (install as envoy-proxy)
├── SKILL.md                   # Skill entry point, triggers, tags
├── references/
│   ├── validation-checks.md   # Structural validation rules
│   ├── audit-checks.md        # Security / resilience / observability checklist
│   ├── filter-catalog.md      # Listener, network, HTTP filters with type URLs (v1.40)
│   ├── observability.md       # Stats naming, access log, tracing
│   ├── config-patterns.md     # Canonical static/bootstrap YAML
│   └── version-policy.md      # 1.39/1.40 breaking changes, deprecations, new features
├── scripts/
│   ├── envoy-config-validator.py
│   └── envoy-auditor.py
└── assets/
    ├── config-good.yaml       # PASS-through fixture
    └── config-bad.yaml        # Triggers all documented pitfalls
```

## Repo

`github.com/dtherhtun/envoy-ai-skills`

Target Envoy version: `v1.40.x` (checked against `v1.40.2`)
