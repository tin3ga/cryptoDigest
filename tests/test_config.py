import os
import subprocess
import sys
import unittest

from crypto_digest.config import ConfigurationError, Settings

VALID_ENV = {
    "API_KEY": "test-api-key",
    "APP_EMAIL": "sender@example.com",
    "APP_PASS": "test-password",
    "PERSONAL_EMAIL": "recipient@example.com",
}


class SettingsTests(unittest.TestCase):
    def test_loads_all_values_from_supplied_environment(self):
        settings = Settings.from_env(VALID_ENV)
        self.assertEqual(settings.api_key, "test-api-key")
        self.assertEqual(settings.app_email, "sender@example.com")
        self.assertEqual(settings.app_pass, "test-password")
        self.assertEqual(settings.personal_email, "recipient@example.com")
        self.assertEqual(settings.smtp_host, "smtp.gmail.com")
        self.assertEqual(settings.smtp_port, 587)
        self.assertEqual(settings.smtp_timeout, 30)

    def test_loads_custom_smtp_settings(self):
        settings = Settings.from_env(
            {
                **VALID_ENV,
                "SMTP_HOST": "mail.example.com",
                "SMTP_PORT": "2525",
                "SMTP_TIMEOUT": "12.5",
            }
        )
        self.assertEqual(
            (settings.smtp_host, settings.smtp_port, settings.smtp_timeout),
            ("mail.example.com", 2525, 12.5),
        )

    def test_rejects_invalid_smtp_settings(self):
        invalid_settings = [
            ({"SMTP_PORT": "not-a-port"}, "SMTP_PORT"),
            ({"SMTP_PORT": "65536"}, "SMTP_PORT"),
            ({"SMTP_TIMEOUT": "0"}, "SMTP_TIMEOUT"),
            ({"SMTP_TIMEOUT": "inf"}, "SMTP_TIMEOUT"),
            ({"SMTP_HOST": " "}, "SMTP_HOST"),
        ]
        for override, expected in invalid_settings:
            with (
                self.subTest(override=override),
                self.assertRaisesRegex(ConfigurationError, expected),
            ):
                Settings.from_env({**VALID_ENV, **override})

    def test_reports_each_missing_setting_without_values(self):
        for name in VALID_ENV:
            env = {key: value for key, value in VALID_ENV.items() if key != name}
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(ConfigurationError, name),
            ):
                Settings.from_env(env)

    def test_rejects_whitespace_only_values(self):
        env = {**VALID_ENV, "APP_PASS": "  \t"}
        with self.assertRaisesRegex(ConfigurationError, "APP_PASS"):
            Settings.from_env(env)

    def test_empty_environment_lists_all_missing_settings(self):
        with self.assertRaises(ConfigurationError) as raised:
            Settings.from_env({})
        for name in VALID_ENV:
            self.assertIn(name, str(raised.exception))

    def test_error_does_not_disclose_secret_values(self):
        env = {**VALID_ENV, "API_KEY": "sensitive-value", "APP_EMAIL": " "}
        with self.assertRaises(ConfigurationError) as raised:
            Settings.from_env(env)
        self.assertNotIn("sensitive-value", str(raised.exception))

    def test_imports_application_without_environment_secrets(self):
        env = {key: value for key, value in os.environ.items() if key not in VALID_ENV}
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import crypto_digest.main; import crypto_digest.notifier",
            ],
            check=True,
            env=env,
        )


if __name__ == "__main__":
    unittest.main()
