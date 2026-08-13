import sys, json, random, time, re
sys.path.insert(0, ".")
import generate
POOL = json.load(open("~/dashboard-data/data/precalc-pool.json"))["exercises"]
BY_CH = {}
for e in POOL: BY_CH.setdefault(e["chapter"], []).append(e)
CHS = sorted(BY_CH)
N = 30
gen=fb=runs_fb=sc=0; tot=0
for i in range(N):
    mode = random.choice(["cumulative","window","single","tail","frontier"])
    if mode=="cumulative": sel=CHS[:random.randint(1,len(CHS))]
    elif mode=="window":
        a=random.randint(0,len(CHS)-1); b=random.randint(a,len(CHS)-1); sel=CHS[a:b+1]
    elif mode=="single": sel=[random.choice(CHS)]
    elif mode=="tail": sel=CHS[random.randint(0,len(CHS)-1):]
    else: sel=CHS[:random.randint(1,len(CHS))]
    scoped=[e for c in sel for e in BY_CH[c]]
    probs=generate.generate_or_fallback(scoped,5)
    anyfb=any(not p["generated"] for p in probs)
    runs_fb+=anyfb
    for p in probs:
        tot+=1; gen+= p["generated"]; fb+= (not p["generated"]); sc+= generate._is_self_contained(p["text"])
    print(f"{i+1}/{N} {mode} → {'FALLBACK' if anyfb else 'gen'}", flush=True)
print(f"\nRESULT: {tot} problems · generated {gen} ({100*gen//tot}%) · fallback {fb} ({100*fb//tot}%)")
print(f"runs with any fallback: {runs_fb}/{N} (was 24/100 = 24%)")
print(f"self-contained: {sc}/{tot} ({100*sc//tot}%)")
