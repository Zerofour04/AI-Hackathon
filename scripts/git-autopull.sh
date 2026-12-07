#!/bin/sh
# Keep a team checkout current from cron, on Linux and macOS (POSIX sh, no GNU-only tools).
# A pass fetches, then fast-forwards the checked-out branch to its upstream, like
# "git pull --ff-only". It prints only events: a pull, a failed fetch or a refused pull.
#
#   git-autopull.sh [REPO]          run one pass in REPO (default: the current directory)
#   git-autopull.sh install [REPO]  add a cron line that runs a pass for REPO every 5 minutes
#
# It never commits, pushes, stashes, rebases or resets. Git refuses a fast-forward that would
# change a locally modified, untracked or ignored file; then nothing changes.
# To stop: crontab -e and delete the line.

# Print the arguments as one line after a timestamp.
stamp() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }

# Run one pass in repo $1: fetch, then fast-forward the current branch if git finds it safe.
pull_once() {
	cd "${1:-.}" || exit 1
	export GIT_TERMINAL_PROMPT=0
	# No lock, no timeout: stock macOS lacks flock and timeout, and a lock without a timeout lets
	# one hung fetch block every later tick. Git's own lock files keep parallel runs safe.
	git fetch --quiet --prune || { stamp "fetch failed"; exit 1; }
	branch=$(git symbolic-ref --quiet --short HEAD) || exit 0
	up=$(git rev-parse --quiet --verify '@{u}' 2>/dev/null) || exit 0
	git merge-base --is-ancestor "$up" HEAD && exit 0
	old=$(git rev-parse --short HEAD)
	# Without --no-overwrite-ignore, git replaces a locally ignored file (such as .env)
	# that the incoming commits start to track. Without advice.diverging=false, a diverged
	# branch logs git's hint block on every tick.
	git -c advice.diverging=false merge --quiet --ff-only --no-overwrite-ignore "$up" ||
		{ stamp "pull of $branch refused, nothing changed"; exit 1; }
	stamp "pulled $branch $old..$(git rev-parse --short HEAD)"
	git --no-pager log --oneline --no-decorate "$old..HEAD"
}

# Add or replace the cron line that runs a pass for repo $1 every 5 minutes, and print it.
install_cron() {
	script=$(CDPATH='' cd "$(dirname "$0")" && pwd -P)/$(basename "$0")
	repo=$(git -C "${1:-.}" rev-parse --show-toplevel) || exit 1
	log=$HOME/.cache/git-autopull/$(basename "$repo").log
	# cron turns % into a newline, and ' would end the quoting in the line.
	case $script$repo$log in
	*%* | *\'*) printf '%s\n' "git-autopull: a path contains % or ': $script $repo $log" >&2; exit 1 ;;
	esac
	mkdir -p "$(dirname "$log")" || exit 1
	key="/bin/sh '$script' '$repo'"
	line="*/5 * * * * $key >> '$log' 2>&1"
	# crontab -l also fails when no table exists yet. Only that failure counts as an empty
	# table: after any other error, "crontab -" would replace the whole table.
	table=$(crontab -l 2>&1) || case $table in
	*"no crontab"*) table= ;;
	*) printf '%s\n' "$table" >&2; exit 1 ;;
	esac
	{ [ -z "$table" ] || printf '%s\n' "$table" | grep -vF "$key"; printf '%s\n' "$line"; } |
		crontab - || exit 1
	printf '%s\n' "$line"
}

# A pull can replace this file while it runs: dispatch on the last line and exit, so sh never
# reads past it.
if [ "$1" = install ]; then shift; install_cron "$@"; else pull_once "$@"; fi; exit
