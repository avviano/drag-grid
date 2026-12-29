import asyncio,random,sys
from playwright.async_api import async_playwright
from browser import launch
from drag_mk import mk
# Viewing a page never saves, also when cards have no key or the same key. The keys are stored in edit mode.
# Home Assistant can refuse to save (no administrator, YAML mode), the cards have to be shown anyway.
KEYS="()=>cfg().views[0].cards.map(c=>c.layout&&c.layout.key)"
REFUSE="()=>{const l=el.lovelace;window.tries=0;const no=async()=>{tries++;throw new Error('refused')};const d=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),'lovelace');Object.defineProperty(el,'lovelace',{configurable:true,get(){return d.get.call(this)},set(v){d.set.call(this,{...v,saveConfig:no})}});el.lovelace=l}"
def overlap(p):
  r=[tuple(map(int,v.split(','))) for v in p.values()]
  return any(a[0]<b[0]+b[2] and b[0]<a[0]+a[2] and a[1]<b[1]+b[3] and b[1]<a[1]+a[3] for i,a in enumerate(r) for b in r[:i])
def cfg(s,kind):
  c=mk(random.Random(s),7);v=c['views'][0]
  if kind=='none':
    del v['layout']
    for x in v['cards']: del x['layout']
  if kind=='some':
    for x in v['cards'][4:]: del x['layout']
  if kind=='same': v['cards'][5]['layout']={'key':'k2'}
  return c
async def main(js,seeds):
  st=dict(runs=0,saved_on_view=0,not_shown=0,overlap=0,unstable=0,keys_not_stored=0,moved_by_edit=0,reload_changed=0,refused_not_shown=0,refused_loop=0,errs=set())
  async with async_playwright() as p:
    b=await launch(p)
    for s in range(seeds):
      for kind in ['none','some','same']:
        for w in [1300,700,375]:
          conf=cfg(s,kind);names={x['name'] for x in conf['views'][0]['cards']}
          c=await b.new_context(viewport={'width':w,'height':1500});pg=await c.new_page()
          await pg.goto('http://localhost:8765/blank.html');await pg.evaluate('c=>{localStorage.cfg=JSON.stringify(c)}',conf)
          u='http://localhost:8765/ha.html?js='+js
          async def load():
            await pg.goto(u);await pg.wait_for_function('window.ready');await pg.wait_for_timeout(400);return await pg.evaluate('pos()')
          before=await load();st['runs']+=1
          st['not_shown']+=set(before)!=names;st['overlap']+=overlap(before)
          await pg.evaluate('el.hass={...el.hass}');await pg.evaluate('setEdit(false)');await pg.wait_for_timeout(150)
          st['unstable']+=(await pg.evaluate('pos()'))!=before
          st['saved_on_view']+=(await pg.evaluate('saves'))>0 or (await pg.evaluate('cfg()'))!=conf
          await pg.evaluate('setEdit(true)');await pg.wait_for_timeout(400)
          k=await pg.evaluate(KEYS);st['keys_not_stored']+=None in k or len(set(k))!=len(k) or (await pg.evaluate('saves'))!=1
          q=await pg.evaluate('pos()');st['moved_by_edit']+=q!=before
          await pg.evaluate('save()');await pg.wait_for_timeout(200);await pg.evaluate('setEdit(false)')
          st['reload_changed']+=(await load())!=q
          st['errs']|=set(await pg.evaluate('errs'))
          await pg.evaluate('c=>{localStorage.cfg=JSON.stringify(c)}',conf);await load();await pg.evaluate(REFUSE)
          for e in ['true','false','true']:
            await pg.evaluate(f'setEdit({e})');await pg.wait_for_timeout(200);st['refused_not_shown']+=set(await pg.evaluate('pos()'))!=names
          st['refused_loop']+=(await pg.evaluate('tries'))>1
          st['errs']|=set(await pg.evaluate('errs'));await c.close()
    await b.close()
  print(js,st)
asyncio.run(main(sys.argv[1],int(sys.argv[2])))
