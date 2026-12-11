#!/usr/bin/env bash
# Regenerate the real ORCA test fixtures. Usage: bash tests/jobs/run_jobs.sh [case ...]
# Set ORCA to the full path of the orca binary (required for parallel runs).
set -u
ORCA=${ORCA:-$(command -v orca)}
HERE=$(cd "$(dirname "$0")" && pwd)
CASES=${*:-"sp_dft sp_dlpno opt freq freq_only optts_freq neb_ts neb_ci scan scants failed irc"}
run() {  # run <case>: runs the single .inp in that directory
    local d="$HERE/$1"; local inp; inp=$(cd "$d" && ls *.inp | head -1)
    echo "== $1 ($inp)"
    (cd "$d" && "$ORCA" "$inp" > "${inp%.inp}.out" 2>&1)
    # keep only fixtures: remove ORCA scratch/binary files
    find "$d" -maxdepth 1 -type f ! -name '*.inp' ! -name '*.xyz' ! -name '*.out' ! -name '*.interp' -delete
    find "$d" -maxdepth 1 -type f \( -name '*_trj.xyz' -o -name '*_im*' -o -name '*.allxyz' -o -name 'orcastatus_*' \) -delete
}
for c in $CASES; do
    if [ "$c" = irc ]; then  # IRC starts from the converged TS
        cp "$HERE/optts_freq/ts.xyz" "$HERE/irc/ts.xyz"
    fi
    run "$c"
done
