# Contributing

1. `make install` (Python 3.12), `pre-commit install`.
2. `make lint test` before pushing; `make e2e` if you touched the protocol, edge or compose files.
3. Infra changes: `make tf-fmt tf-validate` and paste the `terraform plan` summary into the PR.
4. Behaviour changes to tickets, close codes or billing need an ADR in `docs/adr/`.
