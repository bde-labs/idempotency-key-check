# idempotency-key-check

Report where a saved HTTP log breaks Idempotency-Key draft-09 rules.

![Checks](https://github.com/bde-labs/idempotency-key-check/actions/workflows/checks.yml/badge.svg) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen) ![MIT](https://img.shields.io/badge/license-MIT-blue)

## Quickstart

From a checkout, run any of these commands:

```sh
uvx --from git+https://github.com/bde-labs/idempotency-key-check idempotency-key-check samples/clean.json
pipx install git+https://github.com/bde-labs/idempotency-key-check
python3 -B -m idempotency_key_check samples/clean.json
```

The clean sample prints:

```text
verdict clean
```

Run `python3 -B -m idempotency_key_check samples/key-form.json` to see:

```text
record 1 key-form: the key is not the profile string form
verdict findings 1
```

Choose `draft` for quoted RFC 9651 strings or `bare-uuid` for bare UUIDs. Add exchanges in sent order with `t` in seconds, a method, path, body SHA-256, status, and optionally `key`, `done_t`, and `retry_after`. Set `required_paths` and an ISO-style `lifetime` in the config if needed. The samples show the format. Exit 0 means clean, 1 means findings, and 2 means the input is unusable.

## What it checks

- `key-form`: draft section 2.1.
- `key-payload-reuse`: draft sections 2.2 and 2.4.
- `reuse-status` and `key-missing`: draft section 2.7.
- `key-overlap`: draft sections 2.6 and 2.7.
- `key-lifetime`: draft section 2.3 and the lifetime duration in the log config.
- `key-retry-after`: applies that lifetime to the log's `retry_after` integer; it is not a draft status rule.

## Scope and non-goals

The draft may change. This offline tool does not prove a server is correct. It does not parse a `Retry-After` header, an RFC 9457 body, a HAR file, or key entropy. It does not require UUIDv7.

## Contributing

Issues, fixtures, and pull requests are welcome. Run `bash check` before submitting. Visit [Issues](https://github.com/bde-labs/idempotency-key-check/issues) and [Discussions](https://github.com/bde-labs/idempotency-key-check/discussions).
