# Batch 12 tasks

- [x] Spec (specs/batch12/spec.md + tasks.md)
- [x] H1 sync worker try/except + recover per iteration + supervisor + test (17-test file green)
- [x] H2 AsyncClient for hints/postmortem + await in endpoints + update test mocks + test
- [x] H3 set-password endpoint + mailer + has_password in me/settings + Settings UI + test
- [x] H4 per-(email, IP) lockout + audit logging + test
- [x] H5 health DB/alembic check + fail-fast migrations + test
- [x] Backend pytest: tests/test_batch12.py 18 passed; full suite 194 passed / 6 skipped / 2 known 00:00-06:00 UTC flakes
- [x] Frontend npm test 14/14 + npm run build green
- [x] Commit (batch files only) + push + deploy (da31bd6, deploy dep-dc5i4rq9lscs73fgkl50 Live; frontend BUILD_ID da31bd6)
- [x] Live DB-backed probes, then delete probe (users back to 2, alembic 0010)
- [x] Incidental fixes found by the batch: health uses a fresh SessionLocal import (WinError 32 suite cascade); backtest split counts made dynamic (seed drifts daily, 157/36 -> 155/38 overnight)
