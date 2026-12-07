# ADR-002: Database hosting

## Status
Accepted, 7 Dec 2026

## Context
Payoice needs PostgreSQL in four places: local development,
CI tests, staging (UAT) and production. Hosting cost should
stay near zero until real usage grows.

## Decision
- Local development: PostgreSQL 17 in Docker Compose
- CI: PostgreSQL 17 as a GitHub Actions service container
- Staging: Neon, `staging` branch
- Production: Neon, `main` branch

## Why
- Neon scales to zero, so an idle database costs nothing
- One Neon branch per environment keeps stage and prod separate
- Local Docker is fast, works offline and is safe for tests
  that reset the database
- PostgreSQL 17 everywhere, so behaviour matches across environments

## Consequences
- Connections to Neon need SSL
- asyncpg on Neon's pooled URL needs its statement cache disabled
- Create the `staging` branch before production holds real data,
  since a branch copies its parent's data

## Rejected
- Cloud SQL: bills while idle, which is costly for a small project
- Neon for local development: slower over the network, needs
  internet, and tests would wipe a shared cloud database