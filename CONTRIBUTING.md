# Contributing to Imou Home Assistant

Thank you for contributing to the Imou Life HACS integration. This guide explains how to set up your environment, run checks locally, and open a pull request.

## Prerequisites

- Python 3.13 or newer (required by the minimum supported Home Assistant)
- [git](https://git-scm.com/)
- [uv](https://github.com/astral-sh/uv) (installed automatically by `script/setup` if missing)

## Git workflow

This repo is maintained by one person. Keep the branch graph simple.

| Branch | Role |
|--------|------|
| `dev` | **Only development branch.** All features, fixes, and docs land here. |
| `main` | Released / HACS. Update only when shipping a version (`dev` → `main`). |

**Do not** create `feat/…`, `fix/…`, `chore/…`, or other topic branches on `Imou-OpenPlatform/Imou-Home-Assistant`. Maintainers and agents commit on `dev`.

## Getting started

1. Fork this repository on GitHub (external contributors) or clone it (maintainers).
2. Base your work on `dev`:

   ```bash
   git checkout dev
   git pull origin dev
   ```

   External contributors: create a short-lived branch **on the fork** from `dev`, then open a PR **into `dev`**. Do not open PRs against `main` unless you are merging a release.

3. Install development dependencies:

   ```bash
   script/setup
   ```

## Development workflow

1. Make your changes under `custom_components/imou_life/` and/or `tests/`.
2. Format and lint:

   ```bash
   script/lint
   ```

3. Run tests:

   ```bash
   script/test
   ```

4. Optional: run the same checks CI uses without modifying files:

   ```bash
   script/lint-check
   ```

Pre-commit hooks run automatically on `git commit` after `script/setup`.

### Branches (forks only)

External contributors may use a short-lived branch **on their fork** (`fix/…`, `feat/…`, `chore/…`). That branch is deleted after the PR merges into `dev`. Do not push topic branches to the canonical repository.

## Translations

User-visible strings live in `custom_components/imou_life/strings.json` (English source) and `custom_components/imou_life/translations/<code>.json`. Home Assistant loads the file that matches **Settings → System → General → language** (`de`, not `de-DE`). Config flow, entity names, exceptions, alarm notifications, and decrypt-library status are all in that one file.

To add a language:

1. Copy `translations/en.json` to `translations/<code>.json` using the [Home Assistant language code](https://developers.home-assistant.io/docs/internationalization/core/).
2. Translate every string value. Do not change keys or `{placeholder}` names. Do not use `[%key:common::…]` (custom integrations display that markup literally).
3. Translate the whole file in one PR. CI fails if any key or placeholder is missing.

When you change English copy, update `strings.json`, `translations/en.json`, and every other file in `translations/` in the same PR.

## Code standards

- Python code is formatted and linted with [Ruff](https://docs.astral.sh/ruff/).
- Follow [Home Assistant integration patterns](https://developers.home-assistant.io/docs/creating_component_index/) where applicable.
- Preserve backward compatibility:
  - `domain` must remain `imou_life`
  - Do not change existing entity `unique_id` or device key rules without an explicit migration plan
- Keep `pyimouapi2` version in `manifest.json` aligned with `pyproject.toml` dev dependencies when bumping dependencies.

## Dependency upgrades

[Dependabot](https://docs.github.com/en/code-security/dependabot) opens weekly PRs for **GitHub Actions** only. Python dependencies are upgraded manually so `pyproject.toml`, `uv.lock`, and (when needed) `manifest.json` stay in sync.

### Dev-only packages (`ruff`, `pytest`, `homeassistant`, etc.)

1. Bump the version in `pyproject.toml` (`[dependency-groups].dev`).
2. Regenerate the lockfile: `uv lock`
3. Run `script/lint-check` and `script/test`.
4. Commit on `dev` (maintainers) or open a PR into `dev` (forks).

### `pyimouapi2` (runtime + dev)

This package is installed for end users via `manifest.json` and for local/CI testing via `pyproject.toml`. Update **all three** in one PR:

1. `pyproject.toml` — `[dependency-groups].dev`
2. `custom_components/imou_life/manifest.json` — `requirements`
3. `uv lock`
4. Run `script/lint-check` and `script/test`; manually verify against Imou devices if the API changed.
5. Commit on `dev` or open a PR into `dev`. CI **Manifest** must pass (versions must match).

## Testing

- Every PR must include **manual verification** in a real Home Assistant instance (or dev container) for the behavior you changed. Describe the steps and results in the PR **Testing** section.
- Automated tests live in `tests/` and use [pytest-homeassistant-custom-component](https://github.com/MatthewFlamm/pytest-homeassistant-custom-component).
- Use public Home Assistant APIs in tests (config flow, services, entity states).
- Do **not** call coordinator internals such as `coordinator.async_request_refresh()` directly.
- Mark tests that need custom component loading with the `enable_custom_integrations` fixture.

## Opening a pull request

1. Push your fork branch (or push `dev` if you are a maintainer merging a release).
2. Open a PR targeting **`dev`**. Target **`main` only** for a release merge from `dev`.
3. Fill out `.github/PULL_REQUEST_TEMPLATE.md` completely.
4. Ensure all CI checks pass:
   - **Lint**, **Spell**, **YAML**, **Hassfest**, **HACS**, **Manifest**, **Test**
5. If you used AI tools, check the AI boxes in the PR template.

### Review process

1. CODEOWNERS are automatically requested for review.
2. A maintainer reviews functionality, compatibility, and test coverage.
3. Merge requires **one approval** and **green CI**.
4. Maintainers squash-merge into `dev`. Releases squash-merge `dev` into `main`.

### PR labels (maintainers)

| Label | Use |
|-------|-----|
| `bug` | Bug fix |
| `feature` | New feature |
| `breaking-change` | Breaking user-facing change |
| `needs-tests` | Missing or insufficient tests |
| `ci-failure` | CI needs contributor attention |

## Release process (maintainers)

1. On `dev`, update `CHANGELOG.md` and bump `version` in `custom_components/imou_life/manifest.json`.
2. Open a PR **`dev` → `main`** (this is the only time work should land on `main`).
3. After merge, tag on `main`: `git tag vX.Y.Z && git push origin vX.Y.Z`
4. The release workflow publishes the HACS zip asset.

## CI on pull requests

- **Fork PRs:** CI (Lint, Test, Hassfest, Manifest, etc.) runs automatically when a PR is opened or updated. Maintainers do **not** need to click "Approve and run workflows" on fork PRs (see **Settings → Actions → Fork pull request workflows**).
- **Draft PRs:** Mark the PR **Ready for review** (or push new commits) to trigger CI. Workflows listen for `ready_for_review` and `synchronize`.
- **HACS** still runs only on PRs in the canonical repository `Imou-OpenPlatform/Imou-Home-Assistant`.
- **Merge** still requires one maintainer approval and all required status checks (see Branch protection below).

## Branch protection (maintainers)

Configure in GitHub → **Settings** → **Branches** → rule for `main` (release only):

- Require a pull request before merging (1 approval recommended)
- Require status checks: **Lint**, **Spell**, **YAML**, **Hassfest**, **HACS**, **Manifest**, **Test**
- Dismiss stale approvals when new commits are pushed

Do **not** require a pull request on `dev`. Maintainers push `dev` directly; CI already runs on push to `dev`.

Configure in GitHub → **Settings** → **Actions** → **General** → **Fork pull request workflows**:

- Enable **Run workflows from fork pull requests**
- Choose the least restrictive approval option (e.g. **first-time contributors new to GitHub** only). Public repositories cannot disable fork workflow approval entirely via API; established fork contributors typically run CI automatically after their first approved workflow run.

## Appendix: 中文快速指引

1. **环境**：`script/setup` 安装依赖与 pre-commit。
2. **提交前**：`script/lint` + `script/test` 必须通过。
3. **开发分支**：`dev`（不要在本仓库开 feat/fix 分支）。**PR**：日常合入 `dev`；发版才从 `dev` 合到 `main`。使用仓库 PR 模板填写说明。
4. **测试约定**：不要直接调用 coordinator 内部方法；需要加载集成时使用 `enable_custom_integrations` fixture。
5. **依赖升级**：仅 GitHub Actions 由 Dependabot 自动提 PR；Python 依赖手动升级。升 `pyimouapi2` 须同时改 `pyproject.toml`、`manifest.json` 并执行 `uv lock`。
6. **CI 触发**：fork PR 自动跑 CI，无需 maintainer 点 Approve and run；Draft PR 需 Ready for review 后触发。
7. **更多细节**：见上文英文章节。
