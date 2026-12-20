// Packaged inside gm2017.html. The same mailbox enforces all rules on both UIs.
var storyPanel=(function(){
  var root=byId('storyPanel'), host=root, pane=0, model=null;
  var covers=/*STORY_COVERS*/ null;
  var titles=['主线剧情','外传进度','挑战与轮换','樱色轮回'];
  var tiers=['未选择','普通','困难','噩梦'];
  var prefs=[{},{}],cycle=1,part=0;
  function node(parent,tag,text,cls){
    var el=document.createElement(tag);
    if(cls)el.className=cls;
    el.textContent=text||'';parent.appendChild(el);return el;
  }
  function btn(parent,text,click){
    var b=node(parent,'button',text);b.onclick=click;return b;
  }
  function choose(parent,text,rows,selected,change){
    var el=node(node(parent,'label',text),'select');
    el.setAttribute('aria-label',text);
    rows.forEach(function(row){option(el,String(row[0]),row[1]);});
    el.value=String(selected);
    el.onchange=function(){change(Number(el.value));};
    return el;
  }
  function group(){return node(host,'div','','gmRow');}
  function image(parent,kind,id,cls){
    var src=covers.previews[covers.index[kind][id]];
    if(!src)return;
    var img=node(parent,'img','',cls);
    img.alt='';img.src=src;
  }
  function poster(parent,kind,id,label,click){
    var tile=btn(parent,'',click);
    tile.className='gmPoster';
    image(tile,kind,id);
    node(tile,'span',label);
    return tile;
  }
  function preview(kind,rows,id,change){
    var selected=rows.filter(function(x){return x[0]===id;})[0];
    var name=kind==='sakura'?'目标 · 第 '+id+' 轮':selected[1];
    var title=kind==='story'?'选择主线章节':kind==='extra'?'选择外传篇章':'选择目标轮回';
    var sheet=node(root,'div','','gmSheet');
    host=node(sheet,'div','','gmControls');
    var open=poster(sheet,kind,id,name+' ▾',function(){
      sheet.textContent='';
      var box=node(sheet,'div','','gmControls'), bar=node(box,'div','','gmRow');
      node(bar,'strong',title);
      btn(bar,'返回',render);
      var gallery=node(box,'div','','gmGallery');
      rows.forEach(function(row){
        var item=poster(gallery,kind,row[0],row[1],function(){
          if(row[0]===id)render();else change(row[0]);
        });
        item.setAttribute('aria-pressed',String(row[0]===id));
      });
    });
    open.setAttribute('aria-label',title+'，'+name);
  }
  function receive(){
    model=state.story;
    var s=model.sakura;
    var active=s.parts.filter(function(v){return v.id===s.current;})[0];
    cycle=active?active.cycle:s.cycle;
    part=active?active.id:0;
    render();
  }
  function refresh(){
    if(busy)return;
    model=null;render();
    call({action:'story_state'},receive);
  }
  function confirmEdit(label,detail,request){
    if(busy)return;
    request.revision=model.revision;
    host=root;host.textContent='';
    node(host,'h3',label);
    node(host,'div',detail,'gmPreview');
    var bar=group();
    btn(bar,'取消',render);
    btn(bar,'确认修改',function(){
      if(busy)return;
      model=null;render();
      call(request,function(){receive();status('已保存。请退出当前玩法后重新进入。');});
    }).className='apply';
  }
  function progress(){
    var story=pane===0,kind=story?'story':'extra',sel=prefs[pane],names=[],total=0,done=0;
    var lines=model.lines.filter(function(x){return x.kind===kind;});
    lines.forEach(function(x){
      if(!names.some(function(n){return n[0]===x.chapter;})) names.push([x.chapter,x.name]);
      total+=x.stages.length;done+=x.stages.filter(function(v){return v[2];}).length;
    });
    var ch=sel.chapter||names[0][0];
    var groups=lines.filter(function(x){return x.chapter===ch;});
    var g=groups.filter(function(x){return x.difficulty===sel.tier;})[0]||groups[0];
    function chapter(v){prefs[pane]={chapter:v};render();}
    preview(kind,names,ch,chapter);
    var target=sel.level||g.stages[0][0], row=group();
    choose(row,'章节',names,ch,chapter);
    choose(row,'难度',groups.map(function(x){return [x.difficulty,tiers[x.difficulty]];}),
           g.difficulty,function(v){sel.tier=v;sel.level=0;render();});
    var stars=0,max=0,cleared=0;
    choose(row,'目标关卡',g.stages.map(function(v){
      stars+=v[3];max+=v[4];if(v[2])cleared++;
      return [v[0],v[1]+' · '+(v[2]?'已通关':v[5]?'已解锁':'未解锁')+(v[4]?' ★ '+v[3]+'/'+v[4]:'')];
    }),target,function(v){sel.level=v;render();});
    node(host,'p','总进度 '+done+'/'+total+'　当前难度 '+cleared+'/'+g.stages.length+'　★ '+stars+'/'+max);
    var bar=group();
    function operation(label,op,detail){
      return btn(bar,label,function(){
        confirmEdit(label,detail+'\n已领奖励和已用次数不变。'+(op==='restore'?'将覆盖后续剧情进度。':'保存本次操作前的进度，替换同一范围的上次备份。'),
          {action:'story_edit',kind:kind,chapter:ch,difficulty:g.difficulty,option:op,target:target});
      });
    }
    var selected=g.stages.filter(function(v){return v[0]===target;})[0];
    operation(selected[5]?'目标已解锁':'解锁到所选关卡','unlock',
        '补齐 '+g.name+' · '+tiers[g.difficulty]+' · '+selected[1]+' 的前置条件。').disabled=selected[5];
    operation('当前难度满星','max',g.name+' · '+tiers[g.difficulty]+' 将通关满星。');
    operation(story?'本章满星':'本篇满星','chapter',g.name+' 全部剧情难度将通关满星。');
    if(story)operation('全部主线满星','all','所有主线章节及难度将通关满星。');
    bar=group();
    var scope=story?'全部主线':g.name;
    operation('恢复上次修改前进度','restore','恢复范围为'+scope+'。').disabled=
        model.backups.indexOf(story?'story':'extra'+ch)<0;
    operation(story?'重置主线至 1-1':'重置本篇进度','reset','将清除'+scope+'剧情通关记录及星级。').className='danger';
    node(host,'small',story?'满星不会补发奖励。恢复和重置作用于全部主线。':'只调整固定剧情，保留挑战、探索和幻境。');
  }
  function rotation(){
    var c=model.challenge,r=model.rotation,bar;
    image(host,'extra',7,'gmChallengeArt');
    node(host,'h3','卡莲幻想 VII · '+tiers[c.difficulty]+(c.total?'　'+c.done+'/'+c.total:''));
    node(host,'p','锁定 '+c.heroes+' 人、'+c.weapons+' 件武器、'+c.stigmata+' 件圣痕。'+
        (c.reward?'本周奖励已锁定为'+tiers[c.reward]+'。':'获得首份周奖励后锁定难度。'));
    bar=group();
    function reset(n){
      confirmEdit(n?'切换为'+tiers[n]:'重置挑战与锁定',
          '清除本周挑战进度，解除角色和装备锁定。保留永久解锁、已领取和待补发奖励。'+
          (c.reward?'本周仅'+tiers[c.reward]+'可继续获得周奖励。':''),
          {action:'story_challenge',target:n});
    }
    btn(bar,'重置挑战与锁定',function(){reset(0);}).disabled=!c.difficulty;
    c.choices.forEach(function(n){btn(bar,'选择'+tiers[n],function(){reset(n);});});
    if(!c.choices.length)node(bar,'small','尚未解锁挑战难度');
    function summary(ids){
      return ids.map(function(id){
        var v=r.daily.filter(function(a){return a.id===id;})[0];
        return v.area+' · '+v.name;
      }).join('\n');
    }
    function change(title,k,v,description){
      confirmEdit(title,description+'\n不重置进度、次数或奖励。返回主界面再进入外传查看。',
          {action:'story_rotation',kind:k,target:v});
    }
    node(host,'h3','每日探索与记忆幻境');
    bar=group();
    [1,2].forEach(function(ch){
      var options=[[0,'选择关卡…']];
      r.daily.forEach(function(a){if(a.chapter===ch)options.push([a.id,a.area+' · '+a.name]);});
      choose(bar,ch===1?'轩辕刺杀':'蚩尤秘境',options,0,function(id){
        if(!id)return;
        var a=r.daily.filter(function(x){return x.id===id;})[0];
        change('指定 '+a.name,'daily',id,'以下关卡将同时开放，次日 04:00 恢复自动。\n'+summary(r.orders[a.offset]));
      });
    });
    choose(bar,'记忆幻境',[[0,'选择幻境…']].concat(r.weekly.map(function(a){return [a.id,a.name];})),0,function(id){
      if(id)change('指定 '+r.weekly[id-31001].name,'weekly',id,'下周一 04:00 恢复自动。');
    });
    node(host,'p','本周 '+r.weekly[r.trial-31001].name+(r.temporary.trial_weeks?'（指定中）':''));
    var info=node(host,'details');
    node(info,'summary','查看今日 13 个探索位置'+(r.temporary.exploration_days?'（指定中）':''));
    node(info,'div',summary(r.today),'gmPreview');
    bar=group();
    function advanced(label,k,count,unit){
      var options=[[0,'自动']];
      for(var i=1;i<count;i++)options.push([i,'+'+i+unit]);
      if(r.temporary[k])options.unshift([-1,'指定中']);
      choose(bar,label,options,r.temporary[k]?-1:r.offsets[k],function(v){
        if(v>=0)change(label,k,v,v?'持续提前 '+v+' '+unit+'，替换临时指定。':'恢复该项自动轮换。');
      });
    }
    advanced('探索偏移','exploration_days',7,'天');
    advanced('试炼偏移','trial_weeks',4,'周');
    btn(bar,'恢复自动轮换',function(){change('恢复自动轮换','auto',0,'清除两种临时指定及长期偏移。');});
    node(host,'small','按北京时间 04:00 刷新。高级偏移持续生效。');
  }
  function sakura(){
    var s=model.sakura,current=s.parts.filter(function(v){return v.id===s.current;})[0];
    var cycles=[[1,'第一轮'],[2,'第二轮'],[3,'第三轮'],[4,'第四轮']];
    function changeCycle(n){cycle=n;part=0;render();}
    preview('sakura',cycles,cycle,changeCycle);
    node(host,'p','当前第 '+s.cycle+' 轮 · '+(current?current.name:'剧情已完成')+'　'+s.done+'/'+s.parts.length);
    var bar=group();
    choose(bar,'轮回',cycles,cycle,changeCycle);
    var parts=s.parts.filter(function(v){return v.cycle===cycle;});
    if(!part)part=parts[0].id;
    choose(bar,'主线任务',parts.map(function(v){return [v.id,v.id+' · '+v.name];}),part,
      function(n){part=n;render();});
    function set(n){
      var row=s.parts.filter(function(v){return v.id===n;})[0];
      confirmEdit('切换至第 '+row.cycle+' 轮 · '+row.id+' · '+row.name,'只重设轮回剧情。跳过任务不补发奖励，回退不重复发奖。',
          {action:'story_sakura',target:n});
    }
    bar=group();
    btn(bar,'切换至所选任务',function(){set(part);});
    btn(bar,'重置轮回剧情',function(){set(s.parts[0].id);}).className='danger';
    node(host,'small','请在轮回地图外操作。已领取的奖励和其他委托保留。');
  }
  function render(){
    host=root;host.textContent='';
    var bar=group();
    titles.forEach(function(t,i){
      var b=btn(bar,t,function(){pane=i;render();});
      if(i===pane)b.className='apply';
    });
    btn(bar,'刷新',refresh);
    if(!model){node(host,'small','请等待进度同步，操作失败时请刷新。');return;}
    if(pane<2)progress();else if(pane===2)rotation();else sakura();
  }
  return {refresh:refresh};
})();
