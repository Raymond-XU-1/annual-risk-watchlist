"""Compute out-of-company rolling downside forecasts using private three-reader forms."""
from pathlib import Path
import sys
import argparse
import csv
from bisect import bisect_right
from statistics import mean
from math import log
import json
import numpy as np
from study import ROOT,read,save,require,unique,series,iso,within

# Keep this small adapter independent of private module-level archive settings.
types='policy legal operations commercial macro technology'.split()


def forecast(values):
    def downside(z):return float(np.sqrt(252*np.mean(np.minimum(z,0)**2)))
    return (downside(values[42:63])+downside(values[:63]))*.5,downside(values[63:])


def encode(r):
    votes=[r[k] for k in (('lead','alpha','beta') if r['partition']=='test' else ('lead',))]
    require(set(votes)<={'yes','no','review'},'Unexpected vote')
    stage,amount=int(r['stage']),int(r['amount'])
    drivers=set(filter(None,r['driver'].split('|')))
    require(drivers<=set(types) and stage in range(4) and amount in [0,1],'Invalid coding')
    if r['lead']=='yes':
        require(stage>0 and drivers and (r['partition']=='train' or len(drivers)==1),
                'Positive leads need an impact stage and a driver. Use one primary driver for a test case.')
    else:
        require(not (stage or amount or drivers),'Negative or unresolved leads require empty event coding')
    return [int(votes[0]=='review'),stage/3,amount]+[int(v in drivers) for v in types],len(set(votes))==1


def run(folder,path):
    votes=unique(read(path),'case')
    calendar=sorted(series(folder/'prices/SPY.csv'))
    training=[];tests=[];cache={}
    for key,q in votes.items():
        require(q['partition'] in ['train','test'],'Missing partition')
        t=q['ticker'];date=q['filed'];iso(date)
        features,agree=encode(q)
        file=q.get('price_file') or t+'.csv'
        if file not in cache:cache[file]=series(within(folder/'prices',file))
        j=bisect_right(calendar,date)
        dates=calendar[j-43:j+63]
        require(len(dates)==106 and dates[42]<=date<dates[43],'Incomplete returns')
        require(all(d in cache[file] for d in dates),'Missing session in the selected price vintage')
        prices=[cache[file][d] for d in dates]
        base,actual=forecast([log(b/a) for a,b in zip(prices,prices[1:])])
        data=(key,t,dates[63],dates[-1],features,agree,base,actual)
        (training if q['partition']=='train' else tests).append(data)
    require(training and tests and not {r[1] for r in training}&{r[1] for r in tests},'Keep external issuers separate')
    predictions=[]
    for key,t,asof,end,x,agree,base,y in tests:
        history=[r for r in training if r[3]<asof]
        require(len(history)>=15,'Need 15 fully matured earlier training outcomes')
        X=np.array([r[4] for r in history],dtype=float)
        target=np.array([r[7]-r[6] for r in history])
        mu=X.mean(0);scale=X.std(0).clip(min=.15);Z=(X-mu)/scale
        slope=np.linalg.solve(Z.T@Z+80*np.eye(Z.shape[1]),Z.T@target)
        full=max(.001,base+float(((x-mu)/scale)@slope))
        predictions.append(dict(case=key,actual=y,asof=asof,end=end,latest=max(r[3] for r in history),
                                rolling=base,always=full,agreement=full if agree else base,
                                inverse=base if agree else full))
    return {m:100*mean(abs(r[m]-r['actual']) for r in predictions)
            for m in ('rolling','always','agreement','inverse')}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('votes',type=Path)
    args=parser.parse_args()
    print(json.dumps(run(args.source,args.votes),indent=2))
