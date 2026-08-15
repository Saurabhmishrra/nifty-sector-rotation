#!/bin/sh
# Rewrite commit author/committer identity across all branch history.
#
#   ./scripts/rewrite_identity.sh <new-email> [new-name]
#
# Why: author metadata can expose a personal address or local machine name.
# This rewrites every commit on every local branch to one public identity.
#
# Run this BEFORE the first push. Afterwards it means force-pushing over
# history others may already have cloned.
#
# Every commit SHA changes. The pre-rewrite state is saved under
# refs/backup/pre-identity-rewrite — deliberately NOT a normal branch, because
# `git filter-branch -- --all` would rewrite a branch too (losing the backup),
# and a leftover branch holding the old identity would push the leak anyway.
set -e
cd "$(dirname "$0")/.."

NEW_EMAIL="$1"
NEW_NAME="${2:-Saurabh M}"
BACKUP_REF="refs/backup/pre-identity-rewrite"

if [ -z "$NEW_EMAIL" ]; then
    echo "usage: $0 <new-email> [new-name]" >&2
    echo "  e.g. $0 12345+yourname@users.noreply.github.com" >&2
    exit 2
fi

if [ -n "$(git status --porcelain)" ]; then
    echo "working tree is dirty — commit or stash first" >&2
    exit 1
fi

git update-ref "$BACKUP_REF" HEAD
echo "backup saved at $BACKUP_REF ($(git rev-parse --short HEAD))"

# Keep the helper's current sanitised text in every revision where it exists.
# Rewriting metadata alone is insufficient if an older helper embedded the
# retired identity as a file literal: that blob would still be public.
CLEAN_SCRIPT=$(mktemp)
cp scripts/rewrite_identity.sh "$CLEAN_SCRIPT"
trap 'rm -f "$CLEAN_SCRIPT"' EXIT HUP INT TERM

# --branches, not --all: refs/backup and refs/original must stay untouched.
export FILTER_NEW_EMAIL="$NEW_EMAIL" FILTER_NEW_NAME="$NEW_NAME"
export FILTER_CLEAN_SCRIPT="$CLEAN_SCRIPT"
FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch -f --env-filter '
export GIT_AUTHOR_EMAIL="$FILTER_NEW_EMAIL"
export GIT_AUTHOR_NAME="$FILTER_NEW_NAME"
export GIT_COMMITTER_EMAIL="$FILTER_NEW_EMAIL"
export GIT_COMMITTER_NAME="$FILTER_NEW_NAME"
' --tree-filter '
if [ -f scripts/rewrite_identity.sh ]; then
    cp "$FILTER_CLEAN_SCRIPT" scripts/rewrite_identity.sh
fi
' --tag-name-filter cat -- --branches
unset FILTER_NEW_EMAIL FILTER_NEW_NAME FILTER_CLEAN_SCRIPT

git config user.name "$NEW_NAME"
git config user.email "$NEW_EMAIL"

echo
echo "=== identities on the branches that would be pushed ==="
git log --branches --format='%an <%ae>%n%cn <%ce>' | sort -u

MISMATCHED=$(git log --branches --format='%ae%n%ce' \
    | awk -v wanted="$NEW_EMAIL" '$0 != wanted { count++ } END { print count + 0 }')
echo
if [ "$MISMATCHED" -eq 0 ]; then
    echo "OK: every branch commit uses the requested public email."
else
    echo "FAIL: $MISMATCHED identity fields still use another email." >&2
    exit 1
fi

cat <<EOM

Future commits will use: $NEW_NAME <$NEW_EMAIL>  (set in this repo's config)

To undo:      git reset --hard $BACKUP_REF
To finalise:  git update-ref -d $BACKUP_REF && \\
              rm -rf .git/refs/original && \\
              git reflog expire --expire=now --all && \\
              git gc --prune=now --aggressive

Finalising discards the old objects for good. Do it once you're satisfied —
until then the old history is still recoverable from $BACKUP_REF.
EOM
