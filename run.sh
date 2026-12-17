#!/usr/bin/env bash
# Run only in a disposable Linux VM as an ordinary user.
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID != 0 ]] || exit 2
export LAB=$(mktemp -d /tmp/dc-lab.XXXXXXXX)
echo "Temporary data: $LAB"
mkdir -p results
cleanup(){
 for n in 3 2 1; do
   mariadb-admin --no-defaults --socket="$LAB/$n.sock" -u"$(id -un)" shutdown 2>/dev/null || true
 done
}
trap cleanup EXIT
for n in 1 2 3; do
 d=$LAB/data$n
 mkdir "$d"
 mariadb-install-db --no-defaults --datadir="$d" --auth-root-authentication-method=socket --skip-test-db >"$LAB/install$n.log" 2>&1
 cat >"$LAB/$n.cnf" <<CONF
[mysqld]
datadir=$d
socket=$LAB/$n.sock
pid-file=$LAB/$n.pid
log-error=$LAB/$n.log
bind-address=127.0.0.1
port=1330$n
server-id=$n
innodb-buffer-pool-size=96M
binlog-format=ROW
default-storage-engine=InnoDB
innodb-autoinc-lock-mode=2
wsrep_on=ON
wsrep_provider=/usr/lib/galera/libgalera_smm.so
wsrep_cluster_name=lab_${LAB##*.}
wsrep_cluster_address=gcomm://127.0.0.1:14561,127.0.0.1:14562,127.0.0.1:14563
wsrep_node_name=node$n
wsrep_node_address=127.0.0.1:1456$n
wsrep_provider_options="gmcast.listen_addr=tcp://127.0.0.1:1456$n;ist.recv_addr=127.0.0.1:1466$n;gcache.size=32M"
wsrep_sst_method=rsync
wsrep_sst_receive_address=127.0.0.1:1444$n
CONF
done
/usr/bin/python3 verify.py | tee results/report.txt
