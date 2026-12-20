package local.bh3.server19probe.gm;

import android.view.Gravity;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.List;
import java.util.function.IntConsumer;
import org.json.JSONArray;
import org.json.JSONObject;

/** Artwork is keyed by the editor's chapter IDs, not by display order or sprite suffix. */
final class GmStoryCovers {
    private final GmUi ui;
    private final JSONObject catalog;
    private final GmArtwork artwork;

    GmStoryCovers(GmUi ui, JSONObject catalog, GmArtwork artwork) {
        this.ui=ui;
        this.catalog=catalog;
        this.artwork=artwork;
    }

    private String path(String kind,int id) {
        String key=String.valueOf(id);
        if("story".equals(kind)) {
            JSONObject rows=catalog.optJSONObject("chapterCovers");
            return rows==null?"":rows.optString(key);
        }
        if("sakura".equals(kind)) {
            JSONObject rows=catalog.optJSONObject("sakuraEntryCovers");
            JSONObject entry=rows==null?null:rows.optJSONObject(key);
            return entry==null?"":entry.optString("file");
        }
        JSONArray rows=catalog.optJSONArray("extra");
        for(int i=0;rows!=null && i<rows.length();i++) {
            JSONObject entry=rows.optJSONObject(i);
            if(entry!=null && entry.optInt("id")==id)return entry.optString("cover");
        }
        return "";
    }

    ImageView image(String kind,int id) {
        ImageView art=new ImageView(ui.activity);
        // Chapter names sit on the bottom edge. Keep the entire 324 x 456 poster.
        art.setScaleType(ImageView.ScaleType.FIT_CENTER);
        art.setImportantForAccessibility(ImageView.IMPORTANT_FOR_ACCESSIBILITY_NO);
        artwork.bind(art,path(kind,id),324);
        return art;
    }

    private LinearLayout tile(String kind,int id,String title,int width,boolean selected,Runnable press) {
        LinearLayout tile=ui.col();
        tile.setBackground(ui.shape(selected?0xff162f40:GmUi.CARD,selected?GmUi.BLUE:GmUi.BORDER,7));
        ui.pad(tile,3);
        ui.add(tile,image(kind,id),-1,Math.round((width-6)*456f/324));
        TextView caption=ui.label(title,12,selected?0xffb7eaff:GmUi.TEXT);
        caption.setGravity(Gravity.CENTER);
        ui.single(caption);
        ui.add(tile,caption,-1,22);
        tile.setFocusable(true);
        tile.setSelected(selected);
        tile.setContentDescription(title);
        tile.setOnClickListener(v->press.run());
        return tile;
    }

    LinearLayout withPreview(LinearLayout host,String kind,int id,String name,Runnable open) {
        LinearLayout row=ui.row(),left=ui.col();
        row.setGravity(Gravity.TOP);
        ui.add(host,row,-1,-2);
        row.addView(left,new LinearLayout.LayoutParams(0,-2,1f));
        ui.gap(row,8);
        LinearLayout preview=tile(kind,id,name+"  ▾",124,false,open);
        preview.setContentDescription(name+("sakura".equals(kind)?"，选择目标轮回":"，选择章节"));
        ui.add(row,preview,124,-2);
        return left;
    }

    void gallery(LinearLayout host,String kind,String title,List<Integer> ids,List<String> names,
                 int selected,IntConsumer choose,Runnable cancel) {
        host.removeAllViews();
        LinearLayout header=ui.row();
        ui.add(header,ui.title(title),-2,26);
        ui.spring(header);
        ui.add(header,ui.button("返回",cancel),-2,26);
        ui.add(host,header,-1,26);
        ui.gap(host,6);
        LinearLayout row=ui.row();
        row.setGravity(Gravity.CENTER);
        int width=ids.size()>4?81:102;
        for(int i=0;i<ids.size();i++) {
            final int id=ids.get(i);
            if(i>0)ui.gap(row,6);
            ui.add(row,tile(kind,id,names.get(i),width,selected==id,()->choose.accept(id)),width,-2);
        }
        ui.add(host,row,-1,-2);
    }
}
