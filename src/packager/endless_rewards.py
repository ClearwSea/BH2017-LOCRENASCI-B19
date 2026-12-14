"""Keep original 1.9 first-clear previews and the live floor cap in sync."""
from server19_endless_rules import drop_id, eligible_ids

from .core import BuildError, read_json, write_json


def preview(work):
    catalog = read_json(work / 'runtime/server19-run/endless-temperature-mapping-20261027/hp-only-delivery/catalog.json')
    path = work / 'resources/private/data/bh3-server19-metadata/_exceloutputasset/endlessdrop'
    rows = read_json(path)
    expected = {(g, f) for g in range(1, 8) for f in range(1, catalog['floors'] + 1)}
    if not eligible_ids(catalog) or len(rows) != len(expected) or {(r['group'], r['level']) for r in rows} != expected:
        raise BuildError('Unexpected Endless drop table')
    for row in rows:
        if any(row[k] for k in ('dropList', 'dropDisplayList', 'firstDropList', 'firstDropDisplayList')):
            raise BuildError('Unexpected existing Endless drops')
        # The native preview reads item IDs. Server awards once on success.
        row['firstDropDisplayList'] = [drop_id(catalog, row['level'])]
    write_json(path, rows)
    return len(rows)


def enable_continue(work):
    # Run after the hash-pinned historical server and sign-in overlays.
    path = work / 'runtime/server19.py'
    text = path.read_text(encoding='utf8')
    old = '"endless_max_progress": 0,'
    if text.count(old) != 1 or 'import server19_endless' not in text:
        raise BuildError('Unexpected Endless configuration')
    text = text.replace(old, '"endless_max_progress": server19_endless.max_progress(),')
    anchor = '                        packets = [(rsp_name, values)]'
    if 'class GameHandler' in text:
        if text.count(anchor) != 1:
            raise BuildError('Unexpected 1.9 frame handler')
        text = text.replace(anchor, anchor + """
                        if name == "KeepAliveNotify":
                            packets.extend(server19_endless.heartbeat(account, RUN / "account.json", session))""")
    compile(text, str(path), 'exec')
    path.write_bytes(text.encode('utf8'))


def install_modes(work):
    """Apply after the verified historical GM overlays, before host compilation."""
    module = work / 'runtime/server19_gm_overlay.py'
    page = work / 'gm2017.html'
    py = module.read_text(encoding='utf8')
    html = page.read_text(encoding='utf8')

    def insert(text, anchor, extra):
        if text.count(anchor) != 1:
            raise BuildError('Unexpected Endless GM anchor ' + anchor)
        return text.replace(anchor, extra + anchor)

    py = insert(py, "    if option == 'temperature':", """    if option == 'abyss_mode':
        if account.get('endless_runtime', {}).get('active'):
            raise ValueError('请先结束当前深渊战斗')
        current['abyss_mode'] = request.get('value')
        gameplay.save(path.parent, {k: current[k] for k in ('abyss_temperature', 'next_bosses', 'abyss_mode')}, next_week)
        gameplay.configure(path.parent)
        return
""")
    compile(py, str(module), 'exec')
    html = insert(html, '<label>深渊温度', """<label>深渊互动<select id="abyssMode">
<option value="standard">标准</option><option value="light">轻度</option><option value="peace">和平</option>
</select></label>
<small id="abyssHint"></small>
<button id="saveAbyssMode" class="primary">保存互动模式</button>
<div style="height:16px"></div>
""")
    html = insert(html, "  byId('temperatureMode').value=", """  byId('abyssMode').value=g.abyss_mode || 'standard';
  showAbyssHint();
""")
    html = insert(html, "byId('temperatureMode').onchange=", """function showAbyssHint(){
  var hints={standard:'每小时最多受袭 2 次，每期最多收到 1 枚零度炸弹。',
    light:'每小时最多受袭 1 次，模拟舰长不会向你投零度炸弹。',
    peace:'双方暂停发起新攻击，模拟舰长照常爬层。'};
  byId('abyssHint').textContent=hints[byId('abyssMode').value]+' 已挂炸弹继续计时。';
}
byId('abyssMode').onchange=showAbyssHint;
byId('saveAbyssMode').onclick=function(){
  if(state)saveGameplay('abyss_mode',byId('abyssMode').value,'已保存深渊互动模式');
};
""")
    module.write_bytes(py.encode('utf8'))
    page.write_bytes(html.encode('utf8'))
