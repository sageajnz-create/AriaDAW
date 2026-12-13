# Releases and signed updates

Aria updates through Tauri's updater plugin against a static `latest.json`
on GitHub Releases:

- Config: `plugins.updater` in `src-tauri/tauri.conf.json` (endpoint
  `releases/latest/download/latest.json`, public key committed).
- The app never checks on its own. Nothing phones home; a check only
  happens when the user asks.

## Turning signing on (one-time)

The plugin is wired but dormant: `bundle.createUpdaterArtifacts` is
`false`, so builds don't need a key yet. To make signed releases:

1. **Generate your own keypair** (the committed public key belongs to a
   throwaway local key — regenerate before the first signed release):

   ```bash
   npx tauri signer generate -w ~/.config/aria/updater.key
   ```

   Keep the private key and its password somewhere safe and backed up.
   Lose either and no future build can sign updates — users would have to
   download manually ever after. The private key never goes in this repo.

2. Put the new public key in `tauri.conf.json` (`plugins.updater.pubkey`).
3. Set `bundle.createUpdaterArtifacts` to `true`.
4. In CI/release builds, provide:
   - `TAURI_SIGNING_PRIVATE_KEY` — the private key (contents or path)
   - `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` — its password

## Cutting a release

1. Bump the version in `package.json`, `src-tauri/Cargo.toml` and
   `src-tauri/tauri.conf.json` (they must agree).
2. Build with signing enabled; each bundle produces a `.sig` file.
3. Publish the bundles, `.sig` files and a `latest.json` (version, notes,
   per-platform URLs + signatures) as a GitHub Release. The updater
   endpoint resolves through `releases/latest`, so mark it Latest.
4. Record in the release notes: the acestep.cpp commit
   (`engine/ENGINE-PIN`) and the model revision (`MODEL_REVISION` in
   `src-tauri/src/models.rs`).

Until step 3 exists, the endpoint simply 404s and an update check reports
that honestly.
