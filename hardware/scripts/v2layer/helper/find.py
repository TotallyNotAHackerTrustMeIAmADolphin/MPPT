import sys,json; sys.path.insert(0,"/home/user/totallynotahackertrustmeiamadolphin/boardproof/src")
from boardproof.track_jogs import find_track_jogs as J
from boardproof.track_detours import find_track_detours as D
from boardproof.track_end_misses import find_track_end_misses as M
from boardproof.critical_nets import report_critical_nets as C
P=sys.argv[1]
for f in(J,D,M,C):
    try: r=json.dumps(f(P)); print(f.__name__,len(r),r[:int(sys.argv[2])],"\n")
    except Exception as e: print(f.__name__,"ERR",repr(e)[:300])
