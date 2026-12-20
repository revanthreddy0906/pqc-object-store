"""Print every decision of azure_analysis.py in readable form (a check, not a paper asset)."""
import json
d=json.load(open('results/azure/decisions.json'))
def f(x): return f"{x['ratio']:.3f} [{x['ci90'][0]:.3f},{x['ci90'][1]:.3f}] {x.get('rule','')} eq5={x.get('eq5')} eq2={x.get('eq2')} n={x['n']}"
print(d['totals'])
def fac(n,q):
    print('##',n)
    for k,v in {**q['main'],**q['interactions']}.items(): print('  ',k,f"{v['ratio']:.4f} [{v['ci90'][0]:.4f},{v['ci90'][1]:.4f}] p={v['p']:.2g} holm={v['p_holm']:.2g}")
    for k,v in q['vs_B2'].items(): print('  ',k+'/B2',f(v),'nostall',f(v['nostall'])[:22],'cpu',f(v['cpu'])[:22])
    print('   P1/F410',f(q['python_layer']))
    for m,c in q['cells'].items(): print('    ',m,{k:round(x,3) for k,x in c.items() if k in('ops_per_s','cpu_ms_per_req','ke_mean_ms','kdf_mean_ms','client_host_cpu_pct','server_cores','stalls')})
fac('Q500',d['Q']['500']);fac('Q1',d['Q']['1']);fac('R',d['R']);print(d['R']['verdict'])
for k in('get:500','put:128'):print('S',k,f(d['S'][k]),'holm',d['S'][k]['p5_holm'],'nostall',f(d['S'][k]['nostall']),'tails',{t:f(v)[:20] for t,v in d['S'][k]['tails'].items()},{m:(c['stalls'],round(c['client_host_cpu_pct'],1),round(c['host_disk_busy'],2)) for m,c in d['S']['cells'][k].items()})
for c,u in d['U'].items():
    print('## U',c)
    for k,v in u.items():
        if k!='cells':print('  ',k,f(v))
    for m,x in u['cells'].items():print('    ',m,{k:round(x[k],3) for k in('ops_per_s','cpu_ms_per_req','ke_mean_ms','kdf_mean_ms','client_host_cpu_pct')})
for w,x in d['W'].items():
    for c,v in x.items():print(w,c,f(v),{m:(round(q['ops_per_s']),round(q['client_host_cpu_pct']),round(q['host_disk_busy'],2),q['stalls']) for m,q in v['cells'].items()})
for k,v in d['X1'].items():
    if k!='runs':print('X1',k,f(v))
for m,x in d['X1']['runs'].items(): print(m,x[0])
print('X2',f(d['X2']))
for k,v in d['Y'].items():
    print('Y',k,f(v['P1/B2']),'holm',v['P1/B2']['p5_holm'],'| P3',f(v['P3/B2']),v['total_ops'],{t:f(q)[:20] for t,q in v['P1/B2']['tails'].items()})
print(d['Z']);print(d['ZT'])
for k,v in d['T'].items():
    print('T',k,'P1',f(v['P1/B2']),'P3',f(v['P3/B2'])[:22]);print('     ',{m:[round(x[q],3) for q in('ops_per_s','client_cores','gc_cores','sched_wait_us_per_req','cpu_ms_per_req')] for m,x in v['modes'].items()})
for k,v in d['V'].items():
    if k!='modes':print('V',k,f(v))
print(d['KMS'])
