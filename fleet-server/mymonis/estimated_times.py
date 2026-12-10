"""Display-only interpolation. Original timetable and planner times stay unchanged."""
import json,math
from pathlib import Path

def leg_key(a,b):
 return ','.join(str(round(float(s[k]),6)) for s in (a,b) for k in ('lat','lon'))

def estimate(trip,times,cache):
 result=list(times);anchors=[i for i,t in enumerate(times) if t is not None]
 for first,last in zip(anchors,anchors[1:]):
  if last-first<2:continue
  try:weights=[cache[leg_key(trip['route'][i],trip['route'][i+1])] for i in range(first,last)]
  except (KeyError,TypeError,ValueError):continue
  if not all(isinstance(w,(float,int)) and math.isfinite(w) and w>0 for w in weights):continue
  total=sum(weights);elapsed=0
  for i,w in enumerate(weights[:-1],first+1):
   elapsed+=w;result[i]=times[first]+(times[last]-times[first])*elapsed/total
 return result

def cached_estimates(app,trip,times):
 if not hasattr(app,'_etaRoadWeights'):
  try:app._etaRoadWeights=json.loads((Path(__file__).parent/'data/road-eta-weights.json').read_text(encoding='utf-8'))['legs']
  except (OSError,ValueError,KeyError):app._etaRoadWeights={}
 return estimate(trip,times,app._etaRoadWeights)
