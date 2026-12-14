"""User-approved offline Endless simulation; opt-in catalog, native 1.9 wire."""
from copy import deepcopy
from pathlib import Path
import hashlib,json,time
import server19_endless_rules as rules
import server19_endless_war as war
import server19_endless_bots as opponents
from server19_endless_clock import calendar, effective_now, tick
import server19_stage as stage
import server19_protocol as proto
import server19_gm as gm

CATALOG=None
INFINITE_LEADERS=('第二名别凹了？','差一秒你不凹？','没第一我睡不着啊！！')
REQUESTS=frozenset(('GetEndlessDataReq','EndlessStageBeginReq','EndlessStageEndReq',
 'GetLastEndlessRewardDataReq','UseEndlessItemReq','GetEndlessAvatarHpReq','GetEndlessTopGroupReq'))

def configure(path):
 global CATALOG
 CATALOG=json.loads(Path(path).read_bytes())
 assert CATALOG['floors'] in (25,33) and len(CATALOG['groups'])==7

def seed(*parts):return int(hashlib.sha256(':'.join(map(str,parts)).encode()).hexdigest()[:12],16)

def best_floor_time(s):
 value=s.get('best_floor33_seconds')
 if value is None:
  # Recover an actually recorded pre-upgrade clear, never invent an old time.
  old=(s.get('last_end') or {}).get('response',{})
  if old.get('progress')==33 and old.get('end_status')==1:value=old.get('stage_pass_time')
 return value if type(value) is int and 0<value<2**32-s['begin'] else None

def players(a,s,now):
 best=best_floor_time(s)
 rank_time=(s['begin']+best if best else s['end']) if s['progress']==33 else s['progress_time']
 result=[dict(uid=a['uid'],progress=s['progress'],max_progress=s['max_progress'],progress_time=rank_time,
 hidden_expire_time=s['hidden_until'],hidden_item_id=s.get('hidden_item',0),wait_effect_item_list=deepcopy(s['effects']),
 wait_burst_bomb_list=[])]
 opponents.advance(a,s,now,CATALOG,INFINITE_LEADERS,best_floor_time(s))
 for bot in s['bots']:
  player={k:bot[k] for k in ('uid','progress','max_progress','progress_time')}
  until=bot.get('hidden_until',0)
  player.update(hidden_expire_time=until if until>now else 0,wait_effect_item_list=deepcopy(bot.get('effects',[])),wait_burst_bomb_list=[])
  if until>now:player['hidden_item_id']=bot['hidden_item']
  result.append(player)
 for row in result:
  row['wait_burst_bomb_list']=war.waiting(s,row['uid'],now)
 return sorted(result,key=lambda r:(-r['progress'],r['progress_time'],r['uid']))

def ranks(a,s,now):
 return {p['uid']:i for i,p in enumerate(players(a,s,now))}

def brief(a):
 s=a.get('endless_runtime',{})
 return [dict(uid=b['uid'],nickname=b['nickname'],level=a['main']['level'],avatar_id=b['avatar_id'],avatar_star=1,
 avatar_level=a['main']['level'],avatar_combat=1000+i*50,last_login_time=b['last_login_time']) for i,b in enumerate(s['bots'])]+[
 dict(uid=a['uid'],nickname=a['main'].get('nickname','TEST1'),level=a['main']['level'],avatar_id=101,avatar_star=1,avatar_level=a['main']['level'])]

def state(a,now,session_id=None):
 sampled=now
 now=effective_now(a,now)
 begin,end=calendar(now);s=a.get('endless_runtime')
 if s and s['begin']!=begin:
  if s['active']:
   # Period expiry cancels an old battle; it cannot settle into the new period.
   s['active']=None
  tick(s,s['end'],session_id)
  opponents.advance(a,s,s['end'],CATALOG,INFINITE_LEADERS,best_floor_time(s))
  war.settle(a,s,s['end'])
  rank=next(i+1 for i,p in enumerate(players(a,s,s['end'])) if p['uid']==a['uid'])
  old=s['group'];new=(7 if rank<=5 else 6) if old==7 else (old+1 if rank<=5 else max(1,old-1) if rank>15 else old)
  reward=dict(exp=0,scoin=10000*old,hcoin=40+20*old+(20 if new>old else 0),item_list=[])
  if s['max_progress'] and not any(r['begin_time']==s['begin'] for r in a.get('endless_rewards',[])):
   a.setdefault('endless_rewards',[]).append(dict(begin_time=s['begin'],group_level=old,rank=rank,
    progress=s['progress'],reward_type=1 if new>old else 3 if new<old else 2,
    reward_id=980000+old*10+(1 if new>old else 3 if new<old else 2),reward_list=[reward],cur_group_level=new,claimed=False))
  group=new
 else:group=s['group'] if s else 1
 if s is None or s['begin']!=begin:
  s=dict(begin=begin,end=end,group=group,progress=0,max_progress=0,progress_time=begin,active=None,
   hp=[],items=rules.initial_items(CATALOG),bots=[],effects=[],hidden_until=0,bot_penalties={},bombs=[],
   cooldowns={},wars=[],claimed_floors=[],last_end=None)
  a['endless_runtime']=s
 if CATALOG.get('climate_version')==1 and 'display_temperature' not in s:
  import server19_endless_climate
  server19_endless_climate.bind(a,s)
 tick(s,sampled,session_id)
 if 'summit_granted' not in s:
  s['summit_granted']=s['max_progress']>=33 or 33 in s['claimed_floors']
 rules.migrate_items(s,CATALOG)
 if 'bots' not in s:
  # Earlier builds generated fictional attacks on every page refresh.
  s['wars']=[w for w in s['wars'] if w.get('uid')==a['uid']][-30:]
  for key in ('simulated_war_sequence','entry_war_count','next_simulated_war'):
   s.pop(key,None)
 opponents.advance(a,s,now,CATALOG,INFINITE_LEADERS,best_floor_time(s))
 war.settle(a,s,now)
 if s['progress'] and not s['active'] and session_id is not None:
  war.act(a,s,now,ranks(a,s,now))
 if s['hidden_until']<=now:
  s['hidden_until']=0;s.pop('hidden_item',None)
 s['effects']=[x for x in s['effects'] if x['item_id'] in (rules.STRENGTH,rules.RESIST,rules.WEAKNESS) and (x['expire_time']==0 or x['expire_time']>now)]
 if s['active']:
  rules.consume_started_strength(s)
 for h in s['hp']:
  if h['next_recover_time'] and now>=h['next_recover_time']:
   ticks=1+(now-h['next_recover_time'])//3600;h['hp_percent']=min(100,h['hp_percent']+20*ticks)
   h['is_die']=h['hp_percent']==0;h['next_recover_time']=now+3600 if h['hp_percent']<100 else 0
 return s

def max_progress():
 return CATALOG['floors'] if CATALOG else 0

def inventory(s):
 return [dict(item_id=int(k),num=v) for k,v in s['items'].items()]

def first_clear_drop(s,floor):
 if floor in s['claimed_floors']:return []
 item=rules.drop_id(CATALOG,floor)
 rarity=next((i['rarity'] for i in CATALOG.get('items',[]) if i['ID']==item),1)
 return [dict(item_id=item,num=1,level=1,rarity=rarity)]

def data(a,s,now):
 return dict(retcode=0,group_id=seed(a['uid'],s['begin'])%100000+1,group_level=s['group'],begin_time=s['begin'],
 end_time=s['end'],close_time=s['end'],endless_data_list=players(a,s,now),brief_data_list=brief(a),uid=a['uid'],
 item_list=inventory(s),item_frozen_list=[dict(target_uid=int(k),frozen_time=v) for k,v in s['cooldowns'].items()],
 war_info_list=deepcopy(s['wars']),is_just_join=False,cur_progress_avatar_id_list=s['active']['team'] if s['active'] else [],
 cur_progress_item_id_list=[],random_seed=seed(s['begin'],s['group'])%2147483647,cur_top_group_level=7,top_group_player_num=20,
 top_group_promote_unlock_player_num=20,sin_type=1,burst_bomb_num=s.get('burst_bomb_num',0),bombed_num=s.get('bombed_num',0),avg_player_level=a['main']['level'],hard_level=temperature(s,now))

def temperature(s,now):
 fixed=gm.temperature_override()
 return fixed if fixed is not None else s.get('display_temperature',8+6*(s['group']-1)+min(10,max(0,int((now-s['begin'])/21600))))

def avatar_hp_snapshot(a):
 owned={r['avatar_id'] for r in a['avatar_list'] if r.get('star',0)>0}
 stored={r['avatar_id']:r for r in a.get('endless_runtime',{}).get('hp',[])}
 return dict(retcode=0,avatar_hp_list=[deepcopy(stored.get(i,dict(avatar_id=i,hp_percent=100,sp_percent=0,next_recover_time=0,is_die=False))) for i in sorted(owned)])

def war_packets(a):
 s=a['endless_runtime']
 updates=s.get('updates',[])
 if not updates:return []
 ids={i for row in updates for i in (row['uid'],row['target_uid'])}
 packets=[('EndlessPlayerDataUpdateNotify',dict(player_data=p)) for p in players(a,s,s['world_time']) if p['uid'] in ids]
 return packets+[('EndlessWarInfoNotify',dict(war_info=deepcopy(row))) for row in updates]

def notification_snapshot(name,a,retcode):
 # Native startup initializes every avatar to full HP; opening the Endless
 # page does not request HP. Supply its original HP packet after the data
 # response, and refresh stale preparation state on a rejected begin.
 if CATALOG is None or 'endless_runtime' not in a:return []
 if name in ('EndlessStageEndReq','UseEndlessItemReq') and retcode==0:
  s=a['endless_runtime']
  packets=[('EndlessItemDataUpdateNotify',{'item_list':inventory(s)})]
  packets.extend(war_packets(a))
  return packets
 if name=='EndlessStageBeginReq' and retcode==0:return war_packets(a)
 if (name=='GetEndlessDataReq' and retcode==0) or (name=='EndlessStageBeginReq' and retcode!=0):
  packets=[('GetEndlessAvatarHpRsp',avatar_hp_snapshot(a))]
  return packets
 return []

def _handle(name,a,v,now,session_id=None):
 if a['main']['level']<25:return {'retcode':3 if name=='GetEndlessDataReq' else 1}
 s=state(a,now,session_id)
 now=s['world_time']
 if name=='GetEndlessDataReq':return data(a,s,now)
 if name=='GetEndlessTopGroupReq':
  return dict(retcode=0,endless_data_list=players(a,s,now),brief_data_list=brief(a),war_info_list=deepcopy(s['wars']),hard_level=temperature(s,now))
 if name=='GetEndlessAvatarHpReq':
  return avatar_hp_snapshot(a)
 if name=='GetLastEndlessRewardDataReq':
  rows=a.get('endless_rewards',[])
  if not rows:return {'retcode':1}
  r=rows[-1]
  # Deliver all earned missed-period rewards once, but show the latest record.
  for reward in rows:
   if not reward['claimed']:
    for x in reward['reward_list']:
     for key in ('scoin','hcoin'):a['main'][key]=stage._u32(a['main'].get(key,0)+x[key],key)
    reward['claimed']=True
  return dict(retcode=0,**{k:deepcopy(x) for k,x in r.items() if k!='claimed'})
 if name=='EndlessStageBeginReq':
  team=v.get('avatar_id_list',[]);owned={r['avatar_id'] for r in a['avatar_list'] if r.get('star',0)>0}
  if not 1<=len(team)<=3 or len(set(team))!=len(team) or not set(team)<=owned or s['progress']>CATALOG['floors']:return {'retcode':1}
  if any(h['avatar_id'] in team and h['is_die'] for h in s['hp']):return {'retcode':1}
  if s['active']:
   if s['active']['team']!=team:return {'retcode':1}
   return deepcopy(s['active']['response'])
  buffs=[x['item_id'] for x in s['effects'] if x['effect_times']>0]
  begin_progress=min(s['progress'],CATALOG['floors']-1)
  if s['progress']<CATALOG['floors']:
   trap=war.player_trap(s,a['uid'],begin_progress+1,now)
   if trap:buffs.append(trap)
  best=best_floor_time(s)
  if best is not None:s['best_floor33_seconds']=best
  result=dict(retcode=0,progress=begin_progress,group_level=s['group'],drop_item_list=first_clear_drop(s,begin_progress+1),effect_item_id_list=buffs,
   is_re_begin=False,max_progress=s['max_progress'],is_collect_cheat_data=False,sum_sin_value=0,is_angry_burst=False,sin_type=1,ntr_avatar_list=[],hard_level=temperature(s,now))
  if s.get('hidden_item')==rules.HIDE:
   s['hidden_until']=0;s.pop('hidden_item',None)
  s['active']=dict(floor=begin_progress+1,team=team,started=now,response=deepcopy(result));s['last_end']=None
  # Commit the charge with this accepted begin. A transport retry receives
  # the cached active response, never another charge or a fresh battle.
  rules.consume_started_strength(s)
  return result
 if name=='EndlessStageEndReq':
  digest=hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest()
  if not s['active']:
   return deepcopy(s['last_end']['response']) if s['last_end'] and s['last_end']['digest']==digest else {'retcode':1}
  active=s['active'];status=v.get('end_status');hps=v.get('avatar_hp_list',[])
  # Native 1.9 voluntary exit sends 4, as in ordinary StageEndReqBody.
  # Accept it without victory rewards; persist HP/SP and close the battle.
  if status not in (1,2,3,4) or len({h['avatar_id'] for h in hps})!=len(hps):return {'retcode':1}
  seconds=v.get('stage_pass_time',0)
  if status==1 and active['floor']==33 and (type(seconds) is not int or not 0<seconds<2**32-s['begin']):return {'retcode':1}
  if any(h['avatar_id'] not in active['team'] or not 0<=h.get('hp_percent',0)<=100 or not 0<=h.get('sp_percent',0)<=100 for h in hps):return {'retcode':1}
  for h in hps:
   s['hp']=[x for x in s['hp'] if x['avatar_id']!=h['avatar_id']]
   s['hp'].append(dict(avatar_id=h['avatar_id'],hp_percent=h.get('hp_percent',0),sp_percent=h.get('sp_percent',0),
    is_die=h.get('hp_percent',0)==0,next_recover_time=now+3600 if h.get('hp_percent',0)<100 else 0))
  drops=[]
  if status==1:
   s.setdefault('decision_at',s['interaction_time']+180)
   war.settle(a,s,now,victory=True)
   floor=max(1,active['floor']-active.get('lost',0));previous=s['progress'];s['progress']=floor;s['max_progress']=max(s['max_progress'],floor)
   if floor>previous:s['progress_time']=now
   if floor==33:
    rules.grant_summit(s,now)
    best=best_floor_time(s);s['best_floor33_seconds']=min(best,seconds) if best is not None else seconds
   if floor not in s['claimed_floors']:
    a['main']['scoin']=stage._u32(a['main'].get('scoin',0)+1000*s['group'],'scoin')
    a['main']['hcoin']=stage._u32(a['main'].get('hcoin',0)+(5 if floor%5==0 else 0),'hcoin')
    # Server owns the grant, including battles started before the upgrade.
    drops=first_clear_drop(s,floor)
    key=str(drops[0]['item_id']);s['items'][key]=s['items'].get(key,0)+1
    s['claimed_floors'].append(floor)
   for effect in s['effects']:effect['effect_times']=max(0,effect['effect_times']-1)
   s['effects']=[x for x in s['effects'] if x['effect_times']]
  result=dict(retcode=0,progress=s['progress'],end_status=status,drop_item_list=drops,group_level=s['group'],stage_pass_time=v.get('stage_pass_time',0))
  s['active']=None;s['last_end']=dict(digest=digest,response=deepcopy(result));return result
 if name=='UseEndlessItemReq':
  iid=v.get('item_id');target=v.get('target_uid');cfg=next((r for r in CATALOG['items'] if r['ID']==iid),None)
  if not cfg or iid==rules.SUMMIT or not s['items'].get(str(iid),0) or s['active']:return {'retcode':1}
  kind=cfg['type']
  if kind in (2,3,4) and gm.abyss_mode()=='peace':return {'retcode':1}
  if kind in (1,3,5) and target in (None,0):target=a['uid']
  own=target==a['uid'];bot=target-900000000 if type(target) is int else -1
  if (kind in (1,3,5) and not own) or (kind in (2,4) and not 0<=bot<19):return {'retcode':1}
  if not own and s['cooldowns'].get(str(target),0)>now:return {'retcode':1}
  if not own and opponents.pinned(s,target):return {'retcode':1}
  if kind in (2,4) and not war.strike(a,s,ranks(a,s,now),a['uid'],target,iid,now):return {'retcode':1}
  if iid==rules.HIDE:
   if s['hidden_until']>now:return {'retcode':1}
   s.update(hidden_item=iid,hidden_until=now+rules.HIDE_SECONDS)
  if iid in rules.TRAPS:
   if not rules.place_trap(s,a['uid'],max(1,s['progress']),iid,now):return {'retcode':1}
  if rules.effect_charges(iid):
   if any(x['item_id']==iid and x['effect_times']>0 for x in s['effects']):return {'retcode':1}
   s['effects'].append(dict(item_id=iid,effect_times=rules.effect_charges(iid),expire_time=0))
  # Normal stealth ends only on successful use. Summit protection is separate.
  if iid!=rules.HIDE and s.get('hidden_item')==rules.HIDE:
   s.update(hidden_item=0,hidden_until=0)
  frozen=0 if own else now+rules.TARGET_COOLDOWN_SECONDS
  s['items'][str(iid)]-=1;s['cooldowns'][str(target)]=frozen;war.report(s,a['uid'],target,iid)
  return dict(retcode=0,target_uid=target,item_frozen_time=frozen,item_id=iid,group_level=s['group'])
 raise ValueError(name)

def response(name,account,values=None,*,account_path=None,now=None):
 if CATALOG is None or name not in REQUESTS:return None
 path=Path(account_path or stage.DEFAULT_ACCOUNT).resolve();now=int(time.time() if now is None else now)
 with stage._transaction_lock(path):
  before=stage._read(path,account);current=stage.copy_account(before)
  try:
   current.get('endless_runtime',{}).pop('updates',None)
   import server19_battle_session
   session=server19_battle_session.OWNERS.get(str(path))
   result=_handle(name,current,values or {},now,getattr(session,'endless_clock_id',None));proto.encode_message(name[:-3]+'Rsp',result)
  except (ValueError,TypeError,KeyError,OverflowError):result={'retcode':1}
  if result['retcode']==0:stage._save(path,before,current);stage._sync(account,current)
 return name[:-3]+'Rsp',result


def heartbeat(account,path,session):
 # Called only on an actual client frame, never on the GM mailbox polling loop.
 s=account.get('endless_runtime')
 if not CATALOG or not s or not session.logged_in or not (s.get('progress') or s.get('bombs')):return []
 now=int(time.time())
 if now>=s['end'] or s.get('interaction_session_id')!=session.endless_clock_id:return []
 delta=now-s.get('interaction_sample_time',now)
 if delta<min([30]+[max(1,b['deadline']-s['interaction_time']) for b in s['bombs']]):return []
 with stage._transaction_lock(path):
  before=stage._read(path,account);current=stage.copy_account(before)
  actual=current.get('endless_runtime',{})
  if actual.get('interaction_session_id')!=session.endless_clock_id or actual.get('begin')!=s['begin']:return []
  actual.pop('updates',None)
  state(current,now,session.endless_clock_id)
  packets=war_packets(current)
  for name,value in packets:proto.encode_message(name,value)
  stage._save(path,before,current);stage._sync(account,current)
  return packets
