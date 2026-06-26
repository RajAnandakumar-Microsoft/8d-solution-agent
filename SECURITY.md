# Security

This project is an experimental **proof of concept**, provided as-is without
warranty or support. It has not undergone a formal security review and is
**not intended for production use**. It is not an official Microsoft product.

## Reporting a vulnerability

If you discover a security issue, please report it privately via
[GitHub Security Advisories](../../security/advisories/new) on this repository.
For non-sensitive reports you may open a regular issue. Please do **not**
include secrets, credentials, tokens, or customer data in any report.

## Using this code safely

- Never commit real secrets. Use the provided `.env.example` and keep your
  `.env` local — it is gitignored.
- Do not point this PoC at production systems or real customer data.
- Review and harden authentication, authorization, logging, and network
  controls before any non-experimental use.
