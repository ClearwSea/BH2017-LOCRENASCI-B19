package local.bh3.server19probe.gm;

import android.app.Dialog;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.view.Window;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.Locale;

/** Read-only, per-theme results. A legacy best time need not have a matching team. */
final class GmRushRecords {
    private final GmUi ui;
    private final JSONObject item;
    private final Dialog dialog;
    private final LinearLayout list;
    private final ScrollView scroll;
    private final TextView formal, simulation, hint;

    static String duration(JSONObject row) {
        long seconds=row==null?0:row.optLong("seconds");
        return seconds<=0?"—":String.format(Locale.ROOT,"%02d:%02d",seconds/60,seconds%60);
    }

    static String best(JSONObject item,boolean practice) {
        JSONObject section=item.optJSONObject(practice?"simulation":"formal");
        return duration(section==null?null:section.optJSONObject("best"));
    }

    GmRushRecords(GmUi ui,JSONObject item,boolean practice) {
        this.ui=ui;
        this.item=item;
        dialog=new Dialog(ui.activity);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        LinearLayout panel=ui.col();
        panel.setBackground(ui.shape(GmUi.BG,GmUi.BORDER,12));
        ui.pad(panel,12);
        LinearLayout header=ui.row();
        ui.add(header,ui.title(item.optString("title")+" · 战绩"),-2,-1);
        ui.spring(header);
        formal=ui.button("正式",()->render(false));
        simulation=ui.button("模拟",()->render(true));
        ui.add(header,formal,-2,26); ui.gap(header,4);
        ui.add(header,simulation,-2,26); ui.gap(header,12);
        ui.add(header,ui.button("关闭",dialog::dismiss),-2,26);
        ui.add(panel,header,-1,28);
        hint=ui.label("",11,GmUi.DIM);
        ui.add(panel,hint,-1,24);
        list=ui.col();
        scroll=new ScrollView(ui.activity);
        scroll.addView(list,new FrameLayout.LayoutParams(-1,-2));
        ui.weight(panel,scroll,1);
        dialog.setContentView(panel);
        dialog.setCanceledOnTouchOutside(true);
        render(practice);
        dialog.show();
        Window window=dialog.getWindow();
        if(window!=null) {
            window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            window.setLayout(ui.px(452),ui.px(292));
        }
    }

    private void render(boolean practice) {
        ui.style(formal,!practice);
        ui.style(simulation,practice);
        hint.setText(practice?"本次启动内的模拟战绩 · 重启游戏后清空":"正式战绩保存在当前存档 · 北京时间");
        list.removeAllViews();
        JSONObject section=item.optJSONObject(practice?"simulation":"formal");
        JSONObject best=section==null?null:section.optJSONObject("best");
        JSONArray recent=section==null?null:section.optJSONArray("recent");
        if(best!=null) addResult(best,true);
        if(recent==null||recent.length()==0) {
            ui.add(list,ui.label(best==null?"暂无战绩，完成挑战后可在这里查看阵容与用时。":
                "只有历史最佳用时。下次挑战起记录阵容与增益。",12,GmUi.DIM),-1,52);
        } else {
            ui.add(list,ui.label("最近 "+recent.length()+" 场",11,GmUi.DIM),-1,22);
            for(int i=0;i<recent.length();i++) {
                JSONObject row=recent.optJSONObject(i);
                if(row!=null) addResult(row,false);
            }
        }
        scroll.post(()->scroll.scrollTo(0,0));
    }

    private static String join(JSONArray names) {
        if(names==null) return "";
        StringBuilder text=new StringBuilder();
        for(int i=0;i<names.length();i++) {
            if(i>0) text.append("  /  ");
            text.append(names.optString(i));
        }
        return text.toString();
    }

    private void addResult(JSONObject row,boolean best) {
        LinearLayout card=ui.col();
        card.setBackground(ui.shape(best?0xff132f43:GmUi.CARD,best?0xff3381a3:GmUi.EDGE,8));
        ui.pad(card,8);
        LinearLayout top=ui.row();
        int status=row.optInt("status");
        String label=best?"最快通关":status==1?"通关":status==4?"退出":status==3?"战败":"未达目标";
        TextView result=ui.title(label+"   "+duration(row));
        result.setTextColor(best?GmUi.BLUE:status==1?0xff79e0b4:GmUi.TEXT);
        ui.add(top,result,-2,-1);
        ui.spring(top);
        ui.add(top,ui.label(row.optString("time",""),11,GmUi.DIM),-2,-1);
        ui.add(card,top,-1,19);
        String team=join(row.optJSONArray("team"));
        if(!team.isEmpty()) {
            int trials=row.optInt("trials");
            ui.add(card,ui.label(team+(trials>0?"  ·  试用 "+trials+" 人":""),12,GmUi.TEXT),-1,-2);
            String buffs=join(row.optJSONArray("buffs"));
            ui.gap(card,3);
            ui.add(card,ui.label(buffs.isEmpty()?"未选增益":"增益   "+buffs,11,GmUi.DIM),-1,-2);
            String stats="复活 "+row.optInt("revives")+" 次";
            if(row.has("max_combo_num")) stats+="     最高连击 "+row.optInt("max_combo_num");
            if(row.has("be_hit_times")) stats+="     受击 "+row.optInt("be_hit_times")+" 次";
            if(row.has("evade_success_times")) stats+="     成功闪避 "+row.optInt("evade_success_times")+" 次";
            ui.gap(card,3);
            ui.add(card,ui.label(stats,11,GmUi.DIM),-1,-2);
        }
        ui.add(list,card,-1,-2);
        ui.gap(list,5);
    }
}
