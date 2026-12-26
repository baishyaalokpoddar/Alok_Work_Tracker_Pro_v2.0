let prev
function check(){
 const joined=[...document.querySelectorAll('button[aria-label],[role="button"][aria-label]')].some(el=>/^(leave call|leave meeting|hang up)\b/i.test(el.getAttribute('aria-label'))&&el.getClientRects().length)
 const title=joined?(document.title.replace(/[a-z]{3}-[a-z]{4}-[a-z]{3}/ig,'').replace(/^Meet\s*[-–]?\s*/i,'').trim()||'Google Meet'):''
 if(title!==prev||joined){prev=title;chrome.runtime.sendMessage({title}).catch(()=>{})}
}
check();setInterval(check,5000)
