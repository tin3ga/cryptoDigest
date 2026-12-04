from crypto_digest.config import ConfigurationError, Settings
from crypto_digest.main import run


def main():
    try:
        settings = Settings.from_env()
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}")
        raise SystemExit(1) from None

    run(settings)


if __name__ == "__main__":
    main()
