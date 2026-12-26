const $=id=>document.getElementById(id)
chrome.storage.local.get(['key','skip','state','browser','profile','aliases']).then(x=>{
 $('browser').value=x.browser||'brave';$('profile').value=x.profile||'';$('aliases').value=x.aliases||''
 $('key').value=x.key||'';$('skip').value=x.skip||'';$('state').textContent=x.state||'Copy the pairing code from the Windows app.'
})
$('save').onclick=async()=>{
 const key=$('key').value.trim()
 if(key&&!/^[a-f0-9]{32}$/.test(key))return $('state').textContent='Paste the 32-character pairing code.'
 const profile=$('profile').value.trim()
 if(key&&!profile)return $('state').textContent='Give this profile a unique name.'
 await chrome.storage.local.set({key,profile,browser:$('browser').value,aliases:$('aliases').value,skip:$('skip').value.toLowerCase().trim()})
 $('state').textContent=await chrome.runtime.sendMessage({sync:true})
}
