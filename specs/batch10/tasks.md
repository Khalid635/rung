# Batch 10 tasks

- [ ] Spec: specs/batch10/spec.md + specs/batch10/tasks.md
- [ ] Backend: grace window in refresh_tokens() (REFRESH_GRACE_SECONDS = 60)
- [ ] Frontend: tryRefresh retry once after ~1.5s + 403 CSRF force-refetch retry
- [ ] Tests: tests/test_batch10.py — (a) grace 200, (b) post-window 401 + family revoked, (c) two sequential refreshes in window, (d) expired token no family revoke, (e) frontend build
- [ ] Full backend pytest green (was 165 passed, 6 skipped, 0 failed)
- [ ] Frontend npm run build green
- [ ] Review diff (only batch files)
- [ ] Commit + push via askpass (only batch files)
- [ ] Deploy: verify live serves new behavior (stale-deploy watch, Batch 9 lesson)
- [ ] DB-backed live probes: probe user, refresh + grace path, delete, users back to 1, alembic 0010
- [ ] Final report: commits, test counts, deploy id, probe evidence, grace tradeoff, anything unverified
