let flight=null,again=false,lastState=''
function sync(){
 again=true
 if(!flight)flight=Promise.resolve().then(async()=>{
  let result
  try{while(again){again=false;result=await update()}return result}
  finally{flight=null}
 })
 return flight
}
async function update(){
 let {uid,key,skip='',browser='brave',profile='',aliases=''}=await chrome.storage.local.get(['uid','key','skip','browser','profile','aliases'])
 if(!uid){uid=crypto.randomUUID();await chrome.storage.local.set({uid})}
 let account='',focused=false
 const blocked=skip.split(/\s+/).filter(Boolean)
 const excluded=d=>blocked.some(x=>d===x||d.endsWith('.'+x))
 let state='Disconnected',domain='',meeting=''
 if(key){
  try{
   const win=await chrome.windows.getLastFocused()
   const tab=win.focused?(await chrome.tabs.query({windowId:win.id,active:true}))[0]:null
   focused=!!(win.focused&&tab&&!tab.incognito)
   if(win.focused&&tab&&!tab.incognito&&/^https?:/.test(tab.url||'')){
    const d=new URL(tab.url).hostname
    if(!excluded(d)){
     domain=d
     const slot=/(^|\.)google\.com$/.test(d)&&new URL(tab.url).pathname.match(/\/u\/(\d{1,3})(?:\/|$)/)
     if(slot)account=aliases.split(',')[Number(slot[1])]?.trim().slice(0,32)||'Google #'+slot[1]
    }
   }
   const {calls={}}=await chrome.storage.session.get('calls')
   if(!excluded('meet.google.com'))meeting=Object.values(calls).find(x=>Date.now()-x.time<75000)?.title||''
   const res=await fetch('http://127.0.0.1:47632/event',{method:'POST',headers:{'X-Alok':key,'Content-Type':'application/json'},body:JSON.stringify({uid,browser,profile,account,focused,domain,meeting}),signal:AbortSignal.timeout(2500),redirect:'error'})
   state=res.ok?((await res.text())==='on'?'Tracking':'Paused'):'Check pairing code'
  }catch{state='Desktop offline'}
 }
 if(lastState===state)return state
 await chrome.storage.local.set({state})
 await chrome.action.setBadgeText({text:state==='Tracking'?'ON':state==='Paused'?'II':'—'})
 await chrome.action.setBadgeBackgroundColor({color:state==='Tracking'?'#086a5c':'#64748b'})
 lastState=state
 return state
}
async function meet(id,title){
 const {calls={}}=await chrome.storage.session.get('calls')
 if(title)calls[id]={title:title.slice(0,100),time:Date.now()}
 else if(calls[id])delete calls[id]
 else return sync()
 await chrome.storage.session.set({calls});return sync()
}
chrome.runtime.onMessage.addListener((msg,s,reply)=>{
 if(s.tab&&s.url?.startsWith('https://meet.google.com/')&&typeof msg.title==='string')meet(s.tab.id,msg.title)
 else if(msg.sync){sync().then(reply);return true}
})
chrome.tabs.onRemoved.addListener(id=>meet(id,''))
chrome.tabs.onActivated.addListener(sync)
chrome.tabs.onUpdated.addListener((id,info,tab)=>{if(info.url)meet(id,'');else if(tab.active&&info.status==='complete')sync()})
chrome.windows.onFocusChanged.addListener(sync)
chrome.alarms.onAlarm.addListener(sync)
chrome.alarms.create('heartbeat',{periodInMinutes:0.5})
sync()
