# container-images

Personal container images, built and published to the GitHub Container Registry
as `ghcr.io/osnabrugge/<app>`.

These are images that exist because **upstream doesn't publish one**. Most are
MCP servers that ship as source, an npm package or a Python package only, so
something has to build them before [ToolHive](https://github.com/stacklok/toolhive)
can run them in the cluster.

## Which repo does what

This is one of three related repos. They are deliberately separate:

| repo | purpose |
| ---- | ------- |
| [`home-ops`](https://github.com/osnabrugge/home-ops) | GitOps for the Talos cluster — manifests only, **no image builds** |
| **`container-images`** (this repo) | Personal images with no value to anyone else |
| [`containers`](https://github.com/home-operations/containers) (fork) | Staging area for changes intended as **upstream PRs** to home-operations |

The rule of thumb: if someone else would plausibly want it, it belongs in the
`containers` fork as a PR to upstream. If it only makes sense for this estate,
it belongs here.

## Layout

```
apps/
  <app>/
    Dockerfile      # the build
    metadata.json   # upstream info and, for most apps, published version
```

## Images

| app | upstream | why we build it |
| --- | -------- | --------------- |
| `brocade-icx-mcp` | [vespo92/BrocadeICXMCP](https://github.com/vespo92/BrocadeICXMCP) | TypeScript source only, no image |
| `onshape-mcp` | [hedless/onshape-mcp](https://github.com/hedless/onshape-mcp) | Python package only, no image |
| `opnsense-mcp` | [@richard-stovall/opnsense-mcp-server](https://www.npmjs.com/package/@richard-stovall/opnsense-mcp-server) | npm package only, no image |
| `printer-mcp` | [mcp-3d-printer-server](https://www.npmjs.com/package/mcp-3d-printer-server) | npm package only, no image |
| `spoolman-mcp` | [Disane87/spoolman-mcp](https://github.com/Disane87/spoolman-mcp) | TypeScript source only, no image |
| `talos-mcp` | [eleboucher/talos-mcp](https://github.com/eleboucher/talos-mcp) | Canonical source is a private Forgejo; upstream's prebuilt image is on a personal registry |

## Other build artifacts

| artifact | upstream | why we build it |
| -------- | -------- | --------------- |
| NetBox Diode image | [Reusable definition in the containers fork](https://github.com/osnabrugge/containers/tree/main/apps/netbox-diode) | Publish the pinned plugin-enabled NetBox variant through this repository's GHCR credentials; the recipe and tests remain in the reusable-image fork |
| PrintStash API | [Reusable definition in the containers fork](https://github.com/osnabrugge/containers/tree/main/apps/printstash-api) | Publish a tested API tag only after its matching frontend exists; the recipe and native capture tests remain in the reusable-image fork |
| SMFC temperature fallback | [Reusable definition in the containers fork](https://github.com/osnabrugge/containers/tree/main/apps/smfc) | Publish the pinned controller with a fresh SMART alternative for HWMON I/O errors; native error handling and emergency fan protection remain unchanged |
| PrintStash browser extension | [xiao-villamor/PrintStash](https://github.com/xiao-villamor/PrintStash/tree/main/browser-extension) | Version-matched archives for manual installs, including an explicit downstream revision when needed |

The NetBox Diode workflow has one tag-and-digest-pinned `NETBOX_IMAGE`, tracked
by Renovate. It passes that base to the immutable reusable recipe, derives the
published tag from it, runs the native container tests and rejects changes to
packages already supplied by the upstream base. A reviewed base update triggers
the build on merge; a failed compatibility check cannot publish a new image.
Plugin changes still require a reviewed recipe/lock update and checkout-pin bump.
The consumer in `home-ops` groups the chart and custom-image updates and checks
their application versions before accepting the upgrade.

The PrintStash workflow checks the merged recipe hourly. It skips an already
published recipe, verifies both upstream image references, and pushes the same
image it tests locally. No image is published if the frontend is missing or
the capture tests fail. The deployment and browser extension both read the
published API version from `home-ops`, not the latest upstream release.

`.github/workflows/printstash-extension.yaml` reads the PrintStash tag that
`home-ops` deploys, builds the extension at that same tag and publishes the
Chrome, Edge and Firefox zips as the `printstash-extension-<version>` release.
Before building, it sets the extension package version to that upstream version
using `pnpm version`; generated manifests, archive names and source metadata
must all match before publication.
It recognizes downstream API image revisions and targets the API version, which
the extension connects to directly. A differing frontend version produces a
warning without blocking the extension build; application compatibility remains
a separate deployment check. It runs every six hours, and scheduled runs and
pushes skip versions already published. A manual workflow
dispatch rebuilds the selected version and uploads to its existing release
without moving the tag; only matching asset names are replaced. Back up obsolete
assets and remove them only after verifying the corrected release downloads.
Server v0.15.1 still uses `printstash-extension-v0.15.1-homeops.1`, with a
five-minute file-upload deadline and unchanged ten-second metadata deadlines.
Builds include the AGPL license and modified-source archive.

## How builds work

`.github/workflows/build.yaml` detects which `apps/<app>/` directories changed in
a push and builds only those. `workflow_dispatch` can target a single app, or
rebuild everything.

Each image is tagged twice:

- `ghcr.io/osnabrugge/<app>:<version>` — from `metadata.json`, except for
  `printer-mcp`, which uses `PRINTER_MCP_VERSION` from its Dockerfile
- `ghcr.io/osnabrugge/<app>:latest`

For most apps, **bumping `metadata.json` is what cuts a release**. Renovate
updates the pinned upstream ref inside the Dockerfile; choosing a new version
number remains a human decision. For `printer-mcp`, Renovate updates the exact
npm version in the Dockerfile, and the workflow uses that version both for the
build argument and the published tag.

## Adding an app

1. `mkdir -p apps/<app>` with a `Dockerfile` and a `metadata.json`
2. Pin the upstream ref with a build `ARG` and annotate it with a
   `# renovate:` comment so Renovate can track it
3. Add a row to the table above
4. Push — CI picks it up from the changed path

## Conventions

- **Pin upstream by commit SHA or exact version**, never a moving branch or tag.
  A `# renovate:` comment above each `ARG` keeps it updated deliberately rather
  than silently.
- **Run as non-root.** Prefer distroless or `-slim` runtime stages.
- **Multi-stage**: build toolchains must not reach the runtime image.
- **Comment the *why*.** Several of these Dockerfiles encode a hard-won
  workaround (see `onshape-mcp`'s MCP SDK pin). Those comments are the reason
  the image works; don't strip them.

## Related

- Cluster manifests that consume these images: [`home-ops`](https://github.com/osnabrugge/home-ops)
  under `kubernetes/apps/toolhive/mcp-servers/`
