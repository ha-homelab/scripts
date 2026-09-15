# Home Assistant scripts

Reviewed, versioned YAML scripts for the `ha-homelab` Home Assistant installation. The initial migration preserves the 54 scripts loaded from `/config/scripts` on Home Assistant 2026.9.1.

Every script has an English display name, a description, an icon, an explicit execution mode, and its original object key. Six scripts expose their existing parameters as documented UI fields. Templates, service payloads, action order, delays, targets, and execution behavior are checked against the source baseline.

## Layout

- `config/`: deployable YAML, grouped by purpose. Each file defines one script.
- `contracts/script-registry.json`: stable entity identifiers, file locations, and display metadata.
- `contracts/source-baseline.json`: credential-reviewed source configuration used for semantic comparison.
- [Script catalog](docs/catalog.md): purpose, parameters, source file, and review findings for every script.
- [Operations guide](docs/operations.md): validation, integration, deployment, and rollback boundaries.
- [Source audit](docs/source-audit.json): service availability at the source snapshot, without credentials.

Only `config/` is copied to `/config/scripts`. Keep repository tools, contracts, and documentation outside the Home Assistant include directory.

## Use with Home Assistant

The parent configuration repository owns deployment and includes the deployed folder:

```yaml
script manual: !include_dir_merge_named scripts
```

Keep any existing UI-managed `script: !include scripts.yaml` and package scripts alongside this include. The folder's 54 scripts are only part of the live script inventory. Avoid defining any of their object keys a second time in another source.

`script.backdoormotion`, `script.kk`, and all other existing identifiers remain unchanged. Friendly aliases describe actual behavior; they do not rename script calls. Do not add automation-style `id` or unsupported `unique_id` options to these script definitions. Home Assistant uses each script's mapping key as its identifier. See the official [script configuration](https://www.home-assistant.io/integrations/script/) and [directory includes](https://www.home-assistant.io/docs/configuration/splitting_configuration/) documentation.

## Validate locally

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python tools/validate.py
.venv/bin/python -m unittest discover -s tests -v
```

CI runs the same checks with read-only repository permissions. It rejects duplicate YAML keys, duplicate script IDs across files, ignored `.yml` files, missing metadata, unsupported script options, identifier drift, executable changes, and common credential patterns. Tests verify the guards catch real migration mistakes.

This validator establishes repository and behavior-contract consistency. It does not run scripts or prove device, provider, custom integration, or complete Home Assistant configuration behavior. The parent configuration must pass Home Assistant's own check before deployment.

## Change policy

For a metadata cleanup, keep the executable baseline unchanged. A behavior change needs a focused review covering the actual caller, action target, expected before/after result, failure behavior, and rollback. Update the baseline only as part of that reviewed behavior change; never regenerate it merely to make CI pass.

This is a private operational repository. Credentials belong in the deployment's `secrets.yaml` or existing secret store and are referenced with `!secret`. No live credentials were required for this import, and source scripts and comments were checked against the local secret inventory before committing.
