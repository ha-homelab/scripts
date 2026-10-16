# Installation inputs

The front-camera launcher reads its origin from `input_text.base_url`, matching
the shared Home Assistant configuration. Set that helper to the reviewed HTTPS
origin for the installation before using `script.tv_pic`. The script's entity
ID, launcher payload, snapshot path, and cache-busting timestamp are unchanged.

Before updating an existing deployment, keep its working
`scripts/television/open_front_snapshot.yaml` outside Git. The deployment
composition wrapper can select that complete file through its `--overrides`
directory. Inspect the assembled output before deployment; merging this source
change does not update a deployed source pin or restart Home Assistant.

The import contract retains the original script structure and behavior while
using reserved `example.invalid` origins and a synthetic email recipient in
place of installation data. This is a documented privacy exception to the
immutable-baseline policy, not permission to regenerate behavior contracts to
accept unrelated changes. The original import and working snapshot file are
preserved privately. The retired notification recipient is not re-enabled.

Current source cleanup does not remove copies in older commits, pull requests,
or cached GitHub views. Those surfaces require separate review before changing
repository visibility.
