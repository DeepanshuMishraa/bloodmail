// Real desktop, encrypted profiles and TLS mail servers, with disposable
// credentials. The OAuth fixture cannot reach either public provider.
import { test } from "node:test"
import assert from "node:assert/strict"
import { createServer } from "node:tls"
import { once } from "node:events"
import { readFileSync, mkdirSync } from "node:fs"
import { join } from "node:path"
import { execFileSync } from "node:child_process"
import { setTimeout as wait } from "node:timers/promises"
import { Desktop, buildFixture, temp, remove } from "./desktop.mjs"
import { Fixture, address } from "./provider.mjs"

class Mixed extends Fixture {
  seen(email,suffix){return super.seen(email,suffix)||this.msEvents && email==="maya@example.test" && suffix==="/events"}
  marks = []
  message(email,id,full){
    const row=super.message(email,id,full)
    const microsoft=email==="maya@example.test"
    const name=microsoft?"Noah Park":"Elena Rossi"
    row.payload.headers[0].value=name+" <hello@studio.test>"
    row.payload.headers[2].value=microsoft?"Revised calendar for April":"Your first week at Studio"
    return row
  }
  reply(call){
    if (call.kind>=12 && call.kind<=15) {
      const {client, access} = JSON.parse(call.token)
      assert.equal(client.provider, "microsoft")
      call.email = this.accounts.get(access)
      if (call.path.endsWith("/token"))call.path="/token"
      if (access) assert.equal(call.email, "maya@example.test")
      if(call.path.endsWith("/events"))this.msEvents=true
    }
    if(call.path.endsWith("/batchModify")){
      this.marks.push([call.email, JSON.parse(call.body)])
      return [204,""]
    }
    return super.reply(call)
  }
}

async function serve(t,credentials,kind,log){
  const sockets = new Set()
  const server=createServer(credentials,socket=>{
    sockets.add(socket)
    socket.on("close",()=>sockets.delete(socket))
    socket.on("error",()=>{})
    const reply=s=>socket.write(s+"\r\n")
    const ok=()=>reply("A OK completed")
    const imap=kind==="imap"
    reply(imap?"* OK Test IMAP":"220 example.test ESMTP")
    let pending="",data=false
    socket.on("data",chunk=>{
      pending+=chunk
      for(;;){
        const at=pending.indexOf("\r\n")
        if(at<0)break
        const line=pending.slice(0,at)
        pending=pending.slice(at+2)
        if (data){
          if (line==="."){data=false;log.push("ACCEPTED");reply("250 Queued")}
          else if(line.startsWith("To: ")||line.startsWith("From: "))log.push(line)
          continue
        }
        log.push(line.startsWith("A LOGIN ")?"login":line.split(" ").slice(0,imap?4:1).join(" "))
        if(!imap){
          if(line.startsWith("EHLO ")) reply("250 AUTH PLAIN")
          else if(line.startsWith("AUTH PLAIN ")) reply("235 Authenticated")
          else if(line.startsWith("MAIL FROM:")||line.startsWith("RCPT TO:"))reply("250 OK")
          else if(line==="DATA"){reply("354 Go ahead");data=true}
          else if(line==="QUIT")reply("221 Goodbye")
          else reply("500 unexpected")
          continue
        }
        if(line.startsWith("A LOGIN ")) {
          if(line!=='A LOGIN "jules@example.test" "opaque-secret"') {reply("A NO invalid credentials");continue}
        }else if(line==="A CAPABILITY")reply("* CAPABILITY IMAP4rev1 IDLE UIDPLUS")
        else if(line==="A IDLE"){reply("+ idling");continue}
        else if(line.startsWith("A LIST "))reply('* LIST (\\HasNoChildren) "/" "INBOX"')
        else if(line.startsWith("A EXAMINE ")||line.startsWith("A SELECT ")){
          reply("* 1 EXISTS")
          reply("* OK [UIDVALIDITY 42] stable")
          reply("* OK [UIDNEXT 81] next")
        }else if(line.startsWith("A FETCH "))reply("* 1 FETCH (UID 80 FLAGS ())")
        else if(line.startsWith("A UID FETCH ")){
          const msg="From: Ava Kim <ava@example.org>\r\nTo: jules@example.test\r\nSubject: New typography for the launch\r\nMessage-ID: <eighty@example.org>\r\nDate: "+new Date().toUTCString()+"\r\nContent-Type: text/plain\r\n\r\nHere are the updated sketches."
          reply("* 1 FETCH (UID 80 FLAGS () BODY[] {"+msg.length+"}")
          reply(msg+")")
        }else if(line.startsWith("A STATUS "))reply('* STATUS "INBOX" (UNSEEN 1)')
        else if(!line.startsWith("A UID STORE ")&&!line.startsWith("A ENABLE ")) {reply("A BAD invalid command");continue}
        ok()
      }
    })
  })
  server.listen(0,"127.0.0.1")
  await once(server,"listening")
  t.after(()=>{for(const socket of sockets)socket.destroy();server.close()})
  return "127.0.0.1:"+server.address().port
}

test("mixed accounts · IMAP and SMTP, OAuth, combined inbox, explicit bulk approval and restart",async t=>{
  const work=temp()
  t.after(()=>remove(work))
  const cert=join(work,"test.crt"),key=join(work,"test.key")
  execFileSync("openssl",["req","-newkey","rsa:2048","-nodes","-x509","-days","1","-subj","/CN=localhost","-addext","subjectAltName=IP:127.0.0.1","-keyout",key,"-out",cert],{stdio:"ignore"})
  const creds={key:readFileSync(key),cert:readFileSync(cert)}
  const log=[]
  const incoming=await serve(t,creds,"imap",log)
  const outgoing=await serve(t,creds,"smtp",log)
  const provider=new Mixed()
  const exe=buildFixture(work,{microsoft:true})
  const ui=new Desktop({exe,provider,env:{SSL_CERT_FILE:cert}})
  t.after(()=>ui.close())
  const shots=process.env.BM_CAPTURE_DIR
  async function capture(name){
    if(!shots)return
    mkdirSync(shots,{recursive:true})
    await ui.xdo(...ui.point(600,32));await wait(300)
    execFileSync("import",["-display",ui.env.DISPLAY,"-window",ui.wid,join(shots,name+".png")],{env:ui.env})
  }
  async function add(y){
    await ui.click(27,25);await wait(250)
    await ui.click(250,73);await wait(250)
    await capture("choose")
    await ui.click(570,y);await wait(260)
  }
  async function type(s){await ui.xdo("type","--delay","2",s)}
  await ui.launch("--dark")
  await ui.click(570,395);await ui.authorize(address)
  await add(381)
  await capture("microsoft")
  await type("00000000-0000-4000-8000-000000000001")
  await ui.key("Return")
  await ui.authorize("maya@example.test",true).catch(async e=>{await capture("failed-ms");throw e})
  await add(446)
  await capture("custom")
  await type("jules@example.test")
  await ui.key("Tab");await type("opaque-secret")
  await ui.key("Tab");await type(incoming)
  await ui.key("Tab");await type(outgoing)
  await ui.key("Return")
  await wait(1400)
  await capture("custom-connected")
  await ui.until(()=>log.some(v=>v.startsWith("A UID FETCH")),"IMAP literal batch")
  assert(log.includes("AUTH"))
  await ui.until(()=>log.includes("A IDLE"),"custom inbox IDLE")
  await ui.click(27,25);await wait(250)
  await capture("accounts")
  await ui.key("Escape")
  await ui.click(78,116);await wait(450)
  await capture("all-inboxes")
  await ui.click(961,82);await wait(420)
  await capture("mark-read")
  await ui.key("Escape")
  assert.equal(provider.marks.length,0)
  assert(!log.some(l=>l.startsWith("A UID STORE")))
  await ui.click(961,82);await wait(360)
  await ui.click(704,430)
  await ui.until(()=>provider.marks.length===2&&log.some(l=>l.startsWith("A UID STORE")),"three confirmed writes")
  assert.deepEqual(provider.marks.map(m=>m[0]).sort(),[address,"maya@example.test"].sort())
  for(const [,body] of provider.marks){
    assert.deepEqual(body.removeLabelIds,["UNREAD"])
    assert.deepEqual(body.ids,["a123"])
  }
  await wait(650)
  await capture("read-complete")
  await ui.click(961,82)
  await wait(400)
  await capture("empty-confirm")
  await ui.key("Escape")
  await ui.click(476,141)
  await wait(650)
  await capture("read-cross-account")
  await ui.quit()
  log.length=0
  await ui.launch("--light")
  await ui.until(()=>log.some(v=>v.startsWith("A EXAMINE")),"saved server credentials")
  await ui.key("ctrl+1")
  await wait(400)
  await ui.key("ctrl+3")
  await wait(900)
  await capture("reconnect")
  await ui.key("ctrl+n")
  await wait(320)
  await type("test-recipient@example.test")
  await ui.key("Tab")
  await type("Private test")
  await ui.key("Tab")
  await type("Local submission")
  await ui.key("ctrl+Return")
  await wait(520)
  await capture("sent")
  await ui.until(()=>log.includes("ACCEPTED"),"SMTP DATA accepted on loopback",19000)
  assert(log.includes("From: jules@example.test"))
  assert(log.includes("To: test-recipient@example.test"))
  assert.equal(log.filter(v=>v==="ACCEPTED").length,1)
  await ui.quit()
})
