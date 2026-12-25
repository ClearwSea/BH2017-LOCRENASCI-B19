package local.bh3.server19probe.gm;

import android.app.AlertDialog;
import android.text.InputType;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONObject;

final class GmChatAiTab {
    final View view;
    private final GmUi ui;
    private final GmCommands commands;
    private final TextView enableBtn, personaBtn, effortBtn, statusLabel, keyHintLabel, resultLabel;
    private final EditText urlInput, modelInput, keyInput, quietInput, maxWaitInput;
    private final android.os.Handler poller = new android.os.Handler(android.os.Looper.getMainLooper());
    private int pollCount;
    private boolean polling;
    private boolean enabled;
    private int personaIdx = 1; // 0=mascot, 1=members
    private int effortIdx = 2;  // 0=off, 1=low, 2=medium, 3=high
    private static final String[] PERSONA_KEYS = {"mascot", "members"};
    private static final String[] PERSONA_LABELS = {"固定看板娘", "成员轮流接话"};
    private static final String[] EFFORT_KEYS = {"off", "low", "medium", "high"};
    private static final String[] EFFORT_LABELS = {"关闭思考", "低思考", "中思考", "高思考"};

    GmChatAiTab(GmUi ui, GmCommands commands) {
        this.ui = ui;
        this.commands = commands;
        LinearLayout root = ui.col();
        ui.pad(root, 6);
        LinearLayout body = ui.col();
        ui.scroll(root, body);

        TextView notice = ui.label("仅本地模拟，非真人联机，内容由生成式模型生成，请注意甄别，或者也可以选择关闭该功能并保持离线，KEY仅提供于所填API提供商，如有异常请先核对包体来源。", 9, GmUi.DIM);
        notice.setBackground(ui.shape(GmUi.FIELD, GmUi.EDGE, 6));
        notice.setPadding(ui.px(6), ui.px(3), ui.px(6), ui.px(3));
        ui.add(body, notice, -1, -2);
        ui.gap(body, 3);

        LinearLayout card = ui.card(6);
        LinearLayout top = ui.row();
        enableBtn = ui.button("AI 回复：关闭", () -> {
            enabled = !enabled;
            paintEnable();
        });
        ui.add(top, enableBtn, -2, 23);
        ui.gap(top, 5);
        personaBtn = ui.choice("人格模式", PERSONA_LABELS, personaIdx, i -> personaIdx = i);
        ui.add(top, personaBtn, 118, 23);
        ui.gap(top, 5);
        effortBtn = ui.choice("思考档位", EFFORT_LABELS, effortIdx, i -> effortIdx = i);
        ui.add(top, effortBtn, 92, 23);
        ui.add(card, top, -1, 24);
        ui.gap(card, 3);

        urlInput = ui.input("", "OpenAI 兼容 Base URL", false);
        addField(card, "接口地址", urlInput);
        ui.gap(card, 2);
        modelInput = ui.input("", "模型名，如 gemini-2.5-flash / deepseek-chat", false);
        addField(card, "模型", modelInput);
        ui.gap(card, 2);
        keyInput = ui.input("", "留空表示保持已保存 Key", false);
        keyInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        addField(card, "API Key", keyInput);
        ui.gap(card, 1);
        keyHintLabel = ui.label("Key 仅保存在本地私有配置，不写入存档", 9, GmUi.DIM);
        ui.add(card, keyHintLabel, -1, 13);
        ui.gap(card, 2);

        LinearLayout timing = ui.row();
        ui.add(timing, ui.label("静默防抖(s)", 10, GmUi.DIM), 68, 22);
        quietInput = ui.input("3.0", "3.0", false);
        quietInput.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        ui.add(timing, quietInput, 60, 22);
        ui.gap(timing, 12);
        ui.add(timing, ui.label("最大等待(s)", 10, GmUi.DIM), 68, 22);
        maxWaitInput = ui.input("9.0", "9.0", false);
        maxWaitInput.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        ui.add(timing, maxWaitInput, 60, 22);
        ui.spring(timing);
        ui.add(card, timing, -1, 22);

        ui.add(body, card, -1, -2);
        ui.gap(body, 4);

        LinearLayout actions = ui.row();
        TextView saveBtn = ui.button("保存配置", this::save);
        ui.style(saveBtn, true);
        ui.add(actions, saveBtn, -2, 24);
        ui.gap(actions, 5);
        ui.add(actions, ui.button("测试连通", this::testConn), -2, 24);
        ui.gap(actions, 5);
        ui.add(actions, ui.button("清空聊天记录", this::confirmClear), -2, 24);
        ui.gap(actions, 5);
        ui.add(actions, ui.button("清除Key", this::confirmClearKey), -2, 24);
        ui.add(body, actions, -1, 25);
        ui.gap(body, 3);

        statusLabel = ui.label("正在读取配置…", 10, GmUi.DIM);
        ui.add(body, statusLabel, -1, -2);
        ui.gap(body, 2);
        resultLabel = ui.label("", 10, GmUi.TEXT);
        resultLabel.setMaxLines(2);
        ui.add(body, resultLabel, -1, -2);

        view = root;
    }

    private void addField(LinearLayout host, String title, EditText field) {
        LinearLayout row = ui.row();
        ui.add(row, ui.label(title, 10, GmUi.DIM), 54, 22);
        ui.weight(row, field, 1);
        ui.add(host, row, -1, 22);
    }

    private void paintEnable() {
        enableBtn.setText(enabled ? "AI 回复：开启" : "AI 回复：关闭");
        ui.style(enableBtn, enabled);
    }

    void refresh() {
        commands.send(GmCommands.command("chat_ai_state"), reply -> bind(reply.optJSONObject("chat_ai")));
    }

    private void bindStatus(JSONObject st) {
        if (st == null) return;
        String hint = st.optBoolean("has_api_key") ? ("已配置 " + st.optString("api_key_hint")) : "未配置 Key（当前走离线规则兜底）";
        keyHintLabel.setText(hint + " · 仅存本地私有文件，不进存档");
        statusLabel.setText("今日调用 " + st.optInt("usage_today") + "/" + st.optInt("daily_limit", 120)
            + " · 历史 " + st.optInt("history_count") + " 条 · 待发 " + st.optInt("pending_count")
            + " · 最近来源 " + st.optString("last_source", "idle")
            + (st.optString("last_error").isEmpty() ? "" : " (" + st.optString("last_error") + ")"));
    }

    private void bind(JSONObject st) {
        if (st == null) return;
        enabled = st.optBoolean("enabled", false);
        paintEnable();
        String p = st.optString("persona_mode", "members");
        personaIdx = "mascot".equals(p) ? 0 : 1;
        ui.setChoice(personaBtn, "人格模式", PERSONA_LABELS[personaIdx]);
        String ef = st.optString("reasoning_effort", "medium");
        effortIdx = 2;
        for (int i = 0; i < EFFORT_KEYS.length; i++) if (EFFORT_KEYS[i].equals(ef)) effortIdx = i;
        ui.setChoice(effortBtn, "思考档位", EFFORT_LABELS[effortIdx]);
        urlInput.setText(st.optString("base_url", ""));
        modelInput.setText(st.optString("model", ""));
        keyInput.setText("");
        quietInput.setText(String.valueOf(st.optDouble("debounce_quiet_sec", 3.0)));
        maxWaitInput.setText(String.valueOf(st.optDouble("debounce_max_wait_sec", 9.0)));
        bindStatus(st);
    }

    private void save() {
        JSONObject req = GmCommands.command("chat_ai_save",
            "enabled", enabled,
            "base_url", urlInput.getText().toString().trim(),
            "model", modelInput.getText().toString().trim(),
            "persona_mode", PERSONA_KEYS[personaIdx],
            "reasoning_effort", EFFORT_KEYS[effortIdx],
            "debounce_quiet_sec", parseFloat(quietInput, 3.0),
            "debounce_max_wait_sec", parseFloat(maxWaitInput, 9.0),
            "api_key", keyInput.getText().toString().trim());
        commands.send(req, reply -> {
            bind(reply.optJSONObject("chat_ai"));
            ui.toast("已保存舰团 AI 配置");
        });
    }

    private void testConn() {
        if (polling) { ui.toast("测试进行中，请稍候"); return; }
        polling = true;
        pollCount = 0;
        resultLabel.setText("测试请求中…");
        commands.send(GmCommands.command("chat_ai_test"), reply -> {
            bindStatus(reply.optJSONObject("chat_ai"));
            JSONObject test = reply.optJSONObject("chat_ai_test");
            if (test != null && !test.optBoolean("running", true)) {
                finishTest(test);
            } else {
                poller.postDelayed(this::pollTest, 1000);
            }
        }, msg -> {
            polling = false;
            resultLabel.setText("测试失败：" + msg);
        });
    }

    private void pollTest() {
        if (!polling) return;
        if (++pollCount > 35) {
            polling = false;
            resultLabel.setText("测试超时（超过 35s）");
            return;
        }
        commands.send(GmCommands.command("chat_ai_test_poll"), reply -> {
            bindStatus(reply.optJSONObject("chat_ai"));
            JSONObject test = reply.optJSONObject("chat_ai_test");
            if (test != null && !test.optBoolean("running", true)) {
                finishTest(test);
            } else {
                resultLabel.setText("测试请求中（" + pollCount + "s）…");
                poller.postDelayed(this::pollTest, 1000);
            }
        }, msg -> {
            polling = false;
            resultLabel.setText("测试失败：" + msg);
        });
    }

    private void finishTest(JSONObject test) {
        polling = false;
        String err = test.optString("error");
        resultLabel.setText("[" + test.optString("source") + " · " + test.optDouble("elapsed_ms") + "ms] "
            + (err.isEmpty() ? "" : "(" + err + ") ") + test.optString("preview"));
    }

    void detach() {
        polling = false;
        poller.removeCallbacksAndMessages(null);
    }

    private void confirmClear() {
        new AlertDialog.Builder(ui.activity).setTitle("清空舰团聊天记录")
            .setMessage("将清空本地历史并丢弃待回复队列，确定继续？")
            .setNegativeButton("取消", null)
            .setPositiveButton("清空", (d, w) -> commands.send(GmCommands.command("chat_ai_clear"), reply -> {
                bind(reply.optJSONObject("chat_ai"));
                ui.toast("已清空聊天记录与上下文");
            })).show();
    }

    private void confirmClearKey() {
        new AlertDialog.Builder(ui.activity).setTitle("清除 API Key")
            .setMessage("清除后将回退为本地离线规则回复，确定继续？")
            .setNegativeButton("取消", null)
            .setPositiveButton("清除", (d, w) -> commands.send(GmCommands.command("chat_ai_save", "clear_api_key", true), reply -> {
                bind(reply.optJSONObject("chat_ai"));
                ui.toast("已清除本地 API Key");
            })).show();
    }

    private static double parseFloat(EditText e, double fallback) {
        try { return Double.parseDouble(e.getText().toString().trim()); }
        catch (NumberFormatException ex) { return fallback; }
    }
}
