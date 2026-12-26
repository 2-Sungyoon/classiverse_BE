export const esc = s => String(s ?? '').replace(/[&<>"']/g, c=>'&#'+c.charCodeAt(0)+';')
export function download(name,data){
  const url=URL.createObjectURL(new Blob([data], {type:'application/x-ndjson;charset=utf-8'}))
  const a=document.createElement('a')
  a.href=url
  a.download=name
  a.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}

