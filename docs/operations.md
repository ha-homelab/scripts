# Operations and migration notes

## Deployment contract

The `home-assistant` repository pins this repository's reviewed commit as a dependency and assembles `config/` into the existing `/config/scripts` path. Deploy the full tree as one reviewed unit. Preserve the separate UI-managed scripts and package scripts.

Before deployment:

1. Validate this repository and inspect the commit difference.
2. Compare the running configuration with the backup used for the migration, so a newer local edit is not overwritten.
3. Back up the live scripts folder and retain the previous pinned commit.
4. Assemble the parent configuration and run Home Assistant's complete configuration check with its real integrations and secret references.
5. Inspect running scripts before reloading; a reload can interrupt active sequences and delays. A stopped reset or power sequence can leave devices in an intermediate state.
6. Reload scripts only when the runtime check and deployment plan permit it. Verify the 54 existing entity IDs remain present and inspect logs.

Do not run all scripts as a smoke test: some shut down hosts, change television settings, reset a bulb, or switch household circuits. Validate a requested device action with its owner and a specific expected outcome.

Rollback restores the prior folder and dependency commit, repeats the configuration check, and reloads at a safe point. The registry makes identifier comparison explicit.

## Source behavior requiring a focused follow-up

These findings describe the captured configuration; they do not claim the devices were exercised.

- `backdoormotion`, `frontmotion`, and `garagemotion` send desktop notifications before their time conditions. Moving those conditions to the top would suppress notifications that currently run at all hours.
- The source service snapshot lacked `notify.chrome`, `notify.mobile_app_als_iphone2`, `notify.pushbullet`, and `notify.living_room_tv` for the scripts listed in `source-audit.json`. Determine each actual replacement target and inspect callers before changing them. A missing service can stop the remaining sequence; do not hide this with blanket `continue_on_error`.
- `notify_mqtt` directly inserts message text into JSON. Quotes or line breaks may produce invalid JSON. Fixing serialization requires verifying what the subscribers consume; its retained MQTT flag is part of that contract.
- `play_kodi_channel` reads `state_attr('input_select.kodi_channel_selector', 'state')`; entity state normally needs `states(...)`. Its sensor JSON format and channel matching need live inspection before changing the template.
- `your_kodi_script` includes an apparent YAML comment inside a folded template scalar. That text is part of `media_content_id`. Confirm the caller's value and the Kodi request result before removing it.
- `tv_pic` and `tv_pic2` retain the existing `h2` snapshot hostname while the source installation runs on `h7`. Verify the URL before substituting a host.
- `kk` intentionally preserves the crossed `pla`/`sta` selector mapping. Inspect the shell command implementation before renaming or swapping its data.
- `tv_random_channel2` keeps its original exclusive range limits: the first digit is always `1`, the second is `0..3`, and the last two are `0..8`.
- `resetcreebulb` ends with power on after six on and five off commands. `turn_off_living_room` affects several rooms and invokes a host shutdown. Both now have accurate display names and descriptions.

## Metadata and naming decisions

Display names identify the actual destination and result. Historical object keys remain stable to preserve dashboards, automations, templates, and external callers. Examples include the old `playplexplaylist` key now described as Amazon Music album playback, and `cast_porch_to_chromecast` now described as the garage-camera stream.

UI fields document only variables already referenced by actions: `message`, `energy_saving`, and `channelid`. Their selectors do not provide new runtime defaults or add validation behavior. The TV value remains free text because supported values depend on firmware.

All existing implicit single-run modes are written explicitly as `mode: single`. No concurrency, error handling, delay, template, provider-facing text, notification contents, or device identifier is changed by this metadata migration.
