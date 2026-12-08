"""Historical-only walk-forward Elo evaluation; stdlib."""
import argparse, collections, datetime as dt, json, math, pathlib, sys, urllib.request, urllib.parse
ROOT=pathlib.Path(__file__).resolve().parent
LEAGUES={'NBA':'basketball/nba','NFL':'football/nfl','NHL':'hockey/nhl','MLB':'baseball/mlb','NCAAB':'basketball/mens-college-basketball','NCAAF':'football/college-football','WNBA':'basketball/wnba','EPL':'soccer/eng.1','MLS':'soccer/usa.1','La Liga':'soccer/esp.1','Champions League':'soccer/uefa.champions'}
UTC=dt.timezone.utc
VERSION='Elo-history-1.0'
def cutoff(): return dt.datetime.now(UTC).date()-dt.timedelta(days=14)
def fetch(league,day):
    params={'dates':day.strftime('%Y%m%d'),'limit':500}
    if league in ('NCAAB','NCAAF'): params['groups']=50 if league=='NCAAB' else 80
    url='https://site.api.espn.com/apis/site/v2/sports/'+LEAGUES[league]+'/scoreboard?'+urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'ForecastLabHistoricalResearch/3.0'}),timeout=15) as r: payload=json.load(r)
    return parse(league,day,payload,url)
def parse(league,day,payload,url):
    if not isinstance(payload.get('events'),list): raise ValueError('Unexpected scoreboard schema')
    games=[]
    for event in payload['events']:
        if not event.get('status',{}).get('type',{}).get('completed'): continue
        if event.get('status',{}).get('type',{}).get('state')!='post': continue
        try:
            c=event['competitions'][0]
            status=c.get('status',event['status']).get('type',{})
            if not status.get('completed') or not str(status.get('name','')).startswith('STATUS_FINAL'): continue
            teams={t['homeAway']:t for t in c['competitors']}
            h,a=teams['home'],teams['away']
            hs,as_=float(h['score']),float(a['score'])
            if not math.isfinite(hs+as_) or min(hs,as_)<0: continue
            actual=1 if hs>as_ else 0 if hs<as_ else .5
            games.append({'id':league+':'+str(event['id']),'league':league,'date':day.isoformat(),'home_id':str(h['team']['id']),'away_id':str(a['team']['id']),'home':h['team']['displayName'],'away':a['team']['displayName'],'home_score':hs,'away_score':as_,'actual':actual,'neutral':bool(c.get('neutralSite',False)),'source':url})
        except (KeyError,IndexError,ValueError,TypeError): continue
    return games
def evaluate(games):
    ratings=collections.defaultdict(lambda:1500.)
    count=collections.Counter(); out=[]; ties=0
    by_day=collections.defaultdict(list)
    for g in sorted(games,key=lambda g:(g['date'],g['id'])): by_day[g['date']].append(g)
    for day,batch in by_day.items():
        changes=collections.defaultdict(float); n=collections.Counter()
        for g in batch:
            h=(g['league'],g['home_id']); a=(g['league'],g['away_id']); rh,ra=ratings[h],ratings[a]
            adv=0 if g['neutral'] else 45
            p=1/(1+10**((ra-rh-adv)/400)); actual=g['actual']; delta=20*(actual-p)
            changes[h]+=delta; changes[a]-=delta; n[h]+=1;n[a]+=1
            if actual==.5: ties+=1;continue
            if min(count[h],count[a])<5: continue
            out.append({**g,'p_home':round(p,6),'confidence':round(max(p,1-p),6),'predicted':g['home'] if p>=.5 else g['away'],'correct':int((p>=.5)==(actual==1)),'rating_home':round(rh,1),'rating_away':round(ra,1),'home_advantage':adv,'prior_home':count[h],'prior_away':count[a],'version':VERSION})
        for k,v in changes.items():ratings[k]+=v
        count.update(n)
    return out,ties
def atomic(path,value):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=1),encoding='utf-8');temp.replace(path)
def main():
    p=argparse.ArgumentParser();p.add_argument('--days',type=int,default=45);args=p.parse_args()
    if not 1<=args.days<=365: p.error('days must be 1–365')
    store=ROOT/'archive'/'games.json'; checkpoint=ROOT/'archive'/'coverage.json'
    games={g['id']:g for g in json.loads(store.read_text()) if g['date']<=cutoff().isoformat()}
    covered=set(json.loads(checkpoint.read_text()))
    errors=[]; attempted=0; successful=0
    for i in reversed(range(args.days)):
        day=cutoff()-dt.timedelta(days=i)
        for league in LEAGUES:
            key=league+'|'+day.isoformat()
            if key in covered and i>=3:continue
            attempted+=1
            try:
                rows=fetch(league,day);successful+=1;covered.add(key)
                for g in rows: games[g['id']]=g
            except Exception as e:
                errors.append({'league':league,'date':day.isoformat(),'message':str(e)[:180]});print(key,str(e),file=sys.stderr)
    raw=sorted(games.values(),key=lambda g:(g['date'],g['id'])); atomic(store,raw);atomic(checkpoint,sorted(covered))
    rows,ties=evaluate(raw)
    atomic(ROOT/'site'/'data.json',{'version':VERSION,'generated_at':dt.datetime.now(UTC).isoformat(),'historical_through':cutoff().isoformat(),'leagues':list(LEAGUES),'raw_count':len(raw),'tie_count':ties,'coverage_count':len(covered),'attempted':attempted,'successful':successful,'errors':errors,'rows':rows,'demo':False})
    print(f'{len(raw)} final events; {len(rows)} evaluated; {len(errors)} errors')
if __name__=='__main__':main()
