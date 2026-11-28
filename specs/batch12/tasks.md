# Batch 12 tasks

- [x] Spec (specs/batch12/spec.md + tasks.md)
- [x] H1 sync worker try/except + recover per iteration + supervisor + test (17-test file green)
- [x] H2 AsyncClient for hints/postmortem + await in endpoints + update test mocks + test
- [x] H3 set-password endpoint + mailer + has_password in me/settings + Settings UI + test
- [x] H4 per-(email, IP) lockout + audit logging + test
- [x] H5 health DB/alembic check + fail-fast migrations + test
- [x] Backend pytest: tests/test_batch12.py 17 passed; full suite running
- [x] Frontend npm test 14/14 + npm run build green
- [ ] Commit (batch files only) + push + deploy
- [ ] Live DB-backed probes, then delete probe (users back to 2)
