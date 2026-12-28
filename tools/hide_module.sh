#!/usr/bin/env bash
set -euo pipefail

# --- Configuration ---
DB_NAME="${1:-your_odoo_db}"        # 1st arg: database name
DB_HOST="${2:-${PGHOST:-}}"         # 2nd arg or PGHOST: optional LAN IP/hostname
DB_PORT="${PGPORT:-5432}"           # Optional port (default: 5432)
DB_USER="${PGUSER:-postgres}"       # DB user (default: postgres)

run_psql() {
    local host_args=()
    if [[ -n "$DB_HOST" ]]; then
        host_args=(-h "$DB_HOST" -p "$DB_PORT")
    fi
    psql "${host_args[@]}" -U "$DB_USER" -d "$DB_NAME" -v ON_ERROR_STOP=1 "$@"
}

# Verify database connection
if ! run_psql -tAc "SELECT 1;" >/dev/null 2>&1; then
    echo "❌ Failed to connect to '$DB_NAME'${DB_HOST:+ on $DB_HOST:$DB_PORT} as '$DB_USER'."
    echo "   Tip: For local peer auth use 'sudo -u postgres $0 <db_name>'."
    echo "   Tip: For LAN access, set PGPASSWORD and ensure pg_hba.conf allows your IP."
    exit 1
fi

read -rp "Enter module technical name (full or partial): " SEARCH_TERM
if [[ -z "$SEARCH_TERM" ]]; then
    echo "Search term cannot be empty."
    exit 1
fi

# Escape single quotes for safe SQL string interpolation
SAFE_TERM="${SEARCH_TERM//\'/\'\'}"

RESULTS=$(run_psql -t -A -F $'\t' <<EOF
SELECT m.id, m.name, m.state,
       COALESCE(
           (SELECT 'yes (disabled=' || COALESCE(s.disabled::text, 'false') || ')'
            FROM fwmh_security_module s
            WHERE s.module_id = m.id
            ORDER BY s.id DESC LIMIT 1),
           'no'
       )
FROM ir_module_module m
WHERE m.name ILIKE '%${SAFE_TERM}%'
ORDER BY m.name
LIMIT 30;
EOF
)

if [[ -z "$RESULTS" ]]; then
    echo "No modules found matching '$SEARCH_TERM'."
    exit 0
fi

echo ""
echo "Matching modules (up to 30):"
printf "%-4s %-8s %-35s %-14s %-22s\n" "No." "ID" "Technical Name" "State" "In Security Table"
printf "%-4s %-8s %-35s %-14s %-22s\n" "---" "--------" "-----------------------------------" "--------------" "----------------------"

MODULE_IDS=()
MODULE_NAMES=()
i=1
while IFS=$'\t' read -r mod_id mod_name mod_state in_sec; do
    MODULE_IDS+=("$mod_id")
    MODULE_NAMES+=("$mod_name")
    printf "%-4s %-8s %-35s %-14s %-22s\n" "$i" "$mod_id" "$mod_name" "$mod_state" "$in_sec"
    ((i++))
done <<< "$RESULTS"

echo ""
read -rp "Select module number to disable (or 'q' to quit): " CHOICE

if [[ "$CHOICE" == "q" || "$CHOICE" == "Q" ]]; then
    echo "Cancelled."
    exit 0
fi

if ! [[ "$CHOICE" =~ ^[0-9]+$ ]] || (( CHOICE < 1 || CHOICE > ${#MODULE_IDS[@]} )); then
    echo "❌ Invalid selection."
    exit 1
fi

SELECTED_ID="${MODULE_IDS[$((CHOICE - 1))]}"
SELECTED_NAME="${MODULE_NAMES[$((CHOICE - 1))]}"

# Insert new record, or update existing record to disabled = TRUE
ACTION=$(run_psql -t -A <<EOF
WITH existing AS (
    UPDATE fwmh_security_module
    SET disabled = TRUE,
        write_uid = 1,
        write_date = NOW() AT TIME ZONE 'UTC'
    WHERE module_id = ${SELECTED_ID}
    RETURNING id
), inserted AS (
    INSERT INTO fwmh_security_module (module_id, disabled, create_uid, write_uid, create_date, write_date)
    SELECT ${SELECTED_ID}, TRUE, 1, 1, NOW() AT TIME ZONE 'UTC', NOW() AT TIME ZONE 'UTC'
    WHERE NOT EXISTS (SELECT 1 FROM existing)
    RETURNING id
)
SELECT CASE
    WHEN EXISTS (SELECT 1 FROM inserted) THEN 'INSERTED'
    ELSE 'UPDATED'
END;
EOF
)

if [[ "$ACTION" == "INSERTED" ]]; then
    echo "✅ Inserted '$SELECTED_NAME' (module_id=$SELECTED_ID) into fwmh_security_module with disabled = TRUE."
else
    echo "✅ Updated existing record for '$SELECTED_NAME' (module_id=$SELECTED_ID) to disabled = TRUE."
fi
