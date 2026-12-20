package local.bh3.server19probe.gm;

import android.app.AlertDialog;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.function.IntConsumer;
import org.json.JSONArray;
import org.json.JSONObject;

/** Live views and revision-checked edits. All rules and progress come from the running server. */
final class GmStoryTab {
    private static final String[] TABS={"主线剧情","外传进度","挑战与轮换","樱色轮回"};
    private static final String[] DIFF={"未选择","普通","困难","噩梦"};
    private final GmUi ui;
    private final GmCommands commands;
    private final GmStoryCovers covers;
    final LinearLayout view;
    private final LinearLayout body;
    private final ScrollView scroll;
    private final TextView[] tabs=new TextView[TABS.length];
    private final int[] chapter={1,1}, difficulty={1,1}, level={0,0};
    private int mode, cycle=1, part;
    private JSONObject state;

    GmStoryTab(GmUi ui,GmData data,GmArtwork artwork) {
        this.ui=ui; this.commands=data.commands;
        this.covers=new GmStoryCovers(ui,data.data,artwork);
        view=ui.col(); ui.pad(view,8);
        LinearLayout bar=ui.row();
        for(int i=0;i<TABS.length;i++) {
            final int n=i;
            tabs[i]=ui.button(TABS[i],()->{mode=n; render();});
            ui.add(bar,tabs[i],-2,26);ui.gap(bar,4);
        }
        ui.spring(bar);ui.add(bar,ui.button("刷新",this::refresh),-2,26);
        ui.add(view,bar,-1,26);ui.gap(view,6);
        body=ui.col();scroll=ui.scroll(view,body);
    }

    void refresh() {
        state=null; render();
        commands.send(GmCommands.command("story_state"),this::accept,message->{
            body.removeAllViews(); note(body,message+"，请点刷新重试",GmUi.RED);
        });
    }

    private void accept(JSONObject reply) {
        state=reply.optJSONObject("story");
        // A fresh snapshot supersedes any unconfirmed target, including after a reset.
        JSONObject sakura=state.optJSONObject("sakura");
        part=sakura.optInt("current");
        cycle=sakura.optInt("cycle",1);
        JSONArray parts=sakura.optJSONArray("parts");
        for(int i=0;i<parts.length();i++) {
            JSONObject item=parts.optJSONObject(i);
            if(item.optInt("id")==part){cycle=item.optInt("cycle");break;}
        }
        render();
    }

    private void render() {
        for(int i=0;i<TABS.length;i++)ui.style(tabs[i],mode==i);
        body.removeAllViews();scroll.scrollTo(0,0);
        if(state==null){note(body,"正在读取当前进度…",GmUi.DIM);return;}
        if(mode<2)progress();
        else if(mode==2)challenge();
        else sakura();
    }

    private void note(LinearLayout host,String message,int color) {
        ui.add(host,ui.label(message,11,color),-1,21);
    }

    private LinearLayout row(LinearLayout host) {
        LinearLayout line=ui.row();ui.add(host,line,-1,33);return line;
    }

    private TextView button(LinearLayout line,String label,Runnable action) {
        TextView b=ui.button(label,action);ui.single(b);
        b.setPadding(ui.px(7),0,ui.px(7),0);
        ui.add(line,b,-2,27);ui.gap(line,5);
        return b;
    }

    private void pick(String title,List<String> items,IntConsumer action) {
        new AlertDialog.Builder(ui.activity).setTitle(title)
            .setItems(items.toArray(new String[0]),(d,i)->action.accept(i))
            .setNegativeButton("取消",null).show();
    }

    private void confirm(String title,String message,JSONObject command) {
        final String revision=state.optString("revision");
        new AlertDialog.Builder(ui.activity).setTitle(title).setMessage(message)
            .setNegativeButton("取消",null).setPositiveButton("确认",(d,i)->{
                try {command.put("revision",revision);}
                catch(org.json.JSONException ex){throw new IllegalArgumentException(ex);}
                commands.send(command,reply->{
                    accept(reply);
                    ui.toast("已保存，请退出当前玩法后重新进入");
                },error->{ui.toast(error);refresh();});
            }).show();
    }

    private boolean hasBackup(String key) {
        JSONArray list=state.optJSONArray("backups");
        for(int i=0;i<list.length();i++)if(key.equals(list.optString(i)))return true;
        return false;
    }

    private void edit(String op,String title,String detail) {
        String warning="restore".equals(op)?"将覆盖此后推进的关卡进度。":
            "将保存本次修改前的进度，替换同一范围的上次备份。";
        confirm(title,detail+"\n\n"+warning+"已领取的奖励和已用次数不会重置。请返回主界面后重新进入。",
            GmCommands.command("story_edit","kind",mode==0?"story":"extra","option",op,
                "chapter",chapter[mode],"difficulty",difficulty[mode],"target",level[mode]));
    }

    private void progress() {
        final int m=mode;
        String kind=m==0?"story":"extra";
        JSONArray lines=state.optJSONArray("lines");
        List<JSONObject> groups=new ArrayList<>();
        List<String> names=new ArrayList<>();
        List<Integer> ids=new ArrayList<>();
        int total=0,done=0;
        for(int i=0;i<lines.length();i++){
            JSONObject g=lines.optJSONObject(i);
            if(!kind.equals(g.optString("kind")))continue;
            int ch=g.optInt("chapter");
            if(!ids.contains(ch)){ids.add(ch);names.add(g.optString("name"));}
            if(ch==chapter[m])groups.add(g);
            JSONArray list=g.optJSONArray("stages");
            total+=list.length();
            for(int j=0;j<list.length();j++)if(list.optJSONArray(j).optBoolean(2))done++;
        }
        if(groups.isEmpty()){note(body,"未找到当前章节，请刷新。",GmUi.RED);return;}
        String title=groups.get(0).optString("name");
        Runnable pickChapter=()->covers.gallery(body,kind,m==0?"选择主线章节":"选择外传篇章",
                ids,names,chapter[m],id->{
                    if(chapter[m]!=id){chapter[m]=id;difficulty[m]=1;level[m]=0;}
                    render();
                },this::render);
        LinearLayout controls=covers.withPreview(body,kind,chapter[m],title,pickChapter);
        LinearLayout box=ui.card(8);ui.add(controls,box,-1,-2);
        LinearLayout bar=row(box);
        button(bar,title+"  ▾",pickChapter);
        for(JSONObject g:groups){
            int n=g.optInt("difficulty");
            TextView tab=button(bar,DIFF[n],()->{difficulty[m]=n;level[m]=0;render();});
            ui.chip(tab,difficulty[m]==n);
        }
        ui.spring(bar);ui.add(bar,ui.label("总进度  "+done+" / "+total,11,GmUi.DIM),-2,24);
        JSONObject group=groups.get(0);
        for(JSONObject g:groups)if(g.optInt("difficulty")==difficulty[m])group=g;
        difficulty[m]=group.optInt("difficulty");
        JSONArray stages=group.optJSONArray("stages");
        int count=0,stars=0,max=0,index=0;
        List<String> labels=new ArrayList<>();
        for(int i=0;i<stages.length();i++) {
            JSONArray stage=stages.optJSONArray(i);
            boolean clear=stage.optBoolean(2);
            if(clear)count++;
            int have=stage.optInt(3), limit=stage.optInt(4);
            stars+=have;max+=limit;
            labels.add(stage.optString(1)+"   "+(clear?"已通关":stage.optBoolean(5)?"已解锁":"未解锁")
                +(limit>0?"   ★ "+have+"/"+limit:""));
            if(stage.optInt(0)==level[m])index=i;
        }
        level[m]=stages.optJSONArray(index).optInt(0);
        bar=row(box);
        TextView choose=ui.button(labels.get(index)+"  ▾",()->pick("选择关卡",labels,i->{
            level[m]=stages.optJSONArray(i).optInt(0);render();
        }));
        ui.single(choose);ui.add(bar,choose,194,27);ui.gap(bar,8);
        ui.add(bar,ui.label("通关  "+count+"/"+stages.length()+"     ★  "+stars+"/"+max,12,GmUi.BLUE),-2,25);
        String groupName=title+" · "+DIFF[difficulty[m]];
        String target=stages.optJSONArray(index).optString(1);
        bar=row(box);
        boolean open=stages.optJSONArray(index).optBoolean(5);
        TextView unlock=button(bar,open?"目标已解锁":"解锁到所选关卡",
            ()->edit("unlock","解锁 "+target,groupName+"，只补齐前置条件，保留目标关进度。"));
        ui.enabled(unlock,!open);
        button(bar,"当前难度满星",()->edit("max","当前难度满星",groupName+" 的关卡将全部通关满星。"));
        button(bar,m==0?"本章满星":"本篇满星",()->edit("chapter","全部难度满星",title+" 的所有剧情难度将全部通关满星。"));
        if(m==0)button(bar,"全部主线满星",()->edit("all","全部主线满星","所有主线章节及难度将全部通关满星。"));
        String scope=m==0?"全部主线":title;
        ui.gap(controls,5);bar=row(controls);
        TextView restore=button(bar,"恢复上次修改前进度",()->edit("restore","恢复进度","恢复范围为"+scope+"。"));
        ui.enabled(restore,hasBackup(m==0?"story":"extra"+chapter[m]));
        TextView reset=button(bar,m==0?"重置主线至 1-1":"重置本篇进度",
            ()->edit("reset","重置进度","清除"+scope+"的剧情通关记录及星级。"));
        reset.setTextColor(GmUi.RED);
        note(controls,m==0?"满星不会补发奖励。恢复与重置作用于全部主线。":"只调整本篇固定剧情，保留空间挑战、记忆幻境和每日探索。",GmUi.DIM);
    }

    private void challenge() {
        JSONObject c=state.optJSONObject("challenge"),r=state.optJSONObject("rotation");
        int n=c.optInt("difficulty"),reward=c.optInt("reward");
        LinearLayout card=ui.card(6);ui.add(body,card,-1,-2);
        LinearLayout header=ui.row(),info=ui.col();
        ui.add(card,header,-1,-2);
        header.addView(info,new LinearLayout.LayoutParams(0,-2,1f));
        ui.gap(header,6);ui.add(header,covers.image("extra",7),44,62);
        LinearLayout bar=row(info);
        ui.add(bar,ui.title("卡莲幻想 VII    "+DIFF[n]+(n==0?"":"  "+c.optInt("done")+"/"+c.optInt("total"))),-2,25);
        ui.spring(bar);
        TextView reset=button(bar,"重置挑战与锁定",()->resetChallenge(0,reward));
        ui.enabled(reset,n!=0);
        JSONArray choices=c.optJSONArray("choices");
        TextView pick=button(bar,"选择难度",()->{
            List<String> list=new ArrayList<>();
            for(int i=0;i<choices.length();i++)list.add(DIFF[choices.optInt(i)]);
            pick("选择已解锁难度",list,i->resetChallenge(choices.optInt(i),reward));
        });
        ui.enabled(pick,choices.length()>0);
        note(info,"锁定  "+c.optInt("heroes")+" 人  ·  "+c.optInt("weapons")+" 件武器  ·  "+c.optInt("stigmata")
            +" 件圣痕      "+(choices.length()==0?"挑战尚未解锁":reward==0?"本周奖励未锁定":"本周奖励已锁定为"+DIFF[reward]),GmUi.DIM);
        ui.gap(body,5);
        bar=row(body);
        button(bar,"轩辕刺杀",()->chooseDaily(r,1));
        button(bar,"蚩尤秘境",()->chooseDaily(r,2));
        button(bar,trialName(r)+"  ▾",()->chooseWeekly(r));
        button(bar,"查看今日排期",()->new AlertDialog.Builder(ui.activity).setTitle("今日探索")
            .setMessage(schedule(r,r.optJSONArray("today"))).setPositiveButton("关闭",null).show());
        bar=row(body);
        button(bar,"探索 "+offset(r,"exploration_days","天")+" ▾",()->advanced("exploration_days",7,"天"));
        button(bar,"试炼 "+offset(r,"trial_weeks","周")+" ▾",()->advanced("trial_weeks",4,"周"));
        button(bar,"恢复自动轮换",()->rotate("auto",0,"恢复自动轮换","清除探索与试炼的临时指定及长期偏移。"));
        note(body,"指定关卡会切换整组排期。探索次日、幻境下周一北京时间 04:00 恢复自动。",GmUi.DIM);
        note(body,"高级偏移持续生效。切换排期不刷新挑战次数、进度或奖励。",GmUi.DIM);
    }

    private void resetChallenge(int n,int reward) {
        confirm(n==0?"重置本周挑战":"选择"+DIFF[n]+"难度",
            "将清除本周挑战进度并解除角色和装备锁定。永久解锁、已领和待补发奖励保留。\n\n"
            +(reward==0?"本周首次获得周奖励后锁定奖励难度。":"本周仅"+DIFF[reward]+"难度可继续获得周奖励。"),
            GmCommands.command("story_challenge","target",n));
    }

    private String offset(JSONObject r,String key,String unit) {
        int n=r.optJSONObject("offsets").optInt(key);
        return r.optJSONObject("temporary").optBoolean(key)?"指定中":n==0?"自动":"+"+n+unit;
    }

    private void rotate(String kind,int target,String title,String detail) {
        confirm(title,detail+"\n\n不重置进度或次数。回到主界面后重新进入外传。",
            GmCommands.command("story_rotation","kind",kind,"target",target));
    }

    private void advanced(String key,int count,String unit) {
        List<String> labels=new ArrayList<>();labels.add("自动");
        for(int i=1;i<count;i++)labels.add("+"+i+unit);
        pick("高级偏移 · 持续生效",labels,i->rotate(key,i,"调整轮换",i==0?"恢复该项自动排期。":"每天或每周依次轮换，持续提前 "+i+" "+unit+"。"));
    }

    private String schedule(JSONObject r,JSONArray ids) {
        JSONArray list=r.optJSONArray("daily");
        StringBuilder text=new StringBuilder();
        for(int i=0;i<ids.length();i++)for(int j=0;j<list.length();j++) {
            JSONObject a=list.optJSONObject(j);
            if(a.optInt("id")==ids.optInt(i)){
                if(text.length()>0)text.append('\n');
                text.append(a.optString("area")).append("  ·  ").append(a.optString("name"));
                break;
            }
        }
        return text.toString();
    }

    private void chooseDaily(JSONObject r,int chapter) {
        JSONArray list=r.optJSONArray("daily");
        List<String> labels=new ArrayList<>();List<JSONObject> values=new ArrayList<>();
        for(int i=0;i<list.length();i++){
            JSONObject a=list.optJSONObject(i);
            if(a.optInt("chapter")==chapter){
                labels.add(a.optString("area")+" · "+a.optString("name"));values.add(a);
            }
        }
        pick(chapter==1?"轩辕刺杀":"蚩尤秘境",labels,i->{
            JSONObject a=values.get(i);
            rotate("daily",a.optInt("id"),a.optString("name")+" · 同期探索",
                schedule(r,r.optJSONArray("orders").optJSONArray(a.optInt("offset")))+"\n次日 04:00 恢复自动。");
        });
    }

    private String trialName(JSONObject r) {
        return r.optJSONArray("weekly").optJSONObject(r.optInt("trial")-31001).optString("name");
    }

    private void chooseWeekly(JSONObject r) {
        JSONArray list=r.optJSONArray("weekly");
        List<String> labels=new ArrayList<>();
        for(int i=0;i<list.length();i++)labels.add(list.optJSONObject(i).optString("name"));
        pick("记忆幻境",labels,i->rotate("weekly",list.optJSONObject(i).optInt("id"),
            labels.get(i),"本周切换为"+labels.get(i)+"，下周一 04:00 恢复自动。"));
    }

    private void sakura() {
        JSONObject data=state.optJSONObject("sakura");
        JSONArray parts=data.optJSONArray("parts");
        List<String> labels=new ArrayList<>();List<Integer> values=new ArrayList<>();
        String current="剧情已完成";
        for(int i=0;i<parts.length();i++) {
            JSONObject p=parts.optJSONObject(i);
            if(p.optInt("id")==data.optInt("current")) current=p.optString("name");
            if(p.optInt("cycle")==cycle){
                labels.add(p.optInt("id")+"  "+p.optString("name"));values.add(p.optInt("id"));
            }
        }
        if(!values.contains(part))part=values.get(0);
        Runnable pickCycle=()->covers.gallery(body,"sakura","选择目标轮回",
                Arrays.asList(1,2,3,4),Arrays.asList("第 1 轮","第 2 轮","第 3 轮","第 4 轮"),
                cycle,id->{cycle=id;render();},this::render);
        LinearLayout controls=covers.withPreview(body,"sakura",cycle,"目标 · 第 "+cycle+" 轮",pickCycle);
        LinearLayout card=ui.card(8);ui.add(controls,card,-1,-2);
        ui.add(card,ui.title("当前第 "+data.optInt("cycle")+" 轮    "+current+"    ·    已完成 "+data.optInt("done")+"/"+parts.length()),-1,24);
        LinearLayout bar=row(card);
        for(int i=1;i<=4;i++){
            final int n=i;
            ui.chip(button(bar,"第 "+n+" 轮",()->{cycle=n;render();}),cycle==i);
        }
        bar=row(card);
        TextView choose=ui.button(labels.get(values.indexOf(part))+"  ▾",()->pick("选择主线任务",labels,i->{
            part=values.get(i);render();
        }));
        ui.single(choose);ui.add(bar,choose,-1,27);
        bar=row(card);
        button(bar,"切换至所选任务",()->setPart(part,"第 "+cycle+" 轮 · "+labels.get(values.indexOf(part))));
        button(bar,"重置轮回剧情",()->setPart(parts.optJSONObject(0).optInt("id"),"第一轮起点")).setTextColor(GmUi.RED);
        ui.gap(controls,6);
        note(controls,"请在轮回地图外操作。只调整主线剧情，保留奖励记录和其他委托。",GmUi.DIM);
        note(controls,"跳过任务不会补发奖励，回退不会重复发奖。",GmUi.DIM);
    }

    private void setPart(int target,String label) {
        confirm("切换至"+label,"将重设轮回主线任务进度。保留已领取奖励，跳过的剧情不补发奖励。",
            GmCommands.command("story_sakura","target",target));
    }
}
