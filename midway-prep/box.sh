#!/bin/bash
# box.sh [--net] COMMAND: the Midway tools, able to read the map and write this folder, and nothing else of the home folder
M="$(cd "$(dirname "$0")" && pwd)"; A="$(dirname "$M")"; net=(); [ "$1" = --net ] && { net=(--share-net --ro-bind /etc/resolv.conf /etc/resolv.conf --ro-bind /etc/ssl /etc/ssl --ro-bind /etc/ca-certificates /etc/ca-certificates); shift; }
exec bwrap --unshare-all "${net[@]}" --die-with-parent --new-session --cap-drop ALL --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 --ro-bind /etc/alternatives /etc/alternatives --proc /proc --dev /dev --tmpfs /tmp --tmpfs /home --bind $M $M --ro-bind $A/web/public $A/web/public --chdir $M --clearenv --setenv PATH $M/venv/bin:/usr/bin:/bin --setenv HOME $M/tmp "$@"
