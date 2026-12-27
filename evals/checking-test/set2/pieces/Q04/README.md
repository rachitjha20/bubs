# app

Settings (defaults in app/defaults.json, override by passing a dict):

- `timeout_seconds`: seconds to wait for one request (default 30)
- `retries`: how many attempts (default 3)
- `base_url`: where requests go

The old name `timeout` is deprecated. It still works when passed in overrides, but emits a
`DeprecationWarning`. If both `timeout` and `timeout_seconds` are passed, `timeout_seconds` wins.
