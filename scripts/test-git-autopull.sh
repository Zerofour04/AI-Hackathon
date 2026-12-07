#!/bin/sh
# Tests for git-autopull.sh on throwaway repos: a bare remote, a teammate clone that pushes, and
# the clone under test. Prints one PASS or FAIL line per case; exits 1 if a case fails.
# SH sets the shell that runs the script under test, e.g. SH='bash --posix' (default: /bin/sh).
# A stub crontab first on PATH keeps the real crontab untouched.
# shellcheck disable=SC2319 # check takes the status of the assertions just before it, on purpose.

SH=${SH:-/bin/sh}
script=$(CDPATH='' cd "$(dirname "$0")" && pwd -P)/git-autopull.sh
# Physical path: on macOS the temp dir is behind a symlink, and git reports physical paths.
tmp=$(mktemp -d) && tmp=$(cd "$tmp" && pwd -P) || exit 1
trap 'rm -rf "$tmp"' EXIT
# Keep the user's and the system git config out; git also reads $XDG_CONFIG_HOME/git/config.
HOME=$tmp/home GIT_CONFIG_NOSYSTEM=1 PATH=$tmp/bin:$PATH STUB_CRONTAB=$tmp/crontab
export HOME GIT_CONFIG_NOSYSTEM PATH STUB_CRONTAB
unset XDG_CONFIG_HOME
mkdir "$HOME" "$tmp/bin"
cat > "$tmp/bin/crontab" <<'EOF'
#!/bin/sh
# Like the real crontab, read stdin to the end first, so "crontab -l | ... | crontab -" works.
case $1 in
-l) [ -z "$STUB_CRONTAB_FAIL" ] || { echo "crontab: permission denied" >&2; exit 1; }
	cat "$STUB_CRONTAB" 2>/dev/null || { echo "no crontab for test" >&2; exit 1; } ;;
-) cat > "$STUB_CRONTAB.new" && mv "$STUB_CRONTAB.new" "$STUB_CRONTAB" ;;
*) exit 2 ;;
esac
EOF
chmod +x "$tmp/bin/crontab"
[ -x "$tmp/bin/crontab" ] && [ "$(command -v crontab)" = "$tmp/bin/crontab" ] ||
	{ echo "stub crontab is not first on PATH" >&2; exit 1; }
git config --global user.name Test
git config --global user.email test@example.com
ts='[0-9]\{4\}-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'
n=0 failed=0

# Start a case: a bare remote with one commit, a teammate clone ($mate), the clone under test ($me).
fresh() {
	n=$((n + 1))
	remote=$tmp/$n/remote.git mate=$tmp/$n/mate me=$tmp/$n/me
	git init --quiet -b main "$mate"
	mkdir "$mate/scripts"
	cp "$script" "$mate/scripts/"
	for f in a b c; do echo one > "$mate/$f.txt"; done
	git -C "$mate" add .
	git -C "$mate" commit --quiet -m init
	git clone --quiet --bare "$mate" "$remote"
	git clone --quiet "$remote" "$me"
}

# Commit file $1 with content $2 in the teammate clone and push it to the remote.
push_change() {
	printf '%s\n' "$2" > "$mate/$1"
	git -C "$mate" add "$1"
	git -C "$mate" commit --quiet -m "change $1"
	git -C "$mate" push --quiet "$remote" main
}

# Print the commit at HEAD of repo $1.
rev() { git -C "$1" rev-parse HEAD; }

# Run $SH with the arguments; keep the output in $out and the exit code in $rc.
run() {
	# shellcheck disable=SC2086 # SH can hold flags, e.g. 'bash --posix'.
	out=$($SH "$@" 2>&1)
	rc=$?
}

# True if $out is exactly the "pulled" line from commit $1 to HEAD, then the log line of subject $2.
pulled() {
	o=$(git -C "$me" rev-parse --short "$1") h=$(git -C "$me" rev-parse --short HEAD)
	[ "$(printf '%s\n' "$out" | sed "1s/^$ts //")" = "pulled main $o..$h
$h $2" ]
}

# Print PASS or FAIL for the case named $2, from the status $1 of its checks.
check() {
	if [ "$1" = 0 ]; then echo "PASS $2"; else echo "FAIL $2 (exit $rc): $out"; failed=1; fi
}

# 1. Nothing new: no output, HEAD stays.
fresh; old=$(rev "$me")
run "$script" "$me"
[ "$rc" = 0 ] && [ -z "$out" ] && [ "$(rev "$me")" = "$old" ]
check $? "1 nothing new"

# 2. Clean and behind: fast-forward to the remote tip; print the pull and the new commit.
fresh; old=$(rev "$me"); push_change a.txt two
run "$script" "$me"
[ "$rc" = 0 ] && [ "$(rev "$me")" = "$(rev "$remote")" ] && pulled "$old" "change a.txt"
check $? "2 clean and behind"

# 3. One unstaged and one staged edit to files that the pull does not touch: pulled, both kept.
fresh; old=$(rev "$me"); push_change a.txt two
echo mine > "$me/b.txt"; echo staged > "$me/c.txt"; git -C "$me" add c.txt
run "$script" "$me"
[ "$rc" = 0 ] && [ "$(rev "$me")" = "$(rev "$remote")" ] && pulled "$old" "change a.txt" &&
	[ "$(cat "$me/b.txt")" = mine ] && [ "$(git -C "$me" diff --name-only)" = b.txt ] &&
	[ "$(cat "$me/c.txt")" = staged ] && [ "$(git -C "$me" diff --cached --name-only)" = c.txt ]
check $? "3 local edits kept"

# 4. Local edit to the file that the incoming commit changes: refused, nothing changes.
fresh; old=$(rev "$me"); push_change a.txt two; echo mine > "$me/a.txt"
run "$script" "$me"
[ "$rc" = 1 ] && [ "$(rev "$me")" = "$old" ] && [ "$(cat "$me/a.txt")" = mine ]
check $? "4 overlapping edit refused"

# 5. Locally ignored file that the incoming commit starts to track: refused, local copy kept.
# Control: a plain fast-forward replaces the file, so the refusal comes from --no-overwrite-ignore.
fresh; old=$(rev "$me"); push_change .env remote
echo .env >> "$me/.git/info/exclude"; echo local > "$me/.env"
run "$script" "$me"
[ "$rc" = 1 ] && [ "$(rev "$me")" = "$old" ] && [ "$(cat "$me/.env")" = local ] &&
	git -C "$me" merge --quiet --ff-only '@{u}' && [ "$(cat "$me/.env")" = remote ]
check $? "5 ignored file kept"

# 6. Diverged, one local and one new remote commit: refused, HEAD stays.
fresh; push_change a.txt two
echo mine > "$me/b.txt"; git -C "$me" commit --quiet -am local; old=$(rev "$me")
run "$script" "$me"
[ "$rc" = 1 ] && [ "$(rev "$me")" = "$old" ]
check $? "6 diverged refused"

# 7. Detached HEAD, then a branch without upstream, while the remote has a new commit:
# no output, HEAD stays.
fresh; old=$(rev "$me"); push_change a.txt two
git -C "$me" checkout --quiet --detach
run "$script" "$me"
[ "$rc" = 0 ] && [ -z "$out" ] && [ "$(rev "$me")" = "$old" ] &&
	git -C "$me" checkout --quiet -b solo && run "$script" "$me" &&
	[ "$rc" = 0 ] && [ -z "$out" ] && [ "$(rev "$me")" = "$old" ]
check $? "7 detached HEAD and no upstream"

# 8. Self-update: the committed copy of the script pulls a commit that changes that copy.
fresh; old=$(rev "$me"); push_change scripts/git-autopull.sh "$(cat "$script"; echo '# changed')"
run "$me/scripts/git-autopull.sh" "$me"
[ "$rc" = 0 ] && [ "$(rev "$me")" = "$(rev "$remote")" ] &&
	pulled "$old" "change scripts/git-autopull.sh"
check $? "8 self-update"

# 9. Cron-like environment: only HOME and a minimal PATH.
fresh; old=$(rev "$me"); push_change a.txt two
# shellcheck disable=SC2086 # SH can hold flags, e.g. 'bash --posix'.
out=$(env -i HOME="$HOME" PATH=/usr/bin:/bin $SH "$script" "$me" 2>&1); rc=$?
[ "$rc" = 0 ] && [ "$(rev "$me")" = "$(rev "$remote")" ] && pulled "$old" "change a.txt"
check $? "9 cron environment"

# 10. install into an empty table, then again after other lines were added: the other lines stay
# byte for byte and the own line exists once, in the documented format. A path with % is refused.
fresh
line="*/5 * * * * /bin/sh '$script' '$me' >> '$HOME/.cache/git-autopull/me.log' 2>&1"
printf '%s\n' '# keep' '0 3 * * * echo 100% > /dev/null' \
	"*/5 * * * * /bin/sh '$script' '${me}2'" > "$tmp/others"
run "$script" install "$me"
# shellcheck disable=SC2333 # run sets rc again between the checks.
[ "$rc" = 0 ] && [ "$out" = "$line" ] && [ -d "$HOME/.cache/git-autopull" ] &&
	printf '%s\n' "$line" | cmp -s - "$STUB_CRONTAB" &&
	cat "$tmp/others" >> "$STUB_CRONTAB" && run "$script" install "$me" && [ "$rc" = 0 ] &&
	{ cat "$tmp/others"; printf '%s\n' "$line"; } | cmp -s - "$STUB_CRONTAB" &&
	cp "$STUB_CRONTAB" "$tmp/before" && git clone --quiet "$remote" "$tmp/$n/50%" &&
	run "$script" install "$tmp/$n/50%" && [ "$rc" = 1 ] && cmp -s "$tmp/before" "$STUB_CRONTAB"
check $? "10 install"

# 11. crontab -l fails for a reason other than a missing table: install refuses, the table stays.
fresh; echo '# keep' > "$STUB_CRONTAB"; cp "$STUB_CRONTAB" "$tmp/before"
export STUB_CRONTAB_FAIL=1
run "$script" install "$me"
unset STUB_CRONTAB_FAIL
[ "$rc" = 1 ] && cmp -s "$tmp/before" "$STUB_CRONTAB"
check $? "11 unreadable table refused"

exit $failed
