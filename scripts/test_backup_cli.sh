#!/usr/bin/env bash
# Offline test of the HOST-side orchestration in scripts/lib/backup_cli.sh (`melorin restore`): a fake `compose` stands in for Docker and the
# Python engine. Proves the order of operations and every way back: refusal changes nothing, a good restore updates .env and commits,
# failures roll back, a failed rollback leaves the services stopped, and nothing destructive happens without confirmation.
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fail() { echo "FAIL: $*"; exit 1; }

APP_DIR="$T/app"; mkdir -p "$APP_DIR/secrets/backup" "$APP_DIR/var"; cd "$APP_DIR"
printf 'MELORIN_ENCRYPTION_KEY=current\nOTHER=1\n' > .env
printf 'AGE-SECRET-KEY-1TEST\n' > secrets/backup/age-identity.txt
LOG="$T/calls.log"
info() { :; }; ok() { :; }; warn() { :; }; err() { echo "ERR: $*" >> "$T/err.log"; }; pause() { :; }
installed() { true; }
env_set() { sed -i "s|^$1=.*|$1=$2|" .env; grep -q "^$1=" .env || echo "$1=$2" >> .env; }
export BK_POLL=0 BK_READY_TIMEOUT=1
# shellcheck source=lib/backup_cli.sh
. "$SRC/scripts/lib/backup_cli.sh"

PLAN='{
  "backup": "melorin-20261202T020000Z.mbk.age",
  "created_at": "2026-12-02T02:00:00+00:00",
  "rows_total": 1234,
  "storage_files": 56,
  "alembic_revision": "0001_initial_baseline",
  "revision_state": "current",
  "key_action": "add_previous",
  "live_rows_total": 99,
  "age_hours": 3.5
}'
compose() { # fake: logs every call, behaviour chosen by scenario variables
  echo "compose $*" >> "$LOG"
  case "$*" in *"--identity -"*) cat > "$T/identity.received" ;; esac
  case "$*" in
    *"restore status"*) printf '{\n  "phase": "%s"\n}\n' "${PHASE:-none}" ;;
    *"restore plan"*) [ "${PLAN_RC:-0}" = 0 ] && printf '%s\n' "$PLAN"; return "${PLAN_RC:-0}" ;;
    *"restore apply"*)
      if [ "${APPLY_RC:-0}" = 0 ]; then
        echo "ENV MELORIN_ENCRYPTION_KEY_PREVIOUS=old1,old2"
        echo 'RESULT {"status": "swapped", "safety_backup": "melorin-20261202T030000Z.mbk.age"}'
      fi
      return "${APPLY_RC:-0}" ;;
    *"restore verify-live"*) return "${VERIFY_RC:-0}" ;;
    *"restore rollback"*) return "${ROLLBACK_RC:-0}" ;;
    *"exec -T api python"*) cat >/dev/null; return "${READY_RC:-0}" ;;
    *) return 0 ;;
  esac
}
run() { : > "$LOG"; : > "$T/err.log"; cp .env "$T/env.orig"; set +e; "$@" >"$T/out.log" 2>&1; RC=$?; set -e; }
called() { grep -q -- "$1" "$LOG"; }
order() { # order A B -> A appears before B in the log
  local a b; a="$(grep -n -- "$1" "$LOG" | head -n1 | cut -d: -f1)"; b="$(grep -n -- "$2" "$LOG" | head -n1 | cut -d: -f1)"
  [ -n "$a" ] && [ -n "$b" ] && [ "$a" -lt "$b" ]
}
reset() { unset PLAN_RC APPLY_RC VERIFY_RC ROLLBACK_RC READY_RC PHASE; cp "$T/env.orig" .env 2>/dev/null || true; rm -f var/env.before-restore; }

# 1 a refused plan changes nothing: the services are never stopped
PLAN_RC=2 run do_restore latest --yes
[ "$RC" = 1 ] || fail "refused plan should return 1 (got $RC)"
called "compose stop" && fail "services were stopped although the backup was refused"
echo "ok  1 refused backup: nothing stopped, nothing changed"; reset

# 2 a good restore: stop -> apply -> .env updated -> start -> verify -> commit
run do_restore latest --yes
[ "$RC" = 0 ] || fail "good restore returned $RC: $(cat "$T/err.log")"
order "compose stop" "restore apply" && order "restore apply" "compose up -d --remove-orphans" && order "compose up -d --remove-orphans" "restore commit" || fail "wrong order: $(cat "$LOG")"
grep -q '^MELORIN_ENCRYPTION_KEY_PREVIOUS=old1,old2$' .env || fail "engine's .env update was not applied"
grep -q '^OTHER=1$' .env || fail ".env lost another setting"
[ -f var/env.before-restore ] || fail "no copy of .env made before the restore"
grep -q "RESTORE\|Backup" "$T/out.log" || fail "no summary shown"
grep -q "99 rows" "$T/out.log" && grep -q "1234 database rows" "$T/out.log" || fail "summary lacks live/backup row counts: $(cat "$T/out.log")"
echo "ok  2 good restore: ordered, .env updated, previous copy committed"; reset

# 3 --keep-previous leaves the old copy for a manual decision
run do_restore latest --yes --keep-previous
[ "$RC" = 0 ] && ! called "restore commit" || fail "--keep-previous must not commit"
echo "ok  3 --keep-previous does not commit"; reset

# 4 engine says: failed after the swap, previous state restored (exit 4) -> services restarted, error status
APPLY_RC=4 run do_restore latest --yes
[ "$RC" = 1 ] && called "compose up -d --remove-orphans" && ! called "restore commit" || fail "exit 4 handling wrong (rc=$RC)"
grep -q "PREVIOUS state was put back" "$T/err.log" || fail "no explanation for exit 4"
echo "ok  4 failure after swap is rolled back by the engine: services restarted"; reset

# 5 engine says: rollback failed too (exit 5) -> services stay stopped, status 2
APPLY_RC=5 run do_restore latest --yes
[ "$RC" = 2 ] && ! called "compose up -d --remove-orphans" || fail "exit 5 must leave the services stopped (rc=$RC)"
echo "ok  5 rollback failure leaves everything stopped"; reset

# 6 refused by apply before any change (exit 2) -> services restarted
APPLY_RC=2 run do_restore latest --yes
[ "$RC" = 1 ] && called "compose up -d --remove-orphans" || fail "apply refusal should restart services (rc=$RC)"
echo "ok  6 apply refusal restarts the services"; reset

# 7 restored system unhealthy -> rollback, old .env back, services started again
READY_RC=1 run do_restore latest --yes
[ "$RC" = 1 ] && called "restore rollback" && ! called "restore commit" || fail "unhealthy restore must roll back (rc=$RC)"
grep -q '^MELORIN_ENCRYPTION_KEY_PREVIOUS=' .env && fail ".env still has the restore's key update after rollback"
echo "ok  7 unhealthy after restore: rolled back, .env restored"; reset

# 8 verify-live fails -> rollback as well
VERIFY_RC=2 run do_restore latest --yes
[ "$RC" = 1 ] && called "restore rollback" || fail "failed verify-live must roll back (rc=$RC)"
echo "ok  8 failed verification: rolled back"; reset

# 9 rollback itself fails -> status 2, services not started afterwards
READY_RC=1 ROLLBACK_RC=1 run do_restore latest --yes
[ "$RC" = 2 ] || fail "failed rollback must return 2 (got $RC)"
echo "ok  9 failed rollback reported"; reset

# 10 without --yes and without a terminal nothing happens; with a wrong confirmation neither
NONINTERACTIVE=1 run do_restore latest
[ "$RC" = 1 ] && ! called "compose stop" || fail "must refuse without --yes when non-interactive"
echo "ok 10 no destructive step without confirmation"; reset

# 11 the identity is required, is handed over on stdin and is never bind-mounted
mv secrets/backup/age-identity.txt "$T/id.txt"
run do_restore latest --yes
[ "$RC" = 1 ] && grep -q "identity" "$T/err.log" && ! called "compose stop" || fail "missing identity must stop before touching anything"
printf 'AGE-SECRET-KEY-1OTHER\n' > "$T/id.txt"
run do_restore latest --yes --identity "$T/id.txt"
[ "$RC" = 0 ] && cmp -s "$T/id.txt" "$T/identity.received" && ! called " -v " || fail "identity not passed on stdin: $(cat "$LOG")"
echo "ok 11 identity required, passed on stdin"; reset

# 12 --from copies the file in, imports it and restores that backup
printf 'bundle' > "$T/offsite.age"
fake_import_name="melorin-20261201T020000Z.mbk.age"
compose_orig="$(declare -f compose)"
eval "base_${compose_orig}"
compose() {
  case "$*" in
    *"cat > "*) echo "compose $*" >> "$LOG"; cat > "$T/incoming"; return 0 ;;
    *"melorin.backup import"*) echo "compose $*" >> "$LOG"; cat >/dev/null; echo "$fake_import_name"; return 0 ;;
  esac
  base_compose "$@"
}
mv "$T/id.txt" secrets/backup/age-identity.txt
run do_restore --from "$T/offsite.age" --yes
[ "$RC" = 0 ] && cmp -s "$T/offsite.age" "$T/incoming" && order "cat > " "melorin.backup import" && order "melorin.backup import" "restore plan" \
  && grep -q "restore apply $fake_import_name" "$LOG" || fail "--from flow wrong: $(cat "$LOG")"
echo "ok 12 --from copies, imports then restores"; reset

# 13 the engine is killed after it started switching -> rolled back; killed before -> just restarted
APPLY_RC=137 PHASE=swapping run do_restore latest --yes
[ "$RC" = 1 ] && order "restore status" "restore rollback" && order "restore rollback" "compose up -d --remove-orphans" || fail "crash mid-swap (rc=$RC): $(cat "$LOG")"
APPLY_RC=137 PHASE=none run do_restore latest --yes
[ "$RC" = 1 ] && ! called "restore rollback" && called "compose up -d --remove-orphans" || fail "crash before the swap (rc=$RC)"
APPLY_RC=137 PHASE=swapped ROLLBACK_RC=1 run do_restore latest --yes
[ "$RC" = 2 ] && ! called "compose up -d --remove-orphans" || fail "unrepairable crash must keep services stopped (rc=$RC)"
echo "ok 13 unexpected engine death is handled by the state it left"
echo "backup CLI tests passed"
