## What and why

<!-- What does this change, and why? Link the issue if there is one. -->

## Type of change

- [ ] Bug fix
- [ ] New feature or model change
- [ ] Data contract change (version bumped in `data_product/contracts/`)
- [ ] Documentation
- [ ] Maintenance (dependencies, CI, tooling)

## Checklist

- [ ] `uv run pytest` passes locally
- [ ] `uv run bvb-predict quality` reports no new failures
- [ ] New behaviour has a test; bug fixes have a regression test
- [ ] Docs (`docs/methods`, `docs/ARCHITECTURE.md`, README) updated where the change affects them
- [ ] Consumer-visible changes (columns, contracts, outputs) described in this PR
- [ ] This PR does not hand-edit `data/curated/`, `docs/HISTORY.md` or generated README blocks
