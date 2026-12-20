package local.bh3.server19probe;

import android.app.Activity;
import android.app.Dialog;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.FileObserver;
import android.util.AtomicFile;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import org.json.JSONArray;
import org.json.JSONObject;

/** Display committed space rewards on the map, independently of the GM switch. */
final class SpaceRewardDialog {
    private static final String READY = "space-reward-ready.json";
    private Activity owner;
    private FileObserver observer;
    private Dialog dialog;
    private File dir;
    private float scale;
    private final Runnable show = this::display;

    void resume(Activity activity) {
        if (owner != null) pause(owner);
        owner = activity;
        dir = new File(activity.getFilesDir(), "formal-data");
        observer = new FileObserver(dir.getPath(), FileObserver.MOVED_TO) {
            @Override public void onEvent(int event, String name) {
                if ("repeat-full".equals(name)) activity.runOnUiThread(() -> {
                    if (owner == activity) android.widget.Toast.makeText(activity,
                        "背包或物品数量已达上限，本次复刷不再掉落该物品", android.widget.Toast.LENGTH_LONG).show();
                });
                if (READY.equals(name)) activity.runOnUiThread(() -> {
                    if (owner != activity) return;
                    View root = activity.getWindow().getDecorView();
                    root.removeCallbacks(show);
                    root.postDelayed(show, 700);
                });
            }
        };
        observer.startWatching();
    }

    void pause(Activity activity) {
        if (owner != activity) return;
        activity.getWindow().getDecorView().removeCallbacks(show);
        observer.stopWatching();
        observer = null;
        if (dialog != null) dialog.dismiss();
        dialog = null;
        owner = null;
    }

    private int px(int n) { return Math.round(n * scale); }

    private GradientDrawable box(int color, int stroke) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(px(7));
        if (stroke != 0) bg.setStroke(px(1), stroke);
        return bg;
    }

    private TextView text(String label, int size, int color) {
        TextView v = new TextView(owner);
        v.setText(label);
        v.setSingleLine(true);
        v.setGravity(Gravity.CENTER);
        v.setTypeface(Typeface.DEFAULT_BOLD);
        v.setTextColor(color);
        v.setTextSize(TypedValue.COMPLEX_UNIT_PX, px(size));
        v.setIncludeFontPadding(false);
        return v;
    }

    private void display() {
        if (owner == null || owner.isFinishing() || owner.isDestroyed()) return;
        try {
            File ready = new File(dir, READY);
            if (!ready.isFile() || ready.length() > 8192) return;
            JSONObject receipt = new JSONObject(new String(new AtomicFile(ready).readFully(), StandardCharsets.UTF_8));
            String token = receipt.getString("token");
            AtomicFile seen = new AtomicFile(new File(dir, "space-reward-seen"));
            if (seen.getBaseFile().exists() && token.equals(new String(seen.readFully(), StandardCharsets.UTF_8))) return;
            JSONArray rows = receipt.getJSONArray("rows");
            if (rows.length() < 1 || rows.length() > 4) return;
            View root = owner.getWindow().getDecorView();
            scale = Math.min(root.getWidth()/640f, root.getHeight()/360f);
            if (scale <= 0) return;
            if (dialog != null) dialog.dismiss();
            Dialog popup = new Dialog(owner, android.R.style.Theme_Material_NoActionBar_Fullscreen);
            Window window = popup.getWindow();
            window.setBackgroundDrawableResource(android.R.color.transparent);
            window.setDimAmount(.52f);
            window.addFlags(android.view.WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            window.getDecorView().setSystemUiVisibility(root.getSystemUiVisibility());
            LinearLayout panel = new LinearLayout(owner);
            panel.setOrientation(LinearLayout.VERTICAL);
            panel.setGravity(Gravity.CENTER_HORIZONTAL);
            panel.setPadding(px(15), px(3), px(15), px(12));
            panel.setBackground(box(0xf511365d, 0xff41caff));
            panel.addView(text("空间挑战奖励", 17, 0xff24dfff), -1, px(34));
            panel.addView(text(receipt.getString("source"), 12, 0xffd1efff), -1, px(24));
            for (int i=0; i<rows.length(); i++) {
                JSONObject item = rows.getJSONObject(i);
                LinearLayout line = new LinearLayout(owner);
                line.setBackground(box(0x663075a5, 0));
                TextView label = text(item.getString("label"), 14, Color.WHITE);
                label.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
                line.setPadding(px(16), 0, px(16), 0);
                line.addView(label, new LinearLayout.LayoutParams(0, -1, 1f));
                line.addView(text("× " + item.getInt("num"), 15, 0xffffe571), -2, -1);
                LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1,px(32));
                params.topMargin = px(4);
                panel.addView(line, params);
            }
            TextView confirm = text("确定", 15, 0xff18314c);
            confirm.setBackground(box(0xffffde49,0));
            LinearLayout.LayoutParams button = new LinearLayout.LayoutParams(px(154),px(33));
            button.topMargin = px(12);
            panel.addView(confirm,button);
            confirm.setOnClickListener(v -> {
                FileOutputStream out = null;
                try {
                    out = seen.startWrite();
                    out.write(token.getBytes(StandardCharsets.UTF_8));
                    seen.finishWrite(out);
                } catch (Exception e) {
                    if (out != null) seen.failWrite(out);
                    Log.w("SpaceReward", "Cannot acknowledge receipt", e);
                }
                popup.dismiss();
            });
            popup.setContentView(panel);
            popup.setCancelable(false);
            popup.show();
            window.setLayout(px(352), -2);
            dialog = popup;
        } catch (Exception e) {
            Log.w("SpaceReward","Cannot show receipt",e);
        }
    }
}
