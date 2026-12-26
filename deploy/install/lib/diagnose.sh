# shellcheck shell=bash
# The probable cause of a failure (ADR #554): the output of the step that failed, read against what
# has made installs fail before, each with what to do. The first cause that matches is said; none:
# the caller says to run again with --debug. Specific causes come first, then the appliance's own
# last error, then the symptoms and the generic ones (a pod that restarts, a timeout: they say
# little until nothing else explains them).

# One cause a line: an extended regular expression (any case) · the cause · what to do.
diag::_specific() {
  printf '%s\t%s\t%s\n' \
    'no space left on device' \
    'The disk is full.' \
    'Free space (df -h; docker system prune -f; journalctl --vacuum-size=500M), then run the installer again.' \
    'failed to find plugin .* in path|cni plugin not initialized|networkpluginnotready|network plugin is not ready' \
    "A node's container runtime has no working network add-on (CNI): no pod starts there." \
    'Install the network add-on (Calico, Cilium …) and check its pods on each node. Debian'"'"'s containerd looks for the plugins in /usr/lib/cni, the add-ons put them in /opt/cni/bin: set bin_dir = "/opt/cni/bin" in /etc/containerd/config.toml and restart containerd (docs/troubleshoot.md#kubernetes).' \
    'insufficient (cpu|memory)|0/[0-9]+ nodes are available' \
    'The node has less CPU or memory than the pods ask for.' \
    'Give this machine more (docs/install.md#sizing), or lower the sizes in values.yaml; `kubectl describe node` shows what is asked for.' \
    'oomkilled|out of memory|cannot allocate memory' \
    'A process ran out of memory.' \
    'Give this machine more memory (docs/install.md#sizing), then run the installer again.' \
    'x509: certificate signed by unknown authority|certificate verify failed|self[- ]signed certificate in certificate chain|unable to get local issuer certificate' \
    'A proxy or firewall that inspects TLS replaced the certificate of a site the installer downloads from.' \
    "Add that proxy's CA to this host (Debian, Ubuntu: /usr/local/share/ca-certificates, then update-ca-certificates; Fedora, RHEL: /etc/pki/ca-trust/source/anchors, then update-ca-trust), restart Docker, and run again." \
    "could not resolve host|temporary failure in name resolution|temporary failure resolving|no such host|name or service not known" \
    'This host cannot resolve names (DNS).' \
    'Check /etc/resolv.conf: `getent hosts github.com` must answer. Behind a proxy, set HTTPS_PROXY before running the installer.' \
    'toomanyrequests|pull rate limit|registry-1\.docker\.io.*429|429 too many requests' \
    "Docker Hub's rate limit for anonymous pulls was reached." \
    'Sign in (`docker login`: a free account has a higher limit), or wait, or give Docker a mirror ("registry-mirrors" in /etc/docker/daemon.json, then restart it), then run again.' \
    'cannot connect to the docker daemon|docker\.sock: connect: no such file' \
    'Docker is not running.' \
    'Start it: `sudo systemctl enable --now docker` (Alpine: `service docker start`), then run again.' \
    'permission denied while trying to connect to the docker' \
    'This user may not use Docker.' \
    'Run the installer as root (`curl … | sudo sh`).' \
    'address already in use|port is already allocated|bind: address' \
    'A port the appliance needs is already taken on this host.' \
    '`sudo ss -lntup` shows which program holds it (snmptrapd on UDP 162? `sudo systemctl disable --now snmptrapd`); stop it or choose another port.' \
    'pem lib|load_cert_chain|key values mismatch|no start line' \
    "The console's certificate or its key cannot be used (not PEM, or a key that is not the certificate's)." \
    'On the LAN, run the installer again: it makes a new certificate when the one there is not valid. With your own files, check them: `openssl x509 -in tls.crt -noout -subject -dates` and that the key is the one it was issued for.' \
    'is not a base64 secret key' \
    'The key files were made by an installer before 0.30 (ADR #553).' \
    'Run the current installer again: it makes them again and restarts the appliance.' \
    'imagepullbackoff|errimagepull|errimageneverpull' \
    "The cluster could not get the appliance's image." \
    'A release: every node must reach ghcr.io over HTTPS, or give --image from a registry it reaches. From the source on k3s: run the installer again (it builds the image and hands it to k3s).' \
    'ghcr\.io.*(i/o timeout|timeout|denied|unauthorized|connection refused|no such host|deadline exceeded)' \
    "This release's images could not be pulled from ghcr.io." \
    'This host must reach ghcr.io and pkg-containers.githubusercontent.com over HTTPS; behind a proxy, give it to Docker too (docs/troubleshoot.md#installing). Or build them here: --build.' \
    'deb\.debian\.org|security\.debian\.org' \
    "The image's build could not reach Debian's package mirror (deb.debian.org)." \
    'This host must reach deb.debian.org over HTTPS; behind a proxy, give it to Docker too (docs/troubleshoot.md#installing).' \
    'dl-cdn\.alpinelinux\.org|apkindex' \
    "The database image's build could not reach Alpine's package mirror (dl-cdn.alpinelinux.org)." \
    'This host must reach dl-cdn.alpinelinux.org over HTTPS; behind a proxy, give it to Docker too (docs/troubleshoot.md#installing).' \
    'no matching distribution found|could not find a version that satisfies' \
    "The image's build could not reach the Python packages (pypi.org)." \
    'This host must reach pypi.org and files.pythonhosted.org; behind a proxy, give it to Docker too (docs/troubleshoot.md#installing).' \
    'could not get lock /var/lib/dpkg|dpkg was interrupted' \
    'Another package installation is running (often the automatic updates).' \
    'Wait for it to finish (`ps aux | grep -E "apt|dpkg"`), or `sudo dpkg --configure -a`, then run again.' \
    'node password rejected|duplicate hostname' \
    "Another node of this cluster already has this host's name." \
    'Give this host a name of its own (`sudo hostnamectl set-hostname noc-2`) and run again. If it joined before under that name: `sudo k3s kubectl delete node NAME` on the first server (ADR #557).' \
    'token ca hash does not match|failed to validate token|invalid bootstrap token|token is not valid' \
    "The join token does not match this cluster's." \
    'Copy it again from `sudo netcorenoc nodes add` on the first server, then run this again.' \
    'etcd cluster join failed|failed to get etcd member list|context deadline exceeded.*2380|dial tcp [0-9.]+:2380' \
    "This server could not join etcd: TCP 2379-2380 between the servers is closed, or a member of its name was left by an earlier try." \
    'Run the installer on the first server again (it opens its firewall), check `nc -zv FIRST 2380` from here, and run this again (docs/install.md#three-servers).' \
    'job for k3s\.service failed|k3s\.service: (main process exited|failed)' \
    'k3s did not start.' \
    'Its reason is in its own log: `sudo journalctl -u k3s -n 100 --no-pager`.' \
    'cgroup v1|fail-cgroupv1' \
    'This kernel runs cgroup v1, which k3s no longer supports.' \
    'Boot with cgroup v2 (a current distribution has it by default; on older ones the kernel parameter systemd.unified_cgroup_hierarchy=1).' \
    'pre-upgrade hooks failed' \
    'An earlier attempt left a release whose database never came up.' \
    'Run the current installer again: it settles that release first (ADR #553).' \
    '(admission webhook|failed calling webhook).*(connection refused|no endpoints available|context deadline exceeded|no route to host|i/o timeout)' \
    "An operator's webhook could not be reached: not ready yet, or the control plane cannot reach pods on other nodes." \
    'Wait a minute and run the installer again (what was done is kept). If it repeats, the pod network between the nodes is broken: the network add-on'"'"'s pods (`kubectl -n kube-system get pods -o wide`) and its log say why (docs/troubleshoot.md#kubernetes).' \
    'exec format error' \
    "An image was built for another processor (amd64 or arm64)." \
    'Use an image for this machine (uname -m), or build it here (the installer does when --image is a local name).'
}

diag::_generic() {
  printf '%s\t%s\t%s\n' \
    'crashloopbackoff|back-off restarting failed container' \
    'The appliance starts and stops again.' \
    'Its own reason is in its log: `sudo netcorenoc logs` (the previous start: kubectl -n netcorenoc logs netcorenoc-0 --previous).' \
    'is unhealthy|dependency failed to start' \
    'A container did not become healthy.' \
    '`sudo netcorenoc status` shows which; `docker compose logs <name>` says why.' \
    'http 403|403 forbidden' \
    'A download was refused (HTTP 403): a proxy or firewall in front of this host blocks the site.' \
    'Allow the site named in the last lines below, or ask whoever runs the proxy to (docs/install.md lists the sites the installer reaches).' \
    'connection timed out|i/o timeout|network is unreachable|failed to connect to|connection reset by peer' \
    'A download was cut off or blocked.' \
    'This host must reach github.com, objects.githubusercontent.com, registry-1.docker.io and pypi.org over HTTPS: check the firewall, or set HTTPS_PROXY before running the installer.' \
    'context deadline exceeded|timed out waiting for the condition' \
    'A step did not finish in time: a slow host, a slow network, or a pod that does not come up.' \
    'Run the installer again (what was done is kept); if it repeats, --debug shows what was not ready.'
}

# diag::_match TABLE TEXT — the first line of TABLE whose expression matches TEXT.
diag::_match() {
  local re cause fix
  while IFS=$'\t' read -r re cause fix; do
    if grep -qiE -- "$re" <<<"$2"; then
      printf '  Probable cause: %s\n  What to do:     %s\n' "$cause" "$fix"
      return 0
    fi
  done < <("$1")
  return 1
}

# diag::cause — stdin: what the step printed. Prints the probable cause and what to do; false
# when nothing explains it.
diag::cause() {
  local text message
  text=$(cat)
  [ -n "$text" ] || return 1
  diag::_match diag::_specific "$text" && return 0
  # The appliance's own words, the last error it wrote: its JSON log (the chart's), or its plain
  # one (Compose's: "2026-12-20 12:00:00,123 ERROR message").
  message=$( { grep -oE '"level": ?"(ERROR|CRITICAL)"[^}]*"message": ?"[^"]*' <<<"$text" |
    sed -E 's/.*"message": ?"//'
    grep -oE '[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9:,.]+ (ERROR|CRITICAL) .*' <<<"$text" |
      sed -E 's/^[^ ]+ [^ ]+ [A-Z]+ //'; } | tail -n 1 | cut -c1-240 || true)
  # Or the exception a Python traceback ended with.
  if [ -z "$message" ] && grep -q 'Traceback (most recent call last)' <<<"$text"; then
    message=$(grep -oE '^[A-Za-z_][A-Za-z0-9_.]*(Error|Exception|Exit)(: .*)?$' <<<"$text" | tail -n 1 |
      cut -c1-240 || true)
  fi
  if [ -n "$message" ]; then
    printf '  Probable cause: the appliance stopped with: %s\n  What to do:     docs/troubleshoot.md looks this message up; `sudo netcorenoc logs` has the rest.\n' "$message"
    return 0
  fi
  diag::_match diag::_generic "$text"
}
