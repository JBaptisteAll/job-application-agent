# Security policy

## Supported versions

Only the latest version receives security fixes: they are added to the `main` branch, then to the next [release](https://github.com/JBaptisteAll/job-application-agent/releases).

| Version | Supported |
| --- | --- |
| Latest release and `main` | Yes |
| Older releases | No: run `git pull`, then `uv sync` |

## Reporting a vulnerability

**Please do not report security vulnerabilities through public issues, discussions, or pull requests.**

Report them privately through GitHub instead:

1. Go to the [Security tab](https://github.com/JBaptisteAll/job-application-agent/security) of this repository.
2. Click **Report a vulnerability**.
3. Describe the issue, the steps to reproduce it, and its potential impact.

You can expect a first response within 7 days. Once the issue is confirmed, a fix will be prepared and you will be credited in the security advisory unless you prefer to remain anonymous.

## Personal data

This tool processes personal data such as CVs and LinkedIn archives. Any issue that could expose this data, for example a file written outside the ignored folders or data sent to an unexpected service, is treated as a security vulnerability.

What is checked before each release is in the [anonymization checklist](docs/anonymization-checklist.md).
