# Score held-out runs "exam style": the submitted number counts as right if it lands nearest the correct option.
# For two-part options (value + phase or %), only the number was asked, so any option with the correct number counts.
import csv,json,re,collections
V={}
for l in open("/Users/masonmines/VSCode Projects/nureth22-gfe-variants/data/variants_s590.jsonl"):
    if l.strip(): d=json.loads(l); V[d["variant_id"]]=d
num=lambda x:(lambda m: float(m.group()) if m else None)(re.search(r"-?[\d.]+",x.replace(",","")))
acc=collections.defaultdict(lambda:[0,0,0]); missq=collections.defaultdict(lambda: collections.defaultdict(int)); missx=collections.defaultdict(lambda: collections.defaultdict(int))
for r in csv.DictReader(open("pivot/results/final_trials.csv")):
    if r["error_code"]=="infra": continue
    vid=r["task"].replace("pivot-final-","").upper().replace("-S590-","-s590-").replace("-V","-v"); d=V[vid]
    opts={k:num(v) for k,v in d["options"].items()}; k=(r["model"].replace("gpt-5.6-",""),r["arm"])
    acc[k][1]+=1; acc[k][2]+=float(r["reward"])
    try:
        v=float(r["submitted_value"]); pick=min(opts,key=lambda o: abs(opts[o]-v)); ok= opts[pick]==opts[d["answer_letter"]]
    except ValueError: ok=False
    acc[k][0]+=ok
    if not ok: missq[k][r["task"]]+=1
    if float(r["reward"])==0: missx[k][r["task"]]+=1
out={}
for k in sorted(acc):
    a,n,e=acc[k]
    # a question counts as "missed" if the majority of its 3 runs were wrong
    mq=sum(1 for t,c in missq[k].items() if c>=2); mx=sum(1 for t,c in missx[k].items() if c>=2)
    out["|".join(k)]=dict(exam=round(a/n,3),exact=round(e/n,3),missed_exam=mq,missed_exact=mx,n=n)
    print(k, f"exam {a/n:.1%}  exact {e/n:.1%}  | questions missed (majority of 3, of 20): exam {mq}  exact {mx}")
json.dump(out,open("/private/tmp/claude-501/-Users-masonmines-VSCode-Projects-590-agents/b670af87-c357-4973-8213-e5512be06272/scratchpad/exam_style.json","w"),indent=1)
