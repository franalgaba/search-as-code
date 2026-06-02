# Security Policy

## Supported Versions

This project is experimental and currently has no stable release line. Security
fixes are applied to the main branch.

## Reporting Vulnerabilities

Please open a private security advisory if the repository host supports it, or
contact the maintainers privately before publishing details.

Do not include live API keys, OAuth tokens, auth files, benchmark answers, or
other secrets in public issues.

## Important Security Notes

`sac run` executes Python code. It is not a sandbox.

Before running model-generated or user-submitted pipelines in production, run
them inside a real sandbox with:

- restricted filesystem access
- network egress controls
- process, CPU, memory, and time limits
- isolated secrets
- audit logs

OpenAI OAuth auth files and API keys are password-equivalent credentials. Do not
commit them, paste them into public issues, or store them in benchmark outputs.

