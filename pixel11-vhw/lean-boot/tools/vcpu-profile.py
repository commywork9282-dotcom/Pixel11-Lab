import gdb,collections,time,os
pid=int(os.environ['QPID']); N=int(os.environ.get('N','100'))
c=collections.Counter(); st=collections.Counter(); chains=collections.Counter(); grp=collections.Counter(); tot=0
vc=None
def stack(n=40):
    names=[]
    try:
        f=gdb.newest_frame()
        while f is not None and len(names)<n:
            names.append(f.name() or 'JIT'); f=f.older()
    except gdb.error: pass
    return names
for i in range(N):
    gdb.execute(f'attach {pid}',to_string=True)
    ths=gdb.selected_inferior().threads()
    if vc is None and os.environ.get("VCPUS"): vc={int(x) for x in os.environ["VCPUS"].split()}; print("vcpus",len(vc))
    if vc is None:
        vc=set()
        for t in ths:
            t.switch(); s=stack()
            if 'mttcg_cpu_thread_fn' in s: vc.add(t.ptid[1])
        print('vcpus',len(vc))
    for t in ths:
        if t.ptid[1] not in vc: continue
        t.switch(); names=stack(); j=' '.join(names); tot+=1
        if 'start_exclusive' in j: k='EXCL start_exclusive'
        elif 'exclusive_idle' in j or 'cpu_exec_start' in j or 'cpu_exec_end' in j: k='EXCL wait'
        elif 'io_event' in j or 'qemu_process_cpu_events' in j: k='IDLE' if 'cond_wait' in j else 'queued work'
        elif 'bql_lock' in j: k='BQL'
        else: k='RUN'
        st[k]+=1
        if k=='IDLE': continue
        c[names[0]]+=1; chains[' < '.join(names[:5])]+=1
        for g in ('helper_lookup_tb_ptr','tb_htable_lookup','tb_gen_code','tlb_fill_align','tlb_flush_by_mmuidx_async_work','tlb_flush','mmu_lookup','helper_pac','helper_aut','pauth','helper_ret','do_interrupt','arm_cpu_do_interrupt','helper_access_check_cp_reg','helper_set_cp_reg64','helper_get_cp_reg64','helper_exception','helper_rebuild','process_queued_cpu_work','cpu_io_recompile','do_st_mmio','do_ld_mmio','helper_sve','helper_gvec','helper_atomic','cpu_handle_interrupt','cpu_loop_exit','sigsetjmp','helper_wfi','helper_dc_zva','gic','advsimd','helper_crypto'):
            if g in j: grp[g]+=1
        if names[0]=='code_gen_buffer' or names[0]=='JIT': grp['pure JIT']+=1
    gdb.execute('detach',to_string=True); time.sleep(0.08)
print('samples',tot)
for n,k in st.most_common(): print(f'{100*k/tot:5.1f}% {n}')
r=sum(c.values()) or 1
print('-- groups of busy'); 
for n,k in grp.most_common(40): print(f'{100*k/r:5.1f}% {n}')
print('-- top')
for n,k in c.most_common(30): print(f'{100*k/r:5.1f}% {n}')
print('-- chains')
for n,k in chains.most_common(16): print(f'{100*k/r:5.1f}% {n}')
