# cryptoDigest
send cryptocurrency price information to email

This repository utilizes GitHub Actions to schedule and execute a Python script as a cron job. The script makes a weekly API call, sends an email, records the event in an "event.log" file, and subsequently automates the process of pushing these changes back to the repository.

SMTP delivery uses `SMTP_HOST`, `SMTP_PORT`, and `SMTP_TIMEOUT` environment variables. They default to `smtp.gmail.com`, `587`, and `30` seconds, respectively.

# CryptoDigest architecture and execution flow

CryptoDigest is a scheduled Python batch application. It retrieves current market data for the five leading cryptocurrencies from CoinMarketCap, builds a dated plain-text and HTML email digest, sends it through Gmail SMTP, and records successful delivery in `event.log`. GitHub Actions runs the batch weekly or when manually dispatched. The workflow pushes an updated event log to `main` when the log changes.

## Architecture

```mermaid
flowchart LR
    Trigger[GitHub Actions: weekly schedule or manual dispatch] --> Test[Checkout, Python and Poetry setup, unit tests]
    Test -->|tests pass; schedule or manual dispatch| Batch[Digest job checks out main and installs locked dependencies]
    Batch --> Entry[app.py]
    Entry --> Settings[Settings validation]
    Settings --> Fetch[CoinMarketCap request and response mapping]
    CMC[(CoinMarketCap Pro API)] <--> Fetch
    Fetch --> Validate[Pydantic response validation]
    Validate --> Render[Digest rendering]
    Render --> Deliver[NotificationManager]
    Deliver -->|SMTP with STARTTLS| Gmail[(Gmail SMTP)]
    Deliver -->|successful delivery| Log[event.log]
    Log -->|commit and push only when changed| Main[(main branch)]
```

The workflow has separate test and digest jobs. Push and pull-request events run Ruff linting, formatting checks, and unit tests. The digest job is restricted to scheduled and manually dispatched events and waits for the test job to pass. GitHub Actions provides the credential values to the digest process as environment variables sourced from repository secrets.

## Components

| File or resource | Responsibility |
| --- | --- |
| `app.py` | Command-line entry point. Loads and validates settings from the process environment, reports configuration errors, and calls `crypto_digest.main.run`. |
| `crypto_digest/config.py` | Defines immutable `Settings`, required environment variables, SMTP defaults, and validation for SMTP host, port, and timeout. |
| `crypto_digest/main.py` | Calls the CoinMarketCap listings endpoint, applies bounded retries to transient failures, maps and validates the response with Pydantic models, renders the digest, sends it, and records successful delivery in `event.log`. |
| `crypto_digest/email_template.py` | Builds a dated subject and plain-text and HTML versions of the weekly market digest. Escapes coin names in HTML. |
| `crypto_digest/notifier.py` | Constructs and sends a multipart email over SMTP with STARTTLS. Wraps socket and SMTP failures in `DeliveryError`. |
| `tests/test_config.py` | Covers required configuration, SMTP settings, secret-safe errors, and importing without credentials. |
| `tests/test_main.py` | Covers request timeouts, transient retries, `Retry-After`, permanent client errors, exhausted retries, and failed delivery logging behavior. |
| `tests/test_email.py` | Covers digest content and formatting, HTML escaping, dated subjects, multipart email delivery, TLS configuration, and SMTP failure handling. |
| `pyproject.toml`, `poetry.lock` | Declare Python/package metadata, locked application dependencies, and the Ruff development dependency. CI installs the locked main and development dependencies for linting, formatting, and tests. |
| `.github/workflows/actions.yml` | Runs Ruff lint and format checks plus tests on pushes and pull requests, and runs the digest after those checks pass on a schedule or manual dispatch. It persists changes to `event.log`. |
| `event.log` | Receives the application’s successful email delivery event and is committed by the digest workflow if it changed. |

## End-to-end execution

1. **Workflow trigger:** A push or pull request starts the test job. The digest job is eligible only for a `schedule` or `workflow_dispatch` event.
2. **Test job setup and gate:** The test job checks out its workflow ref, sets up Python 3.14.6, installs Poetry 2.5.1 and locked main and development dependencies using `poetry sync --with dev --no-interaction --no-ansi`, runs Ruff lint and format checks, then runs `poetry run python -m unittest discover -s tests -v`.
3. **Digest job setup:** For a scheduled or manual event, after the test job passes, the digest job separately checks out `main`, sets up Python 3.14.6, and installs Poetry 2.5.1 and the locked main dependencies with the same Poetry command.
4. **Configuration:** `poetry run python app.py` loads settings from environment variables. Missing or blank required values and invalid SMTP values raise a `ConfigurationError`; the entry point exits with an error.
5. **Market data request:** `crypto_digest.main` sends a GET request to `https://pro-api.coinmarketcap.com/v1/cryptocurrency/listings/latest`, authenticating with the `X-CMC_PRO_API_KEY` header and requesting five results. It uses a 5-second connect timeout and 30-second read timeout. Timeouts, connection errors, HTTP 429 responses, and HTTP 5xx responses are retried up to three times after the initial attempt. Retry waits use bounded exponential backoff or a bounded `Retry-After` value. Other HTTP errors are raised without retry.
6. **Mapping and validation:** The application maps each returned coin’s name, USD price, 24-hour volume change, and 24-hour, 7-day, and 30-day price changes into `CoinData`; Pydantic validates those required fields and types. It then takes a UTC generation timestamp and creates a dated subject plus plain-text and HTML bodies.
7. **Email delivery:** `NotificationManager` sends a multipart message to the configured recipient. It connects to the configured SMTP host and port, negotiates STARTTLS with certificate verification and TLS 1.2 or newer, authenticates, and sends the message. Delivery errors are surfaced as `DeliveryError`.
8. **Event logging:** Once sending succeeds, the application writes an INFO success event to `event.log`. The logger is configured in `crypto_digest/main.py` with timestamps, logger name, level, and message.
9. **Persistence:** The workflow configures the GitHub Actions bot identity and stages only `event.log`. If there is no staged difference, it exits without a commit. Otherwise, it commits with message `chore: update event log` and pushes `HEAD:main`.

## Integrations and configuration

### CoinMarketCap

The application calls the CoinMarketCap Pro cryptocurrency listings endpoint and requests the first five entries. It reads each coin’s `name` and values under `quote.USD`: `price`, `volume_change_24h`, `percent_change_24h`, `percent_change_7d`, and `percent_change_30d`. The API key is sent in the `X-CMC_PRO_API_KEY` request header.

### Email over Gmail SMTP

The default SMTP server is `smtp.gmail.com` on port `587`. The message uses STARTTLS and a verified TLS context. A successful send is required before the success event is logged.

### Environment variables and GitHub Actions secrets

| Variable | Required | Purpose / default |
| --- | --- | --- |
| `API_KEY` | Yes | CoinMarketCap API key. |
| `APP_EMAIL` | Yes | SMTP sender account and login. |
| `APP_PASS` | Yes | SMTP account password or app password. |
| `PERSONAL_EMAIL` | Yes | Digest recipient. |
| `SMTP_HOST` | No | SMTP server hostname; defaults to `smtp.gmail.com`. Must not be blank. |
| `SMTP_PORT` | No | SMTP server port; defaults to `587` and must be an integer from 1 through 65535. |
| `SMTP_TIMEOUT` | No | SMTP connection timeout in seconds; defaults to `30` and must be a finite positive number. |

The workflow maps the four required values from the GitHub repository secrets named `API_KEY`, `APP_EMAIL`, `APP_PASS`, and `PERSONAL_EMAIL` into the digest job’s environment. Configure those secrets in the repository’s GitHub settings. Do not put credential values in source files, workflow text, or documentation. The optional SMTP variables can be supplied as environment variables when using a non-default SMTP configuration; the workflow currently relies on their defaults.

## Automation and permissions

The workflow is defined in `.github/workflows/actions.yml` and runs on pushes, pull requests, a weekly schedule, and manual dispatch. Its schedule is `0 5 * * 0`, which is 05:00 UTC every Sunday. Use the Actions workflow’s manual dispatch control to run it on demand.

The workflow declares `contents: read` by default. The digest job elevates its `contents` permission to `write` so it can push the changed event log to `main`. The digest job checks out `main`, even when the workflow was triggered from another ref. The log push is conditional: it stages only `event.log` and creates no commit when that file is unchanged. The test job does not receive the digest job’s write permission.

## Tests and local commands

The project targets Python `^3.12` and uses Poetry. With Poetry installed, install the project dependencies and run the same test command used in CI:

```console
poetry sync --with dev --no-interaction --no-ansi
poetry run ruff check app.py crypto_digest tests
poetry run ruff format --check app.py crypto_digest tests
poetry run python -m unittest discover -s tests -v
```

To apply Ruff formatting after making code changes, run `poetry run ruff format app.py crypto_digest tests`.

The tests use mocks for network and SMTP interactions, so the existing unit suite does not require live CoinMarketCap or Gmail credentials. To run the batch application locally, provide the four required variables in the process environment, then run:

```console
poetry run python app.py
```

For a local run with non-default SMTP settings, set `SMTP_HOST`, `SMTP_PORT`, and/or `SMTP_TIMEOUT` as needed. `Settings.from_env` validates these values before the request is made.
