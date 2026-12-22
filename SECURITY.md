# Reporting a security issue

Please keep credentials and sensitive reports out of public issues. If private vulnerability reporting is enabled, use **Security → Report a vulnerability** on this repository. Otherwise, contact a maintainer through a published private contact channel. If no channel is listed, request one in an issue without including details of the problem.

Include the Go Meter version, Linux distribution, desktop session, expected behavior and steps using synthetic data. Replace account names, provider URLs, paths and keys with placeholders. Do not attach real OpenCode databases, configuration files, HTTP bodies, runtime reports or screenshots of private accounts.

For a local-only first run, start `go-meter --local-only`. The [privacy guide](README.md#keys-and-privacy) describes credential priority and storage. If you accidentally disclose an API key, revoke or rotate it with the provider. Removing a local key file cannot revoke that credential.
