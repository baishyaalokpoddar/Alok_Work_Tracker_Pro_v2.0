const vm=require('vm'),fs=require('fs'),assert=require('assert')
const run=(f,c)=>vm.runInNewContext(fs.readFileSync('Brave/'+f,'utf8'),c)
let messages=[],joined=false
const ctx={document:{title:'Meet - Partner call',querySelectorAll:()=>joined?[{getAttribute:()=>'Leave call',getClientRects:()=>[1]}]:[]},chrome:{runtime:{sendMessage:async x=>messages.push(x.title)}},setInterval:()=>{}}
run('meet.js',ctx);joined=true;ctx.check();joined=false;ctx.check()
assert.deepEqual(messages,['','Partner call',''])
let requests=0;let settings={key:'abc',uid:'a',profile:'Sales',browser:'chrome',aliases:'Office, Personal'},body,tab={active:true,url:'https://mail.google.com/mail/u/0/?private=1'}
const event={addListener(){}},storage={get:async()=>settings,set:async x=>Object.assign(settings,x)}
let c={chrome:{storage:{session:storage,local:storage},action:{setBadgeText(){},setBadgeBackgroundColor(){}},tabs:{query:async()=>[tab],onActivated:event,onUpdated:event,onRemoved:event},alarms:{create(){},onAlarm:event},runtime:{onMessage:event},windows:{getLastFocused:async()=>({focused:true,tabs:[tab]}),onFocusChanged:event}},URL,AbortSignal,fetch:async(u,p)=>{requests++;body=JSON.parse(p.body);return {ok:true,text:async()=>'on'}}}
run('worker.js',c)
;(async()=>{await c.sync();assert.equal(body.domain,'mail.google.com');assert.equal(body.account,'Office');assert.equal(body.profile,'Sales');assert.equal(body.browser,'chrome');tab.url='https://mail.google.com/mail/u/1/';await c.sync();assert.equal(body.account,'Personal');settings.skip='google.com';await c.sync();assert.equal(body.domain,'');settings.skip='';tab.incognito=true;await c.sync();assert.equal(body.domain,'');requests=0;await Promise.all(Array.from({length:100},()=>c.sync()));assert.equal(requests,1);console.log('PASS 100 simultaneous updates coalesced');console.log('PASS simulated Meet, domain filtering and private window')})()
