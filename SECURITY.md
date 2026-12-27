# Security

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's
[private report form](https://github.com/christinaminh/habitboard/security/advisories/new) and
include the version, the steps to reproduce, and the impact.

This is a volunteer project, so response times are best effort. Fixes go into the latest release.

## What to expect from the design

- Habitboard is made for a trusted home network and must not be exposed to the internet.
- Anyone on the network can view the board and mark habits. This is intentional.
- The settings page needs the admin password chosen during setup. It is stored as a salted scrypt
  hash, wrong guesses are limited, and changes need a token that other websites cannot read.
- The first person to open a new install can set it up, so do that right after installing.
- By default the connection is plain HTTP, so someone who can already read your network traffic could
  see the password. Use one that you do not use anywhere else.
- The server runs as a normal user, never as root. Its data and backups are only readable by that user.
