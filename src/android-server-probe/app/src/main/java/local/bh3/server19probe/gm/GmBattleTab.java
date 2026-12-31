package local.bh3.server19probe.gm;

import android.app.AlertDialog;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.*;

final class GmBattleTab {
    final LinearLayout view;
    private final GmUi ui;
    private final GmData data;
    private final GmArtwork art;
    private final FrameLayout content;
    private final TextView[] tabs=new TextView[4];
    private final TextView locked, practice;
    private final View abyss, arena, interaction, bossRush;
    private int mode;
    private static final String[] BOSSES={"帕凡提","教父军团","卡莲","绯狱丸","RPC-6626","阿湿波","地藏御魂","被诅咒的英魂","影骑士·月轮"};
    GmBattleTab(GmUi ui,GmData data,GmArtwork art) {
        this.ui=ui; this.data=data; this.art=art;
        view=ui.col(); ui.pad(view,10);
        LinearLayout bar=ui.row(); ui.add(view,bar,-1,26); ui.gap(view,8);
        tabs[0]=ui.button("深渊",()->select(0)); tabs[1]=ui.button("记忆战场",()->select(1));
        ui.add(bar,tabs[0],-2,25); ui.gap(bar,3); ui.add(bar,tabs[1],-2,25);
        tabs[2]=ui.button("深渊互动",()->select(2));
        ui.gap(bar,3); ui.add(bar,tabs[2],-2,25);
        tabs[3]=ui.button("深层战场",()->select(3));
        ui.gap(bar,3); ui.add(bar,tabs[3],-2,25);
        ui.spring(bar);
        practice=ui.button("模拟挑战",this::choosePractice);
        ui.add(bar,practice,-2,25);
        content=new FrameLayout(ui.activity); ui.weight(view,content,1);
        abyss=abyss(); arena=new Arena().view; interaction=interaction(); bossRush=bossRushPanel();
        locked=ui.label("",14,GmUi.DIM); locked.setGravity(Gravity.CENTER);
        for(View v:new View[]{abyss,arena,interaction,bossRush,locked}) content.addView(v,new FrameLayout.LayoutParams(-1,-1));
        data.observers.add(()->select(mode));
        select(0);
    }

    private void select(int index) {
        mode=index;
        boolean loaded=data.section("gameplay").has("effective_begin");
        abyss.setVisibility(loaded&&index==0?View.VISIBLE:View.GONE);
        arena.setVisibility(loaded&&index==1?View.VISIBLE:View.GONE);
        interaction.setVisibility(loaded&&index==2?View.VISIBLE:View.GONE);
        bossRush.setVisibility(loaded&&index==3?View.VISIBLE:View.GONE);
        JSONObject arenaState=data.section("gameplay").optJSONObject("current_exboss");
        practice.setVisibility(index==1&&arenaState!=null?View.VISIBLE:View.GONE);
        if(arenaState!=null) {
            int tier=arenaState.optInt("practice");
            practice.setText(tier==0?"模拟挑战":"模拟中 · "+tier+" 阶");
            ui.enabled(practice,arenaState.optBoolean("available")&&!arenaState.optBoolean("active")
                &&!arenaState.optBoolean("practice_active"));
            ui.style(practice,tier>0);
        }
        locked.setVisibility(loaded?View.GONE:View.VISIBLE);
        locked.setText("正在读取深渊与战场");
        for(int i=0;i<tabs.length;i++) ui.style(tabs[i],i==index);
    }

    private void choosePractice() {
        JSONObject state=data.section("gameplay").optJSONObject("current_exboss");
        if(state==null) return;
        String[] choices={"正式挑战","模拟 · 第 1 阶","模拟 · 第 2 阶","模拟 · 第 3 阶","模拟 · 第 4 阶","模拟 · 第 5 阶"};
        int[] tier={state.optInt("practice")};
        new AlertDialog.Builder(ui.activity)
            .setTitle("记忆战场 · 选择挑战模式")
            .setSingleChoiceItems(choices,tier[0],(dialog,index)->tier[0]=index)
            .setNegativeButton("取消",null)
            .setPositiveButton("下一步",(dialog,which)->{
                if(tier[0]==state.optInt("practice")) return;
                String message=tier[0]==0?"恢复正式次数和装备锁定，成绩与奖励正常结算。":
                    "本周三名首领均使用所选难度，可反复挑战。模拟不扣次数、不锁角色或装备、不计排名、不发奖励。排行榜显示正式成绩。重启游戏恢复正式挑战。";
                new AlertDialog.Builder(ui.activity).setTitle(choices[tier[0]])
                    .setMessage(message+"\n请在舰桥切换，随后重新进入记忆战场。")
                    .setNegativeButton("取消",null)
                    .setPositiveButton("切换",(d,w)->data.commands.send(
                        GmCommands.command("exboss_practice","tier",tier[0],"begin",state.optLong("begin"),
                            "revision",state.optString("revision")),
                        reply->applied(reply,"已切换至"+choices[tier[0]]+"，请重新进入战场")))
                    .show();
            }).show();
    }

    private View interaction() {
        LinearLayout panel=ui.card(10);
        String[] names={"标准","轻度","和平"};
        String[] keys={"standard","light","peace"};
        String[] hints={"每小时最多受袭 2 次，每期最多收到 1 枚零度炸弹。",
                        "每小时最多受袭 1 次，对手不会向你投零度炸弹。",
                        "双方暂停发起新攻击，其他舰长照常爬层。"};
        TextView status=ui.title("深渊互动");
        ui.add(panel,status,-1,21);
        TextView[] buttons=new TextView[keys.length];
        for(int i=0;i<keys.length;i++) {
            int index=i;
            LinearLayout row=ui.row();
            buttons[i]=ui.button(names[i],()->gameplay("abyss_mode",keys[index]));
            ui.add(row,buttons[i],68,28); ui.gap(row,10);
            ui.weight(row,ui.label(hints[i],12,GmUi.TEXT),1);
            ui.add(panel,row,-1,36);
        }
        ui.spring(panel);
        ui.add(panel,ui.label("按在线时间计算，反击和陷阱也计入次数。切换后已挂炸弹仍须通关解除。",11,GmUi.DIM),-1,32);
        data.observers.add(()->{
            String key=data.section("gameplay").optString("abyss_mode","standard");
            for(int i=0;i<keys.length;i++) {
                boolean selected=keys[i].equals(key);
                ui.style(buttons[i],selected);
                if(selected) status.setText("当前模式 · "+names[i]+"    点选即保存");
            }
        });
        return panel;
    }

    private void switchRush() {
        JSONObject state=data.section("gameplay").optJSONObject("bossrush");
        if(state==null) return;
        boolean sim=state.optBoolean("practice");
        new AlertDialog.Builder(ui.activity)
            .setTitle(sim?"恢复深层战场正式挑战":"开启深层战场模拟挑战")
            .setMessage((sim
                ?"恢复正式增益、体力消耗和每日胜场限制。模拟战绩可查看至本次游戏结束。"
                :"三关都可反复练习。模拟不扣体力、胜场和复活水晶，不发奖励，不推进任务。增益与战绩单独记录，重启后恢复正式模式。")
                +"\n切换后请重新进入深层战场。")
            .setNegativeButton("取消",null)
            .setPositiveButton(sim?"恢复正式":"开启模拟",(d,w)->bossRushOp("practice","enabled",!sim,
                "expected",sim,sim?"已恢复正式挑战，请重新进入战场":"模拟已开启，请重新进入战场"))
            .show();
    }

    private void resetRush() {
        new AlertDialog.Builder(ui.activity)
            .setTitle("重置深层战场今日胜场")
            .setMessage("三关正式挑战的今日胜场都会清零。已领取的首通奖励、通关进度和战绩均保留。")
            .setNegativeButton("取消",null)
            .setPositiveButton("重置",(d,w)->bossRushOp("reset","mode","all","selected",25001,"今日胜场已清零"))
            .show();
    }

    private View bossRushPanel() {
        LinearLayout panel=ui.card(8);
        LinearLayout head=ui.row();
        TextView title=ui.title("深层战场");
        ui.add(head,title,-2,22); ui.spring(head);
        TextView toggle=ui.button("开启模拟",this::switchRush);
        TextView modeAll=ui.button("全部显示",()->bossRushOp("mode","mode","all","selected",25001,"已显示全部战场"));
        TextView resetBtn=ui.button("重置胜场",this::resetRush);
        ui.add(head,toggle,-2,25); ui.gap(head,5);
        ui.add(head,modeAll,-2,25); ui.gap(head,5); ui.add(head,resetBtn,-2,25);
        ui.add(panel,head,-1,26); ui.gap(panel,4);
        LinearLayout list=ui.col();
        ScrollView scroll=new ScrollView(ui.activity);
        scroll.addView(list,new FrameLayout.LayoutParams(-1,-2));
        ui.weight(panel,scroll,1);
        TextView hint=ui.label("",10,GmUi.DIM);
        ui.add(panel,hint,-1,17);

        Runnable render=()->{
            list.removeAllViews();
            JSONObject br=data.section("gameplay").optJSONObject("bossrush");
            if(br==null) {
                ui.add(list,ui.label("正在读取深层战场",12,GmUi.DIM),-1,28);
                return;
            }
            boolean sim=br.optBoolean("practice");
            boolean idle=!br.optBoolean("active");
            title.setText(sim?"深层战场 · 模拟中":"深层战场 · 正式");
            title.setTextColor(sim?0xffffda75:GmUi.TEXT);
            toggle.setText(sim?"恢复正式":"开启模拟");
            ui.style(toggle,sim);
            ui.enabled(toggle,idle);
            ui.enabled(resetBtn,idle&&!sim);
            ui.enabled(modeAll,idle&&!sim);
            hint.setText(!idle?"战斗中可以查看战绩，结束后可更改设置。":sim
                ?"模拟不消耗体力或次数，不发奖励。重启后恢复正式模式。"
                :"每日 04:00 重置胜场。战绩保留最快通关与最近 8 场。");
            String modeVal=br.optString("mode","all");
            int selectedAid=br.optInt("selected",25001);
            ui.style(modeAll,"all".equals(modeVal));
            JSONArray items=br.optJSONArray("items");
            if(items==null) return;
            for(int i=0;i<items.length();i++) {
                JSONObject it=items.optJSONObject(i);
                if(it==null) continue;
                int aid=it.optInt("activity_id");
                String nm=it.optString("title",Integer.toString(aid));
                int wins=it.optInt("wins");
                int lim=it.optInt("limit",3);
                boolean open=it.optBoolean("open");
                LinearLayout row=ui.row();
                row.setBackground(ui.shape(GmUi.FIELD,open?0xff3c7f99:GmUi.BORDER,7));
                ui.pad(row,5);
                LinearLayout info=ui.col();
                ui.add(info,ui.label(nm+"    最快 "+GmRushRecords.best(it,sim),12,GmUi.TEXT),-1,16);
                ui.add(info,ui.label((sim?"模拟不限次数":"今日胜场 "+wins+"/"+lim)+(open?"":" · 已隐藏"),
                    10,open?0xff6ce9b6:GmUi.DIM),-1,14);
                ui.weight(row,info,1);
                TextView records=ui.button("战绩",()->new GmRushRecords(ui,it,sim));
                ui.add(row,records,-2,25); ui.gap(row,4);
                TextView pick=ui.button("选增益",()->showBossRushBuffs(it));
                ui.enabled(pick,idle);
                ui.add(row,pick,-2,25); ui.gap(row,4);
                TextView only=ui.button("仅显示此关",()->bossRushOp("mode","mode","single","selected",aid,"已仅显示 "+nm));
                ui.style(only,"single".equals(modeVal)&&selectedAid==aid);
                ui.enabled(only,idle&&!sim);
                ui.add(row,only,-2,25);
                ui.add(list,row,-1,40);
                if(i+1<items.length()) ui.gap(list,3);
            }
        };
        data.observers.add(render);
        render.run();
        return panel;
    }

    private void showBossRushBuffs(JSONObject item) {
        JSONArray pools=item.optJSONArray("pools");
        if(pools==null||pools.length()==0) { ui.toast("暂无可用增益池"); return; }
        int aid=item.optInt("activity_id");
        String[] poolNames=new String[pools.length()];
        for(int i=0;i<pools.length();i++) {
            JSONObject p=pools.optJSONObject(i);
            int chosen=p.optInt("chosen");
            String cName="未选择";
            JSONArray opts=p.optJSONArray("options");
            if(opts!=null) for(int j=0;j<opts.length();j++) {
                JSONObject o=opts.optJSONObject(j);
                if(o.optInt("id")==chosen) cName=o.optString("name");
            }
            poolNames[i]="槽位 "+(i+1)+"（当前："+cName+"）";
        }
        new AlertDialog.Builder(ui.activity)
            .setTitle(item.optString("title")+" · 选择增益槽位")
            .setItems(poolNames,(d,idx)->{
                JSONObject p=pools.optJSONObject(idx);
                if(p==null) return;
                int pid=p.optInt("pool_id");
                JSONArray opts=p.optJSONArray("options");
                if(opts==null||opts.length()==0) return;
                String[] labels=new String[opts.length()];
                int[] ids=new int[opts.length()];
                int cur=-1;
                for(int j=0;j<opts.length();j++) {
                    JSONObject o=opts.optJSONObject(j);
                    ids[j]=o.optInt("id");
                    labels[j]=o.optString("name")+" — "+o.optString("desc");
                    if(ids[j]==p.optInt("chosen")) cur=j;
                }
                new AlertDialog.Builder(ui.activity)
                    .setTitle("槽位 "+(idx+1)+" 增益")
                    .setSingleChoiceItems(labels,cur,(dd,which)->{
                        dd.dismiss();
                        data.commands.send(
                            GmCommands.command("bossrush_op","operation","buff","activity_id",aid,"pool_id",pid,"buff_id",ids[which]),
                            reply->applied(reply,"已选择 "+labels[which].split(" — ")[0]+"，请重新进入战场"));
                    })
                    .setNegativeButton("取消",null)
                    .show();
            })
            .setNegativeButton("关闭",null)
            .show();
    }

    private void bossRushOp(String op,String k1,Object v1,String k2,Object v2,String toast) {
        data.commands.send(
            GmCommands.command("bossrush_op","operation",op,k1,v1,k2,v2),
            reply->applied(reply,toast));
    }

    private View abyss() {
        LinearLayout columns=ui.row();
        LinearLayout fields=ui.card(8), rules=ui.card(8);
        ui.weight(columns,fields,1.15f); ui.gap(columns,8); ui.weight(columns,rules,1);
        ui.add(fields,ui.title("温度设置"),-1,20);
        LinearLayout modeRow=ui.row(); ui.add(fields,modeRow,-1,31);
        ui.add(modeRow,ui.label("温度模式",13,GmUi.TEXT),-2,-1); ui.gap(modeRow,8);
        long applied=-1;
        boolean[] manual={applied>=0};
        LinearLayout inputRow=ui.row();
        ui.add(inputRow,ui.label("温度",12,GmUi.TEXT),-2,-1); ui.gap(inputRow,8);
        EditText input=ui.input(Long.toString(applied>=0?applied:35000),"",true);
        input.setContentDescription("温度");
        ui.add(inputRow,input,80,25); ui.gap(inputRow,4);
        ui.add(inputRow,ui.label("℃",12,GmUi.DIM),-2,-1);
        TextView status=ui.title(temperatureLabel(applied)); ui.add(rules,status,-1,20);
        TextView explanation=ui.label("• 初始 35,000℃。每期按各段位的通关率和耗时，在 0–180,000℃ 内调整。\n"
            +"• 通关率高且耗时短时升温，通关率偏低或耗时偏长时降温。\n"
            +"• 手动温度固定，切回自动即恢复浮动。深渊战斗中无法修改。",11,GmUi.DIM);
        explanation.setLineSpacing(ui.px(2),1); ui.add(rules,explanation,-1,-2); ui.spring(rules);
        TextView error=ui.label("",10,GmUi.RED); ui.add(rules,error,-1,17);
        TextView apply=ui.button("应用温度设置",()->{
            long temp=manual[0]?GmUi.integer(input,180000):-1;
            if(manual[0]&&temp<0) return;
            gameplay("temperature",temp<0?JSONObject.NULL:temp);
        });
        ui.style(apply,true); ui.add(rules,apply,-1,28);
        TextView[] quickButtons=new TextView[4];
        Runnable validate=()->{
            for(TextView quick:quickButtons) if(quick!=null) ui.enabled(quick,manual[0]);
            inputRow.setVisibility(manual[0]?View.VISIBLE:View.GONE);
            boolean valid=!manual[0]||GmUi.integer(input,180000)>=0;
            error.setText(valid?"":"输入 0–180000 的整数"); ui.enabled(apply,valid);
        };
        String[] modes={"自动模式","手动调整"};
        TextView choices=ui.choice("温度模式",modes,manual[0]?1:0,index->{manual[0]=index==1; validate.run();});
        ui.add(modeRow,choices,-2,29);
        ui.add(fields,inputRow,-1,28);
        int[] presets={35000,60000,100000,180000};
        String[] names={"基准","进阶","高温","极限"};
        for(int r=0;r<2;r++) {
            ui.gap(fields,4); LinearLayout row=ui.row(); ui.add(fields,row,-1,38);
            for(int c=0;c<2;c++) {
                if(c==1) ui.gap(row,4);
                int i=r*2+c;
                TextView quick=ui.button(String.format(Locale.US,"%,d℃\n%s",presets[i],names[i]),()->{
                    if(!manual[0]) return;
                    input.setText(Integer.toString(presets[i])); validate.run();
                });
                quickButtons[i]=quick;
                ui.weight(row,quick,1);
            }
        }
        data.observers.add(()->{
            long temp=data.section("gameplay").optLong("abyss_temperature",-1);
            manual[0]=temp>=0;
            status.setText(temperatureLabel(temp));
            ui.setChoice(choices,"温度模式",modes[manual[0]?1:0]);
            if(manual[0]) input.setText(Long.toString(temp));
            validate.run();
        });
        ui.watch(input,validate); validate.run();
        return columns;
    }

    private String temperatureLabel(long value) {
        return "当前生效 · "+(value<0?"自动模式":String.format(Locale.US,"%,d℃",value));
    }

    private final class Arena {
        final LinearLayout view;
        final BossCard[] cards=new BossCard[9], slots=new BossCard[3];
        final TextView count, current, next, apply, restore;
        final List<String> thisWeek=new ArrayList<>(), nextWeek=new ArrayList<>();
        final Map<String,Integer> bossIds=new HashMap<>();
        boolean entered, future, editable;

        Arena() {
            view=ui.row();
            LinearLayout candidates=ui.card(6), lineup=ui.card(6);
            ui.weight(view,candidates,68); ui.gap(view,8); ui.weight(view,lineup,32);
            LinearLayout bar=ui.row(); ui.add(candidates,bar,-1,31); ui.gap(candidates,4);
            current=ui.button("本周战场",()->{future=false; update();});
            next=ui.button("下周预约",()->{future=true; update();});
            ui.add(bar,current,-2,28); ui.add(bar,next,-2,28); ui.spring(bar);
            count=ui.label("",11,0xff6ce9b6); ui.add(bar,count,-2,22);
            for(int r=0;r<3;r++) {
                if(r>0) ui.gap(candidates,3);
                LinearLayout row=ui.row(); ui.weight(candidates,row,1);
                for(int c=0;c<3;c++) {
                    if(c>0) ui.gap(row,3);
                    int i=r*3+c;
                    cards[i]=new BossCard(()->toggle(BOSSES[i])); ui.weight(row,cards[i].view,1);
                }
            }
            ui.add(lineup,ui.title("已选阵容"),-1,21);
            for(int i=0;i<slots.length;i++) {
                int slot=i; ui.gap(lineup,3);
                slots[i]=new BossCard(()->{List<String> list=lineup(); if(slot<list.size()) toggle(list.get(slot));});
                ui.weight(lineup,slots[i].view,1);
            }
            ui.gap(lineup,3);
            apply=ui.button("",this::apply); ui.add(lineup,apply,-1,26);
            restore=ui.button("恢复默认轮换",()->gameplay("bosses",JSONObject.NULL));
            ui.add(lineup,restore,-1,25);
            data.observers.add(this::read);
            update();
        }

        void read() {
            JSONObject gameplay=data.section("gameplay");
            for(JSONObject boss:GmData.objects(gameplay.optJSONArray("bosses")))
                bossIds.put(boss.optString("name"),boss.optInt("id"));
            JSONObject current=gameplay.optJSONObject("current_exboss");
            if(current!=null) {
                entered=current.optBoolean("entered");
                editable=current.optInt("practice")==0&&current.optBoolean("available")&&!current.optBoolean("active")&&!current.optBoolean("settled");
                load(thisWeek,current.optJSONArray("bosses"));
            }
            load(nextWeek,gameplay.optJSONArray("next_bosses"));
            update();
        }

        void load(List<String> lineup,JSONArray ids) {
            lineup.clear();
            if(ids==null) return;
            for(int i=0;i<ids.length();i++) {
                int id=ids.optInt(i);
                for(Map.Entry<String,Integer> entry:bossIds.entrySet())
                    if(entry.getValue()==id) lineup.add(entry.getKey());
            }
        }

        List<String> lineup() { return future?nextWeek:thisWeek; }

        void toggle(String boss) {
            if(!bossIds.containsKey(boss)||(!future&&(!editable||entered))) return;
            List<String> list=lineup();
            if(!list.remove(boss)) {
                if(list.size()>=3) { ui.toast("先移除一名首领"); return; }
                list.add(boss);
            }
            update();
        }

        void update() {
            List<String> list=lineup();
            ui.style(current,!future); ui.style(next,future);
            count.setText("已选 "+list.size()+"/3");
            for(int i=0;i<cards.length;i++) cards[i].bind(BOSSES[i],list.indexOf(BOSSES[i])+1,future||(editable&&!entered));
            for(int i=0;i<slots.length;i++) slots[i].bind(i<list.size()?list.get(i):"",0,
                (future||(editable&&!entered))&&i<list.size());
            restore.setVisibility(future?View.VISIBLE:View.GONE);
            boolean reset=!future&&entered;
            apply.setText(!future&&practiceActive()?"请先退出模拟":reset?"重置本周（自动备份）":"应用战场配置");
            ui.enabled(apply,(future||editable)&&(reset||list.size()==3)); ui.style(apply,!reset);
            if(reset) {
                apply.setTextColor(GmUi.RED); apply.setBackground(ui.shape(0xff302631,0xff984e56,7));
            }
        }

        boolean practiceActive() {
            JSONObject state=data.section("gameplay").optJSONObject("current_exboss");
            return state!=null&&state.optInt("practice")>0;
        }

        void apply() {
            JSONArray bosses=new JSONArray();
            for(String name:lineup()) bosses.put(bossIds.get(name));
            if(future) { gameplay("bosses",bosses); return; }
            if(!editable) return;
            JSONObject current=data.section("gameplay").optJSONObject("current_exboss");
            if(current==null) return;
            JSONObject request=GmCommands.command("exboss_current","operation",entered?"reset":"replace",
                    "begin",current.optLong("begin"),"revision",current.opt("revision"),
                    "bosses",entered?JSONObject.NULL:bosses);
            if(entered) {
                new AlertDialog.Builder(ui.activity).setTitle("重置本周战场？")
                    .setMessage("会先备份存档，再清空本周战斗记录。")
                    .setNegativeButton("取消",null).setPositiveButton("备份并重置",
                        (dialog,button)->data.commands.send(request,reply->applied(reply,"已重置本周记忆战场"))).show();
            } else data.commands.send(request,reply->applied(reply,"已更新本周记忆战场阵容"));
        }
    }

    private void gameplay(String option,Object value) {
        JSONObject settings=data.section("gameplay");
        if(!settings.has("effective_begin")) return;
        data.commands.send(GmCommands.command("gameplay","option",option,"value",value,
                "effective_begin",settings.optLong("effective_begin")),
            reply->applied(reply,("exploration_days".equals(option)||"trial_weeks".equals(option))
                ?"已保存，重新进入外传查看":"abyss_mode".equals(option)?"已保存深渊互动模式":"temperature".equals(option)?"已应用深渊温度设置":"已设置下周记忆战场阵容"));
    }

    private void applied(JSONObject reply,String message) {
        data.accept(reply);
        ui.toast(message);
    }

    private final class BossCard {
        final FrameLayout view;
        final ImageView portrait;
        final TextView title, order;
        BossCard(Runnable action) {
            view=new FrameLayout(ui.activity); view.setClipToOutline(true);
            portrait=new ImageView(ui.activity); portrait.setScaleType(ImageView.ScaleType.CENTER_CROP);
            view.addView(portrait,new FrameLayout.LayoutParams(-1,-1));
            title=ui.label("",12,GmUi.TEXT); title.setGravity(Gravity.CENTER); ui.single(title);
            title.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,new int[]{0x00121a27,0xe6101825}));
            view.addView(title,new FrameLayout.LayoutParams(-1,ui.px(23),Gravity.BOTTOM));
            order=ui.label("",12,GmUi.INK); order.setGravity(Gravity.CENTER);
            order.setBackground(ui.shape(0xff51d6f5,0,12));
            FrameLayout.LayoutParams p=new FrameLayout.LayoutParams(ui.px(20),ui.px(20),Gravity.TOP|Gravity.END);
            p.setMargins(0,ui.px(5),ui.px(5),0); view.addView(order,p);
            view.setForeground(ui.shape(0,GmUi.BORDER,8)); view.setOnClickListener(v->action.run());
        }
        void bind(String boss,int position,boolean enabled) {
            view.setBackground(ui.shape(GmUi.FIELD,0,8));
            view.setForeground(ui.shape(0,position>0?0xff51d6f5:GmUi.BORDER,8));
            title.setText(boss.isEmpty()?"待选择":boss); view.setContentDescription(title.getText());
            art.bind(portrait,data.images.optString(boss),ui.px(160));
            order.setVisibility(position>0?View.VISIBLE:View.GONE); order.setText(Integer.toString(position));
            view.setEnabled(enabled); view.setClickable(enabled);
        }
    }
}

