import argparse, collections, copy, fcntl, json, math, os, re, statistics, subprocess, sys, time
from pathlib import Path
from probe import sql, walk, HOST_ID
STATE=Path('/var/lib/ne8k-vlan-monitor/state.json')
ROOT='1.3.6.1.4.1.2011.5.2.1.'
TYPES={7:'PPPoE',8:'PPPoE',29:'PPPoE',30:'PPPoE',12:'IPoE',16:'IPoE',31:'IPoE'}

def advance(previous, counts, now):
    state=copy.deepcopy(previous)
    groups=state.setdefault('groups',{})
    gap=now-state.get('last_valid',now)>150
    for key in sorted(set(groups)|set(counts)):
        count=counts.get(key,0)
        g=groups.setdefault(key,{'history':[], 'phase':'warming','baseline':None,'since':None,'recover_since':None})
        if gap:
            g['since']=None;g['recover_since']=None
            if g['phase']=='suspect':g['phase']='normal'
        hist=[h for h in g['history'] if now-h[0]<=900]
        baseline=g['baseline']
        if g['phase']=='warming':
            hist.append([now,count])
            if len(hist)>=3 and hist[-1][0]-hist[0][0]>=120:
                baseline=statistics.median(h[1] for h in hist);g['phase']='normal'
        elif g['phase'] in ('problem','recovering'):
            if count>=math.ceil(baseline*.95):
                if g['recover_since'] is None:g['recover_since']=now
                g['phase']='recovering'
                if now-g['recover_since']>=180:
                    g.update(phase='normal',since=None,recover_since=None)
                    hist=[[now,count]];baseline=count
            else:g.update(phase='problem',recover_since=None)
        else:
            drop=baseline-count
            if baseline>0 and (count==0 or (drop>=20 and drop/baseline>=.20)):
                if g['since'] is None:g['since']=now
                g['phase']='suspect'
                if now-g['since']>=120:g['phase']='problem'
            else:
                g.update(phase='normal',since=None,recover_since=None)
                hist.append([now,count]);baseline=statistics.median(h[1] for h in hist)
        g.update(history=hist,baseline=baseline,online=count)
    state['last_valid']=now
    rows=[]
    for key,g in groups.items():
        vlan,tech=key.split(':');base=g['baseline']
        rows.append({'id':key.replace(':','_'),'vlan':int(vlan),'tech':tech,'online':g['online'],'baseline':base,'lost':max(0,round(base-g['online'])) if base is not None else 0,'drop_percent':max(0,100*(base-g['online'])/base) if base else 0,'alarm':int(g['phase'] in ('problem','recovering')),'phase':g['phase'],'since':g['since'] or 0})
    rows.sort(key=lambda r:(-r['alarm'],-r['online'],r['vlan'],r['tech']))
    payload={'clock':int(now),'rows':rows,'active_vlans':len({r['vlan'] for r in rows if r['online']>0 and r['vlan']>0}),'alarm_count':sum(r['alarm'] for r in rows),'online':sum(r['online'] for r in rows)}
    return state,payload

def parse(oid,text):
    return {m.group(1):int(m.group(2)) for m in re.finditer(re.escape('.'+oid)+r'\.(\d+)\s*=\s*[^:]+:\s*(\d+)',text)}

def totals():
    # Reuse existing Zabbix PPPoE/IPoE counters; no duplicate SNMP polling.
    q=f"SELECT i.key_,(SELECT h.value FROM history_uint h WHERE h.itemid=i.itemid AND h.clock>=UNIX_TIMESTAMP()-180 ORDER BY h.clock DESC LIMIT 1) FROM items i WHERE i.hostid={HOST_ID} AND i.status=0 AND i.key_ IN ('CurrentSessions','bras.clients.ipoe')"
    found={}
    for row in sql(q).splitlines():
        key,n=row.split('\t')
        if n=='NULL':raise RuntimeError('Existing global counter is stale')
        found['PPPoE' if key=='CurrentSessions' else 'IPoE']=int(n)
    if len(found)!=2:raise RuntimeError('Existing global counters unavailable')
    return found

def collect():
    before=totals()
    vlan_oid=ROOT+'15.1.11';type_oid=ROOT+'16.1.17'
    vlans=parse(vlan_oid,walk(vlan_oid));types=parse(type_oid,walk(type_oid))
    after=totals()
    counts=collections.Counter();sums=collections.Counter();unmatched=0
    for index,kind in types.items():
        if kind not in TYPES:continue
        if index not in vlans:unmatched+=1;continue
        encoded=vlans[index]
        inner=encoded & 65535
        outer=encoded >> 16
        if not 0<=inner<=4094 or not 0<=outer<=4094:raise RuntimeError('Invalid PE-VLAN encoding')
        vlan=outer if outer else inner
        tech=TYPES[kind];counts[str(vlan)+':'+tech]+=1;sums[tech]+=1
    tolerance=max(3,int(sum(after.values())*.001))
    if unmatched>tolerance or len(set(vlans)-set(types))>tolerance:raise RuntimeError('Inconsistent session tables; sample rejected')
    for tech in ('PPPoE','IPoE'):
        if not min(before[tech],after[tech])-tolerance<=sums[tech]<=max(before[tech],after[tech])+tolerance:raise RuntimeError('Session/global count mismatch; sample rejected')
    return dict(counts)

def inventory():
    oid='1.3.6.1.4.1.2011.5.25.40.12.1.2.1.1'
    text=walk(oid)
    found=re.findall(re.escape('.'+oid)+r'\.(\d+)\.(\d+)\.(\d+)\s*=\s*[^:]+:\s*(\d+)',text)
    if not found:raise RuntimeError('Configured user-VLAN inventory unavailable')
    meta_hex=sql(f"SELECT HEX(h.value) FROM history_text h JOIN items i ON i.itemid=h.itemid WHERE i.hostid={HOST_ID} AND i.key_='bras.interface.metadata' ORDER BY h.clock DESC LIMIT 1")
    meta=json.loads(bytes.fromhex(meta_hex)) if meta_hex else {}
    names={str(v['index']):k for k,v in meta.items()}
    configs={}
    for idx,inner,outer,_ in found:
        vlan=int(outer) if int(outer)>0 else int(inner)
        if not 1<=vlan<=4094:continue
        configs.setdefault(vlan,set()).add(names.get(idx,'ifIndex '+idx))
    return {str(k):sorted(v) for k,v in configs.items()}

def enrich_inventory(state,payload,configs,now):
    empty=state.setdefault('configured_empty',{})
    previous=state.get('inventory_last',now)
    totals=collections.Counter()
    for r in payload['rows']:totals[str(r['vlan'])]+=r['online']
    out=[]
    for vlan,interfaces in configs.items():
        n=totals[vlan]
        g=empty.setdefault(vlan,{'empty_since':None,'last_seen':None,'active_seconds':0})
        if n>0:g.update(empty_since=None,last_seen=now,active_seconds=0)
        else:
            if g['empty_since'] is None:g['empty_since']=now
            # Count only consecutive valid monitoring time, not collection outages.
            if 0<now-previous<=150:g['active_seconds']+=now-previous
            elif now-previous>150:g['active_seconds']=0;g['empty_since']=now
        out.append({'present':1,'vlan':int(vlan),'interfaces':' / '.join(interfaces),'online':n,'empty_seconds':g['active_seconds'] if n==0 else 0,'last_seen':g['last_seen'],'unused':int(n==0 and g['active_seconds']>=86400)})
    for vlan in set(empty)-set(configs):
        empty[vlan].update(empty_since=None,active_seconds=0)
        out.append({'present':0,'vlan':int(vlan),'interfaces':'Removida','online':0,'empty_seconds':0,'last_seen':empty[vlan]['last_seen'],'unused':0})
    state['inventory_last']=now
    payload.update(configured=sorted(out,key=lambda r:(r['online']>0,-r['empty_seconds'],r['vlan'])),configured_count=len(configs),empty_count=sum(r['present']==1 and r['online']==0 for r in out),unused_count=sum(r['unused'] for r in out))
    return state,payload

def atomic(path,value):
    tmp=path.with_suffix('.tmp')
    with open(tmp,'w') as f:json.dump(value,f);f.flush();os.fsync(f.fileno())
    os.chmod(tmp,0o600);os.replace(tmp,path)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--dry-run',action='store_true');args=ap.parse_args()
    STATE.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with open(STATE.parent/'lock','w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        marker=STATE.parent/'initialized'
        if marker.exists() and not STATE.exists():raise RuntimeError('Baseline state missing; restore state before resuming')
        previous=json.loads(STATE.read_text()) if STATE.exists() else {}
        counts=collect();configs=inventory();now=int(time.time());new,payload=advance(previous,counts,now);new,payload=enrich_inventory(new,payload,configs,now)
        if args.dry_run:
            print(json.dumps({'rows':len(payload['rows']),'online':payload['online'],'active_vlans':payload['active_vlans'],'alarm_count':payload['alarm_count']}));return
        atomic(STATE,new);marker.touch(mode=0o600,exist_ok=True)
        host=sql(f'SELECT host FROM hosts WHERE hostid={HOST_ID}')
        data='"'+host.replace('"','\\"')+'" bras.vlan.monitor '+json.dumps(payload,separators=(',',':'))+'\n'
        r=subprocess.run(['zabbix_sender','-z','127.0.0.1','-i','-'],input=data,text=True,capture_output=True,timeout=15)
        if r.returncode or 'failed: 0' not in r.stdout:raise RuntimeError('Zabbix rejected monitoring sample')
        print(json.dumps({'rows':len(payload['rows']),'online':payload['online'],'vlans':payload['active_vlans'],'alarms':payload['alarm_count']}))
if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('VLAN collection failed: '+str(exc),file=sys.stderr);sys.exit(1)
