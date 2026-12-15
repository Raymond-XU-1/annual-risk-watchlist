"""Rebuild vector figures locally with Python and Matplotlib."""
import csv,math,statistics
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter,MultipleLocator
from matplotlib.patches import Rectangle
from collections import Counter
D=Path(__file__).resolve().parent
def read(n):
    with (D/(n+'.csv')).open() as f:return list(csv.DictReader(f))
T='#007B77';B='#143957';G='#5E7587';W='#B55332';L='#DCE7EA';O='#C38720'
plt.rcParams.update({'font.size':9.2,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,
    'text.color':B,'xtick.color':G,'ytick.color':B,'axes.edgecolor':L,'axes.labelcolor':G,'pdf.fonttype':42,
    'axes.axisbelow':True,'xtick.major.size':0,'ytick.major.size':0,'axes.grid':False})
def ax(h=3.0):
    return plt.subplots(figsize=(6.3,h))[1]
def out(name):
    plt.savefig(D.parent/'figures'/(name+'.pdf'),bbox_inches='tight',pad_inches=.05,metadata={'CreationDate':None})
    plt.close()
def horiz(a):
    a.grid(axis='x',color=L,lw=.6)
    a.spines['bottom'].set_visible(False)
def legend(a,n=2):
    a.legend(frameon=False,loc='lower center',bbox_to_anchor=(.5,1.005),ncol=n,fontsize=8.5)
r=read('predictions')
q=[x for x in r if x['method']=='regression' and x['target']=='down']
q=sorted(q,key=lambda x:float(x['price']))
from application_checks import delay_test,operating_bridge,thresholds
from timing_check import matched
def canvas(h):
    a=plt.figure(figsize=(6.55,h)).add_axes([0,0,1,1])
    a.set(xlim=(0,1),ylim=(0,1))
    a.axis("off")
    return a
def rule(a,y):
    a.plot([0,1],[y,y],color=L,lw=.8)
a=canvas(2.28)
for t,x in [('Decision point',.053),('What is available',.322),('Action to evaluate',.676)]:
    a.text(x,.929,t,size=9,color=G,weight='bold')
for i,(when,what,decision,sub) in enumerate([
    ('Filing arrives','Two annual risk sections','Rank for review','New language, time and reading cost'),
    ('Detailed review','Risk claim and accounts','Question management','Evidence and a financial measure'),
    ('Day 21 close','First month of returns','Revisit the forecast','Compare with the updated price model')]):
    y=.75-i*.30
    rule(a,y+.13)
    if i<2: a.plot([.017,.017],[y,y-.30],color=L,lw=1.6,zorder=1)
    a.scatter([.017],[y],c=[T,T,B][i],s=45,edgecolor='white',lw=1,zorder=3)
    a.text(.053,y,when,va='center',size=9.4,weight='bold')
    a.text(.322,y,what,va='center',size=9.1)
    a.text(.676,y,decision,va='center',size=9.2,weight='bold',color=T if i<2 else B)
    a.text(.322,y-.106,sub,va='center',size=8.6,color=G,style='italic')
rule(a,.01)
out('workflow')

# Split level and change so that a small adjustment remains legible.
fig,(top,bot)=plt.subplots(2,1,figsize=(6.55,2.50),sharex=True,
            gridspec_kw={'height_ratios':[1.55,1], 'hspace':.38})
for i,x in enumerate(q):
    b=100*float(x['price']);v=100*float(x['cap'])
    top.vlines(i,0,b,lw=3.0,color='#9EBAC9')
    top.scatter(i,v,c=B,s=6.9,zorder=4)
    gap=(v-b)*100/b
    color=T if gap>0 else W if gap<0 else G
    bot.vlines(i,0,gap,lw=2.3,color=color)
    bot.scatter(i,gap,color=color,s=8 if gap else 4,zorder=5)
top.set(ylim=(0,63),yticks=[0,30,60],yticklabels=['0','30%','60%'])
top.set_title('Price forecast (bars) and bounded forecast (dots)',loc='left',size=9.3,color=B,pad=3,fontweight='bold')
bot.set(ylim=(-12,12),yticks=[-10,0,10],yticklabels=['−10%','0','+10%'],xticks=[],xlim=(-.8,54.8))
bot.set_title('Change relative to the price forecast',loc='left',size=9.3,color=B,pad=3,fontweight='bold')
for v in [top,bot]:
    v.grid(axis='y',color=L,lw=.55)
    v.spines['bottom'].set_visible(False)
bot.axhline(0,color=G,lw=.6)
out('cover')


a=ax(1.7)
for left,width,color,k,text in [(-63,63,L,B,'Prior 63 sessions'),(0,21,'#F7D9B3',B,'1–21'),(21,42,T,'white','22–63')]:
    a.add_patch(Rectangle((left,.3),width,.32,color=color,lw=0))
    a.text(left+.5*width,.46,text,ha='center',va='center',color=k,fontweight='bold')
for x,lab in [(0,'Filing'),(21,'Update')]:
    a.vlines(x,.21,.76,color=B,lw=1.2)
    a.text(x,.79,lab,ha='center',va='bottom',fontweight='bold')
a.text(-31,.07,'Initial price history',ha='center',size=8);a.text(42,.07,'42 target returns',ha='center',size=8)
a.axis('off');a.set_xlim(-64,64);a.set_ylim(-.04,1.02);out('timeline')
# Exact midpoint decomposition of a two-business margin change.
from statement_inputs import apple,home_depot
products,services,gp,gs,sales,gross,_=apple()
p0,p1=[x/y for x,y in zip(gp,products)]
s0,s1=[x/y for x,y in zip(gs,services)]
w0,w1=[x/y for x,y in zip(services,sales)]
z=[100*(1-(w1+w0)/2)*(p1-p0),100*(w1+w0)/2*(s1-s0),100*(s1+s0-p1-p0)/2*(w1-w0)]
assert abs(sum(z)-100*(gross[1]/sales[1]-gross[0]/sales[0]))<1e-10
a=ax(2.39)
levels=[0,z[0],z[0]+z[1],0]
for i,(lo,v) in enumerate(zip(levels,z+[sum(z)])):
    color=B if i==3 else T if v>0 else W
    a.bar(i,v,bottom=lo,width=.64,color=color,zorder=3)
    a.text(i,lo+v+(.052 if v>0 else -.05),f'{v:+.3f}'.replace('-','−'),va='bottom' if v>0 else 'top',ha='center',size=9.2,color=color,fontweight='bold')
    if i<3:a.plot([i+.32,i+.68],[lo+v]*2,color=G,ls='--',lw=.8)
a.axhline(0,lw=.65,color=G)
a.set(xticks=range(4),xticklabels=['Products\nmargin','Services\nmargin','Share of sales\nfrom Services','Consolidated\nchange'],ylim=(-.53,.92),yticks=[-.3,0,.3,.6],yticklabels=['−0.3','0','+0.3','+0.6'])
a.spines['bottom'].set_visible(False)
a.grid(axis='y',color=L,lw=.6)
out('apple')


d=read('queue')
a=ax(2.65)
methods=['fifo','price','volume_rank','original','score']
for j,mode in enumerate(['slots_only','slots_and_words']):
    vals=[int(next(x['yes'] for x in d if x['mode']==mode and x['method']==m and x['capacity_pct']=='40' and x['judgment']=='label')) for m in methods]
    y=[i+.17-j*.34 for i in range(len(methods))]
    a.barh(y,vals,height=.30,color=[L,T][j],label=['20 slots only','20 slots and word cap'][j])
    for yy,v in zip(y,vals):a.text(v+.24,yy,str(v),va='center',size=8)
a.set(yticks=range(5),yticklabels=['Arrival','Past risk','Changed sentences','Earlier text rule','Disclosure score'],xlim=(0,17),xticks=[0,5,10,15])
legend(a);horiz(a);out('capacity')
a=ax(2.35)
d=read('random')
a.bar([int(x['hits']) for x in d],[int(x['draws']) for x in d],color=[T if int(x['hits'])>=12 else L for x in d],width=.86)
a.axvline(11.5,color=T,ls='--',lw=1)
a.text(11.72,a.get_ylim()[1]*.83,'12 or more',fontsize=8,color=T)
a.set(xlabel='Positive reviews found',ylabel='Random queues')
a.xaxis.set_major_locator(MultipleLocator(2));out('random')
d=matched()
a=canvas(2.33)
cols=[.012,.335,.484,.644,.954]
for xpos,t in [(cols[0],'Matched sample'),(cols[1],'Pairs'),(cols[2],'At filing'),(cols[3],'Day 21'),(cols[4],'MAE drop')]:
    a.text(xpos,.94,t,color=G,size=9,ha='left' if xpos==cols[0] else 'right',weight='bold')
for i,(r,title) in enumerate(zip(d,['Historical Dow','FY2026 Dow','External archive','Later external','All matched pairs'])):
    y=.797-.176*i
    if i==4:a.add_patch(Rectangle((0,y-.074),1,.153,facecolor='#E8F3F1',edgecolor='none'))
    rule(a,y+.087)
    weight='bold' if i==4 else 'normal'
    f,u=r['filed_blend'],r['blend']
    a.text(cols[0],y,title,ha='left',weight=weight,size=9.2,va='center')
    a.text(cols[1],y,str(r['n']),ha='right',weight=weight,va='center')
    a.barh(y,(f-u)*.068,left=.69,height=.059,color=T if i==4 else '#88BAB7')
    for x,num,color in zip(cols[2:],[f,u,f-u],[B,T,B]):
        a.text(x,y,f'{num:.3f}',va='center',ha='right',color=color,weight=weight,size=9.2)
rule(a,.008)
out('timing')


a=ax(2.5)
for i,x in enumerate(sorted(q,key=lambda v:v['start'] if 'start' in v else v['asof'])):
    g=x['group']!='split';y=100*(abs(float(x['price'])-float(x['actual']))-abs(float(x['cap'])-float(x['actual'])))
    if g:a.bar(i,y,color=T if y>=0 else W,width=.85)
    else:a.scatter(i,0,color=G,s=6)
a.axhline(0,color=G,lw=.5);a.axvline(29.5,color=G,ls=':',lw=.8)
a.text(.02,.94,'February (30)',transform=a.transAxes,color=G);a.text(.57,.94,'Later filings (25)',transform=a.transAxes,color=G)
a.set(xlabel='Companies in forecast-date order',ylabel='Error saved (pp)',xlim=(-1,55),xticks=[]);a.margins(y=.34);out('gains')
a=ax(2.6)
d=read('cap_controls')
for i,name in enumerate(['rolling','regression','market','median']):
    v=[x for x in d if x['method']==name and x['target']=='down']
    a.plot([100*float(x['limit']) for x in v],[float(x['gain_gate']) for x in v],marker=['o','s','^','D'][i],ls=['--','-',':','-.'][i],ms=4,color=[G,T,W,O][i],label=['Rolling','Regression','VIX','Median'][i])
a.axhline(0,color=G,ls='--',lw=.8);a.grid(axis='y',color=L,lw=.65)
a.set(xticks=[5,10,15,20],xlabel='Adjustment cap (% of initial forecast)',ylabel='MAE reduction (%)')
legend(a,4);out('caps')
a=ax(2.2)
d=read('decomposition')
for i,key in enumerate(['rolling','regression']):
    v=[next(float(x['contribution_pp']) for x in d if x['target']=='down' and x['method']==key and x['group']==g and x['cohort']=='All') for g in ['toward','past_target','wrong_way']]
    v.append(sum(v)); y=[3-j+.16-i*.32 for j in range(4)]
    a.barh(y,v,height=.26,color=[G,T][i],label=['Rolling prices','Price regression'][i])
    for yy,x in zip(y,v):a.text(x+(.008 if x>=0 else -.008),yy,f'{x:+.3f}',va='center',ha='left' if x>=0 else 'right',size=8)
a.set(yticks=[3,2,1,0],yticklabels=['Toward target','Past target','Wrong way','Net saving'],xticks=[],xlim=(-.43,.44))
a.axvline(0,lw=.75,color=B);legend(a);out('decompose')
a=ax(2.25)
z=read('votes')
for i,k in enumerate(['yes','no','review']):
    for j,h in enumerate(['yes','no','review']):
        n=sum(x['alpha']==k and x['beta']==h for x in z)
        a.add_patch(Rectangle((j,2-i),1,1,facecolor=T if i==j else L,edgecolor='white',lw=2))
        a.text(j+.5,2.5-i,str(n),va='center',ha='center',fontsize=12,color='white' if i==j else B,fontweight='bold')
a.set(xlim=(0,3),ylim=(0,3),xticks=[.5,1.5,2.5],yticks=[2.5,1.5,.5],xticklabels=['Yes','No','Review'],yticklabels=['Yes','No','Review'],xlabel='Reader B',ylabel='Reader A')
out('votes')


# Applications. Reuse the audited numeric observations.
expense,sales,*_=operating_bridge()
v0=100*home_depot()[2][0]/home_depot()[0][0]
a=canvas(1.63)
xs=[.102,.50,.897]
ys=[.359,.619,.722]
for i,(x,y,level,name) in enumerate(zip(xs,ys,[v0,v0+sales,v0+sales+expense],
          ['FY2022','Sales change only','FY2023'])):
    if i>0:
        a.plot([xs[i-1],x],[ys[i-1],y],lw=2.4,color=T if i==1 else W)
        a.text((x+xs[i-1])/2,(y+ys[i-1])/2-.17,
               f'+{[0,sales,expense][i]:.3f} pp',ha='center',
               color=T if i==1 else W,weight='bold',size=9)
    a.vlines(x,.157,y,linestyle='dashed',color=L,lw=.8)
    a.scatter(x,y,s=45,c=B,edgecolor='white',lw=1,zorder=4)
    a.text(x,y+.10,f'{level:.3f}%',ha='center',weight='bold',size=10.6)
    a.text(x,.034,name,ha='center',size=9.1,color=G)
rule(a,.156)
out('expense')
a=canvas(1.73)
results=delay_test()
for j,age in enumerate([0,1,2,3,5,7,10,14]):
    x=.348+.085*j
    a.text(x,.89,str(age),va='center',ha='center',weight='bold',color=T if age==7 else G)
    for i,method in enumerate(['score','volume_rank','price']):
        val=next(r[4] for r in results if r[:2]==(age,method))
        y=.64-.23*i
        color={8:'#f2f5f7',9:'#d7e8e8',10:'#a2d0cb',11:'#2d8981',12:'#075b58'}[val]
        a.add_patch(Rectangle((x-.040,y-.105),.080,.21,color=color,lw=0))
        a.text(x,y,str(val),color='white' if val>10 else B,va='center',ha='center',weight='bold')
    if age==7:a.add_patch(Rectangle((x-.042,.064),.084,.69,fill=False,lw=1.1,edgecolor=B))
for i,name in enumerate(['Maximum age','Disclosure score','Changed sentences','Past volatility']):
    a.text(.005,[.89,.64,.41,.18][i],name,va='center',weight='bold' if i<2 else 'normal',size=9.3,color=G if i==0 else B)
out('deadline')
a=ax(1.79)
data,events=thresholds()
assert len(events)==2 and all(r[0]==25 for r in events)
for j,r in enumerate(events):
    b,c,y=r[3:6]
    a.plot([b,c],[j]*2,color=G,lw=1.6,zorder=1)
    for k,(v,t,m) in enumerate([(b,B,'o'),(c,T,'s'),(y,W,'D')]):
        a.scatter(v,j,s=36,marker=m,color=t,zorder=3,label=['Price','Bounded','Realized'][k] if j==0 else None)
        a.text(v+(.05 if k==0 else -.09),j+.18,f'{v:.2f}%',color=t,size=8.4,ha='left' if k==0 else 'right',weight='bold')
a.axvline(25,ls='--',color=G,lw=.85)
a.set(xlim=(15,29),ylim=(-.39,1.52),xticks=[15,20,25,29],xticklabels=['15%','20%','25% alert','29%'],
    yticks=[0,1],yticklabels=[dict(TPR='Tapestry',CLX='Clorox')[r[1][:3]] for r in events])
legend(a,3)
out('alerts')



# Reading order differs from the information available at each decision.
a=canvas(3.43)
a.add_patch(Rectangle((.02,.715),.96,.28,fc='#EEF4F6',ec='none'))
a.text(.5,.925,'Phase 1     What has the issuer confirmed?',ha='center',va='center',size=11,weight='bold')
a.text(.5,.835,'Compare two annual risk sections and save the event decision with its evidence.',ha='center',va='center',size=9.25)
a.text(.5,.763,'Selected cases also receive a separate financial review in Items 7 and 8.',ha='center',va='center',size=8.9,color=G)
a.plot([.5,.5],[.715,.635],lw=1.2,color=G)
a.plot([.25,.75],[.635,.635],lw=1.2,color=G)
for x,col,title,question,inp,outcome in [
 (.25,T,'Phase 2A     Prioritization','Which filing deserves a slot?','Rank changes in the text.\nKeep the event decision hidden.','Count positive reviews found\nwithin the reading budget.'),
 (.75,B,'Phase 2B     Forecasting','Should the estimate change?','Add event evidence to a price forecast.\nHold the date and horizon fixed.','Measure forecast errors against\nfuture stock returns.')]:
    a.annotate('',xy=(x,.556),xytext=(x,.644),arrowprops=dict(arrowstyle='-|>',lw=1.2,color=G,mutation_scale=12))
    a.text(x,.507,title,color=col,ha='center',va='center',weight='bold',size=10.4)
    a.text(x,.414,question,va='center',ha='center',size=9.6,style='italic')
    a.text(x,.274,inp,va='center',ha='center',size=9.3,linespacing=1.4)
    a.plot([x-.20,x+.20],[.176,.176],color=L,lw=1)
    a.text(x,.088,outcome,color=col,va='center',ha='center',size=9.25,weight='bold',linespacing=1.32)
a.plot([.5,.5],[.016,.53],color=L,lw=.8)
out('design')


# The unit is a filing pair. Positive savings denote smaller absolute errors.
observations=[r for r in read('inputs') if r['task']=='down' and r['cohort']=='Dow']
assert len(observations)==49
a=plt.figure(figsize=(6.55,3.54)).add_axes([.102,.15,.875,.84])
a.set(xlim=(-6.55,4.0),ylim=(-6,4.38))
a.axvline(0,color=G,lw=.9)
a.axhline(0,color=G,lw=.9)
a.set_xticks(range(-6,5,2))
a.set_yticks(range(-6,5,2))
a.set_axisbelow(True)
a.grid(color=L,linewidth=.48)
a.spines['bottom'].set_visible(False)
counts=Counter()
for r in observations:
    loss=lambda k:100*abs(float(r['actual'])-float(r[k]))
    x=round(loss('rolling')-loss('old_rolling_events'),6)
    y=round(loss('published_price')-loss('old_events'),6)
    counts[x,y]+=1
    if r['case']=='AAPL-2024-2025':
        apple_point=(x,y)
for (x,y),n in counts.most_common():
    c=T if min(x,y)>0 else (W if max(x,y)<0 else B)
    if (x,y)==apple_point:
        a.scatter(x,y,s=45,marker='D',color=O,edgecolor='white',linewidth=1,zorder=6)
        a.annotate('Apple',xy=(x,y-.06),xytext=(.47,-3.69),size=9.6,color=B,weight='bold',arrowprops=dict(arrowstyle='-',lw=.9,color=O))
    else:
        a.scatter(x,y,s=32*n,color=c,edgecolor='white',linewidth=.65,alpha=.89,zorder=3)
for x,y,t,col in [(-6.34,3.7,'Regression only   9',B),(.23,3.7,'Both improve   18',T),(-6.34,-3.68,'Both worsen   19',W),(.23,-5.51,'Rolling only   3',B)]:
    a.text(x,y,t,color=col,weight='bold',size=9.2,bbox=dict(facecolor='white',edgecolor='none',pad=.35))
a.set_xlabel('Error saved against the rolling forecast (pp)',labelpad=5)
a.set_ylabel('Error saved against the regression (pp)',labelpad=5)
out('cases')
# Reconstruct the two distinct changes from the same 98 return windows.
with (D.parent/'study/trials.csv').open() as stream:
    tr=[x for x in csv.DictReader(stream) if x['window']=='short']
assert len(tr)==98
means=[100*statistics.mean(abs(float(r['actual'])-float(r[k])) for r in tr) for k in ('old_D','win126','win126_event20')]
p=ax(1.68)
p.set_xlim(5.14,5.91);p.set_ylim(-.45,2.5)
p.set_yticks([2,1,0],['Earlier D','Clipped prices','Prices and event flags'])
p.set_xticks([5.2,5.4,5.6,5.8])
horiz(p)
p.plot(means,[2,1,0],lw=1.4,color=G,zorder=2)
for yy,value,colour in zip([2,1,0],means,[G,B,T]):
    p.scatter(value,yy,s=60,edgecolor='white',lw=.8,zorder=4,c=colour)
    p.annotate(f'{value:.3f}',(value,yy),xytext=(9,-6 if yy==1 else 0),textcoords='offset points',ha='left',va='center',weight='bold',color=colour,fontsize=9.4)
p.set_xlabel('Mean absolute error (annualized percentage points)',labelpad=4)
out('attribution')


a=read('../study/years_plot')
p=ax(1.8)
for j,(key,lab,c) in enumerate([('Prior vs. new','Against earlier D',B),('Flags vs. price','Against clipped prices',T)]):
    subset=[r for r in a if r['comparison']==key]
    p.bar([i+(-.18 if j==0 else .18) for i in range(len(subset))],[float(r['gain']) for r in subset],width=.34,color=c,label=lab)
p.set_xticks(range(len(subset)),[r['year'] for r in subset])
p.set_yticks([-1,-.5,0,.5,1,1.5])
p.axhline(0,color=G,lw=.8)
p.grid(axis='y',color=L,lw=.55)
p.set_ylabel('Points saved')
legend(p)
out('annual')
