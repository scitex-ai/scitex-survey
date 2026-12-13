# Changelog

## Unreleased

- Publish to PyPI when a `v*` tag on a commit on main is pushed; no manual dispatch is needed. Tests, the tag/version check and the tag-on-main check still run first; `workflow_dispatch` remains an optional re-run path.

## 0.1.0

- Validate CSV and fixed-layout PDF responses against versioned survey definitions.
- Tabulate valid answers with explicit exclusions, source references, and correction history.
- Provide Python, CLI, MCP, and agent skills with a reproducible synthetic example.
