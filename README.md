# Data center billing on MariaDB Galera

Can a billing service keep recording usage when a database node goes offline? This reproducible lab tests multi-primary replication and benchmarks three reporting queries on 100,000 synthetic records. Los Angeles, Tokyo and Buenos Aires are customer site labels. All three servers run on one Ubuntu VM over loopback.

## Architecture

```mermaid
flowchart TB
  T[Python verification client] -->|writes and reports| A[MariaDB 1]
  T -->|write and verify| B[MariaDB 2]
  T -->|stop and rejoin| C[MariaDB 3]
  A <-->|Galera| B
  B <-->|Galera| C
  C <-->|Galera| A
```

[Schema and invoice procedure](schema.sql) · [Cluster setup](run.sh) · [Test and benchmark code](verify.py) · [Test output](results/report.txt) · [Execution plans and raw timings](results/measurements.json)

## Run locally

Use a fresh, disposable Ubuntu 24.04 VM with 2 vCPUs, 3 GiB RAM and 12 GiB disk. Run the script as an ordinary user with a local account. It generates separate temporary data directories and socket-authenticated databases. No connection to a pre-existing database is required.

```bash
sudo apt-get update
sudo apt-get install -y mariadb-server galera-4 rsync python3-pymysql
bash run.sh
```

Each run replaces the local results files. Look for PASS at the end. Only run one copy at a time. Keep ports 13301–13303, 14441–14443, 14561–14563 and 14661–14663 available locally. The script asks its three instances to shut down on exit. Logs and data stay under the printed temporary path until the VM is discarded. Use a private VM because the Galera state transfer is unencrypted.

## Schema and correctness

Each usage record references one customer and one site. Its date, hours and billed rate capture the charge at the time of service. Foreign keys reject unknown references. CHECK constraints restrict hours to 1–24 and require positive rates. The invoice procedure rejects reversed or empty periods and calculates charges per customer and site with an exclusive end date.

1. Wait for each node to report Synced, Ready and Primary. Write a unique marker on each node and compare all three copies.
2. Gracefully stop node 3. Confirm a two-node primary component, write on node 1 and read the same markers on both survivors.
3. Restart node 3, wait for synchronization and verify that it received the missing write.
4. Insert ten batches of 10,000 rows, call the invoice procedure and compare SHA-256 hashes of ordered usage rows on all nodes.

This checks continued writes after a controlled shutdown. It does not measure downtime, crash recovery, client rerouting or resilience to loss of the VM.

## Reporting benchmarks

MariaDB 10.11.14 on ARM64 Ubuntu 24.04. Two warmups, then 21 timed executions per query per phase on node 1 with the query cache disabled. Values include local socket round trips and fetching the result. The baseline retains primary and foreign key indexes. The second phase adds three covering indexes. All three reports returned identical values before and after indexing.

| Report | Baseline median | Indexed median | Index used after tuning |
|---|---:|---:|---|
| Daily revenue | 11.111 ms | 0.123 ms | day_cost |
| Site revenue over seven days | 11.987 ms | 0.232 ms | site_cost |
| Customer hours over one quarter | 0.203 ms | 0.075 ms | client_hours |

EXPLAIN showed full scans for the first two reports and a customer key lookup for the third before tuning. The new indexes combine filters with the numeric fields needed by each aggregate. They consume additional storage and can slow writes. These are warm, single-client lab results. Timing varies by hardware, cache state and data distribution.
