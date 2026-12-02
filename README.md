# cryptoDigest
send cryptocurrency price information to email

This repository utilizes GitHub Actions to schedule and execute a Python script as a cron job. The script makes a weekly API call, sends an email, records the event in an "event.log" file, and subsequently automates the process of pushing these changes back to the repository.

SMTP delivery uses `SMTP_HOST`, `SMTP_PORT`, and `SMTP_TIMEOUT` environment variables. They default to `smtp.gmail.com`, `587`, and `30` seconds, respectively.
