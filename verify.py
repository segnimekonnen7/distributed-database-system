import getpass, os, subprocess, time, statistics, hashlib, json
import pymysql
from pathlib import Path
root=Path(os.environ['LAB'])
nodes={}
def start(n,bootstrap=False):
    nodes[n]=subprocess.Popen(['/usr/sbin/mariadbd',f'--defaults-file={root}/{n}.cnf']+(['--wsrep-new-cluster'] if bootstrap else []))
def connect(n):
    return pymysql.connect(unix_socket=f'{root}/{n}.sock',user=getpass.getuser(),autocommit=True,read_timeout=30)
def query(n,sql):
    with connect(n) as db, db.cursor() as cur:
        cur.execute('SET SESSION wsrep_sync_wait=1')
        cur.execute(sql)
        return cur.fetchall()
def wait(count):
    for _ in range(150):
        try:
            for n in range(1,count+1):
                if nodes[n].poll() is not None: raise RuntimeError((root/f'{n}.log').read_text()[-1200:])
                status=dict(query(n,"SHOW GLOBAL STATUS WHERE Variable_name IN ('wsrep_cluster_size','wsrep_local_state_comment','wsrep_cluster_status','wsrep_ready')"))
                if [status[k] for k in ('wsrep_cluster_size','wsrep_local_state_comment','wsrep_cluster_status','wsrep_ready')]!=[str(count),'Synced','Primary','ON']:break
            else:
                print(count,'synced nodes in primary component',flush=True)
                return
        except pymysql.Error: pass
        time.sleep(.5)
    raise TimeoutError('cluster did not converge')
for i in (1,2,3):
    start(i,i==1)
    wait(i)
print(query(1,'SELECT VERSION()'))
subprocess.run(['mariadb','--no-defaults',f'--socket={root}/1.sock'],stdin=open('schema.sql'),check=True)
for i in (1,2,3):
    query(i,f"INSERT INTO ops.probe VALUES ({i},'node {i}')")
def verify(count,total):
    rows=[query(i,'SELECT * FROM ops.probe ORDER BY id') for i in range(1,count+1)]
    assert all(r==rows[0] and len(r)==total for r in rows)
    print('Matched on',count,'nodes:',rows[0],flush=True)
verify(3,3)
nodes[3].terminate()
nodes[3].wait(timeout=60)
wait(2)
query(1,"INSERT INTO ops.probe VALUES (4,'during outage')")
verify(2,4)
start(3)
wait(3)
verify(3,4)
for j in range(10):
    query(1,f"""INSERT INTO ops.usage_record SELECT seq+{j*10000},1+seq%3,1+seq%1000,
    DATE_ADD('2025-01-01', INTERVAL ((seq*17+{j*29})%365) DAY),1+seq%24,2.50+seq%11 FROM ops.seq_1_to_10000""")
assert query(1,"CALL ops.invoice(1,'2025-01-01','2026-01-01')")
digests=[]
for i in (1,2,3):
    rows=query(i,'SELECT * FROM ops.usage_record ORDER BY id')
    assert len(rows)==100000
    digests.append(hashlib.sha256(repr(rows).encode()).hexdigest())
assert len(set(digests))==1
print('100000 usage rows on each node, matching SHA-256:',digests[0],flush=True)
reports={
 'Daily revenue':"SELECT SUM(hours_used*rate_usd) FROM usage_record WHERE billed_on='2025-06-15'",
 'Site revenue':"SELECT SUM(hours_used*rate_usd) FROM usage_record WHERE site_id=2 AND billed_on BETWEEN '2025-06-01' AND '2025-06-07'",
 'Customer hours':"SELECT SUM(hours_used) FROM usage_record WHERE customer_id=42 AND billed_on BETWEEN '2025-01-01' AND '2025-03-31'"}
indexes='ALTER TABLE usage_record ADD INDEX day_cost(billed_on,hours_used,rate_usd), ADD INDEX site_cost(site_id,billed_on,hours_used,rate_usd), ADD INDEX client_hours(customer_id,billed_on,hours_used)'
data={}
with connect(1) as db,db.cursor() as c:
    c.execute('USE ops')
    c.execute('SET SESSION query_cache_type=OFF')
    for phase in ('baseline','indexed'):
        if phase=='indexed': c.execute(indexes)
        c.execute('ANALYZE TABLE usage_record')
        for name,sql in reports.items():
            c.execute('EXPLAIN '+sql)
            plan=[dict(zip([x[0] for x in c.description],r)) for r in c.fetchall()]
            times=[]
            for run in range(23):
                begin=time.perf_counter_ns()
                c.execute(sql)
                value=c.fetchall()
                elapsed=(time.perf_counter_ns()-begin)/1e6
                if run>=2: times.append(elapsed)
            record=data.setdefault(name,dict(sql=sql,result=str(value)))
            assert record['result']==str(value) and value[0][0] is not None
            record[phase]=dict(plan=plan,ms=times,median_ms=statistics.median(times))
            print(phase,name,'median ms',statistics.median(times),plan[0]['key'],flush=True)
Path('results/measurements.json').write_text(json.dumps(data,indent=2,default=str))
print('PASS: replication, single-node removal and recovery, invoice call and query equivalence')
