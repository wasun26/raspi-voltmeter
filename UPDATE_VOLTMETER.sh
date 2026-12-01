#!/bin/bash
# Update this Git checkout from origin/main while preserving local work.

set -uo pipefail

APP_NAME="Piezoelectric Monitor"
UPDATE_MESSAGE=""
BACKUP_CREATED=0

report() {
    printf '%s\n' "$1"
    if command -v notify-send >/dev/null 2>&1; then
        notify-send -- "$APP_NAME" "$1" >/dev/null 2>&1 || true
    fi
}

can_stash_tracked_changes() {
    local entry path parent

    # Stash can miss edits to paths hidden by index flags.
    git ls-files -v -z | (
        while IFS= read -r -d '' entry; do
            case "$entry" in
                [a-zS]' '*)
                    printf 'Local index flag requires review: %q\n' "$entry"
                    exit 1
                    ;;
            esac
        done
    ) || return 1

    # Stash restores HEAD before checkout. An untracked replacement at a
    # deleted tracked path could be overwritten during that restore.
    git diff --no-renames --name-only --diff-filter=D -z HEAD -- | (
        while IFS= read -r -d '' path; do
            if [ -e "$path" ] || [ -L "$path" ]; then
                printf 'Local file or directory at deleted tracked path: %q\n' "$path"
                exit 1
            fi
            parent="$path"
            while [[ "$parent" == */* ]]; do
                parent=${parent%/*}
                if [ -L "$parent" ] || { [ -e "$parent" ] && [ ! -d "$parent" ]; }; then
                    printf 'Local file or symlink above deleted tracked path: %q\n' "$parent"
                    exit 1
                fi
            done
        done
    )
}

update_checkout() {
    local current branch target local_main state backup_id tracked_changes
    local launcher="UPDATE_VOLTMETER.sh" launcher_backup="" backup_template

    for state in MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD rebase-merge rebase-apply sequencer BISECT_START; do
        if [ -e "$(git rev-parse --git-path "$state")" ]; then
            UPDATE_MESSAGE="มีงาน Git ค้างอยู่ กรุณาแจ้งผู้ดูแล"
            return 1
        fi
    done

    git fetch --no-tags origin '+refs/heads/main:refs/remotes/origin/main' || {
        UPDATE_MESSAGE="ดาวน์โหลดโค้ดไม่สำเร็จ กรุณาตรวจสอบอินเทอร์เน็ตแล้วลองอีกครั้ง"
        return 1
    }
    target=$(git rev-parse --verify refs/remotes/origin/main) || return 1
    current=$(git rev-parse --verify HEAD) || return 1
    branch=$(git symbolic-ref --quiet --short HEAD) || branch=""

    if [ "$branch" = main ] && [ "$current" = "$target" ]; then
        UPDATE_MESSAGE="โปรแกรมใช้โค้ดล่าสุดแล้ว"
        return 0
    fi

    # Git can replace an empty directory even with --no-overwrite-ignore.
    git diff --no-renames --name-only --diff-filter=A -z "$current" "$target" -- | (
        while IFS= read -r -d '' path; do
            if [ -d "$path" ]; then
                printf 'The update would replace a local folder: %q\n' "$path"
                exit 1
            fi
        done
    ) || {
        UPDATE_MESSAGE="ตรวจสอบโฟลเดอร์ในเครื่องไม่ผ่าน กรุณาแจ้งผู้ดูแล"
        return 1
    }

    backup_id="$(date -u +%Y%m%dT%H%M%SZ)-$$"
    if local_main=$(git rev-parse --verify --quiet refs/heads/main) &&
       ! git merge-base --is-ancestor "$local_main" "$target"; then
        git branch "backup/voltmeter-main-$backup_id" "$local_main" || return 1
        printf 'Saved local main on backup/voltmeter-main-%s (%s)\n' "$backup_id" "$local_main"
        BACKUP_CREATED=1
    fi
    if [ -z "$branch" ] && ! git merge-base --is-ancestor "$current" "$target"; then
        git branch "backup/voltmeter-detached-$backup_id" "$current" || return 1
        printf 'Saved detached HEAD on backup/voltmeter-detached-%s (%s)\n' "$backup_id" "$current"
        BACKUP_CREATED=1
    fi

    tracked_changes=$(git status --porcelain --untracked-files=no) || return 1
    if [ -n "$tracked_changes" ]; then
        can_stash_tracked_changes || {
            UPDATE_MESSAGE="พบไฟล์ในเครื่องที่อาจถูกเขียนทับ กรุณาแจ้งผู้ดูแล"
            return 1
        }
        git -c submodule.recurse=false stash push -m "Voltmeter update $backup_id" || return 1
        BACKUP_CREATED=1
        git stash list -1 || return 1
    fi

    # An older checkout can receive this launcher as an untracked file first.
    if [ "${BASH_SOURCE[0]##*/}" = "$launcher" ] &&
       [ -f "$launcher" ] && [ ! -L "$launcher" ] &&
       ! git ls-files --error-unmatch -- "$launcher" >/dev/null 2>&1 &&
       [ "$(git cat-file -t "$target:$launcher" 2>/dev/null)" = blob ]; then
        backup_template=$(git rev-parse --git-path voltmeter-launcher-backup.XXXXXX) || return 1
        launcher_backup=$(mktemp -d "$backup_template") || return 1
        printf 'Saving supplied launcher to %s/%s\n' "$launcher_backup" "$launcher"
        mv -- "$launcher" "$launcher_backup/$launcher" || return 1
    fi

    # -B moves main only if checkout succeeds. Protect ignored local data too.
    git -c submodule.recurse=false checkout --no-overwrite-ignore -B main "$target" || {
        if [ -n "$launcher_backup" ]; then
            mv -n -- "$launcher_backup/$launcher" "$launcher" || true
        fi
        UPDATE_MESSAGE="สลับไปใช้โค้ดใหม่ไม่สำเร็จ กรุณาแจ้งผู้ดูแล"
        return 1
    }
    UPDATE_MESSAGE="อัปเดตสำเร็จ เปิดโปรแกรมด้วย RUN_VOLTMETER.sh ได้เลย"
}

main() {
    local project_dir git_root lock_file log_file status

    project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
    cd -- "$project_dir" || exit 1
    git_root=$(git rev-parse --show-toplevel 2>/dev/null) || git_root=""
    if [ "$git_root" != "$project_dir" ]; then
        report "กรุณาวางไฟล์อัปเดตไว้ในโฟลเดอร์โปรแกรมที่ติดตั้งด้วย Git"
        exit 1
    fi

    if command -v flock >/dev/null 2>&1; then
        lock_file=$(git rev-parse --git-path voltmeter-update.lock) || exit 1
        if ! exec 9>>"$lock_file" || ! flock -n 9; then
            report "กำลังอัปเดตอยู่ หรือเปิดไฟล์ล็อกไม่ได้"
            exit 1
        fi
    fi

    log_file="$project_dir/update.log"
    report "กำลังดาวน์โหลดและอัปเดตโค้ดโปรแกรม"
    status=0
    {
        printf '\n[%s] Updating from origin/main\n' "$(date '+%Y-%m-%d %H:%M:%S %z')"
        update_checkout
    } >>"$log_file" 2>&1 || status=$?

    if [ "$BACKUP_CREATED" -eq 1 ]; then
        UPDATE_MESSAGE="$UPDATE_MESSAGE งานในเครื่องถูกสำรองไว้ใน Git"
    fi
    if [ "$status" -ne 0 ]; then
        UPDATE_MESSAGE="${UPDATE_MESSAGE:-อัปเดตไม่สำเร็จ} ดูรายละเอียดใน update.log"
    fi
    report "$UPDATE_MESSAGE"
    exit "$status"
}

main
