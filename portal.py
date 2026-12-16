import base64, ipaddress, json, os, re, subprocess, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

JENKINS = "http://localhost:8080"
JOB = "hybrid-deploy"
CREDS = os.environ["JENKINS_USER"] + ":" + os.environ["JENKINS_TOKEN"]
AUTH = "Basic " + base64.b64encode(CREDS.encode()).decode()
TARGETS = {"private", "public-ec2", "public-lambda"}
UFW = "/usr/sbin/ufw"
PROTECTED = {"SSH", "Jenkins", "Portal", "App", "Kubernetes pods", "Kubernetes services"}
NO_DENY_PORTS = {22, 9000}

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Hybrid Cloud Portal</title>
<style>
body{font-family:sans-serif;max-width:860px;margin:30px auto;padding:0 16px}
fieldset{margin:14px 0;padding:12px}
button{padding:10px 22px;font-size:16px}
button.small{padding:3px 10px;font-size:13px}
#status{font-weight:bold;margin:12px 0}
#log{background:#111;color:#ddd;padding:10px;height:300px;overflow:auto;white-space:pre-wrap;font-size:12px}
table{border-collapse:collapse;width:100%;font-size:14px}
td,th{border:1px solid #ccc;padding:5px 8px;text-align:left}
th{background:#eee}
</style></head><body>
<h2>Hybrid Cloud Deployment Portal</h2>
<fieldset><legend>1. CI/CD pipeline</legend>
<select><option>Jenkins</option></select></fieldset>
<fieldset><legend>2. Deployment type</legend>
<label><input type="radio" name="kind" value="private" checked> Private cloud (Kubernetes on my VM)</label><br>
<label><input type="radio" name="kind" value="public"> Public cloud (AWS)</label>
<div id="pub" style="display:none;margin-top:10px">
<label><input type="radio" name="svc" value="ec2" checked> EC2 server</label>
<label><input type="radio" name="svc" value="lambda"> Lambda function</label><br>
EC2 public IP (EC2 only): <input id="ip" value="3.108.249.170">
</div></fieldset>
<button onclick="deploy()">Deploy</button>
<div id="status">No deployment started yet.</div>
<div id="log">Logs will appear here.</div>
<fieldset><legend>3. Firewall rules (private VM)</legend>
<table><thead><tr><th>#</th><th>To</th><th>Action</th><th>From</th><th>Note</th><th></th></tr></thead>
<tbody id="fwbody"></tbody></table>
<p>Add rule:
<select id="fwaction"><option>allow</option><option>deny</option></select>
port <input id="fwport" size="6">
<select id="fwproto"><option>tcp</option><option>udp</option></select>
from <input id="fwsource" size="16" value="any">
note <input id="fwcomment" size="14">
<button class="small" onclick="addRule()">Add</button></p>
<div id="fwmsg"></div>
</fieldset>
<script>
document.querySelectorAll('input[name=kind]').forEach(function(r){
  r.onchange = function(){
    document.getElementById("pub").style.display = (val("kind")==="public") ? "block" : "none";
  };
});
function val(n){ return document.querySelector('input[name='+n+']:checked').value; }
function deploy(){
  var target = "private";
  if (val("kind")==="public") target = (val("svc")==="ec2") ? "public-ec2" : "public-lambda";
  fetch("/deploy", {method:"POST", body: JSON.stringify({target:target, ec2_host:document.getElementById("ip").value})})
    .then(function(r){return r.json();})
    .then(function(d){ document.getElementById("status").textContent = d.ok ? "Deployment requested: "+target : "Error: "+d.error; });
}
function poll(){
  fetch("/status").then(function(r){return r.json();}).then(function(d){
    if (d.error) return;
    var s = d.building ? "RUNNING" : (d.result || "UNKNOWN");
    document.getElementById("status").textContent = "Latest build #"+d.number+": "+s;
  });
  fetch("/log").then(function(r){return r.text();}).then(function(t){
    var box = document.getElementById("log");
    var atEnd = box.scrollTop + box.clientHeight >= box.scrollHeight - 20;
    box.textContent = t;
    if (atEnd) box.scrollTop = box.scrollHeight;
  });
}
function loadFw(){
  fetch("/fw").then(function(r){return r.json();}).then(function(d){
    var tb = document.getElementById("fwbody");
    tb.textContent = "";
    if (d.error){ document.getElementById("fwmsg").textContent = "Error: " + d.error; return; }
    d.rules.forEach(function(r){
      var tr = document.createElement("tr");
      [r.num, r.to, r.action, r.from, r.comment].forEach(function(v){
        var td = document.createElement("td"); td.textContent = v; tr.appendChild(td);
      });
      var td = document.createElement("td");
      if (r.protected){ td.textContent = "protected"; }
      else {
        var b = document.createElement("button"); b.textContent = "Delete"; b.className = "small";
        b.onclick = function(){ fwPost("/fw/delete", {num:r.num, to:r.to, from:r.from}); };
        td.appendChild(b);
      }
      tr.appendChild(td);
      tb.appendChild(tr);
    });
  });
}
function fwPost(path, body){
  fetch(path, {method:"POST", body: JSON.stringify(body)}).then(function(r){return r.json();}).then(function(d){
    document.getElementById("fwmsg").textContent = d.ok ? "Done" : "Error: " + d.error;
    loadFw();
  });
}
function addRule(){
  fwPost("/fw/add", {
    action: document.getElementById("fwaction").value,
    port: document.getElementById("fwport").value,
    proto: document.getElementById("fwproto").value,
    source: document.getElementById("fwsource").value,
    comment: document.getElementById("fwcomment").value
  });
}
setInterval(poll, 4000); poll();
setInterval(loadFw, 10000); loadFw();
</script></body></html>"""

def jenkins(path, method="GET"):
    data = b"" if method == "POST" else None
    req = urllib.request.Request(JENKINS + path, data=data, method=method, headers={"Authorization": AUTH})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()

def ufw(*args):
    r = subprocess.run(["sudo", "-n", UFW] + list(args), capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise ValueError((r.stderr or r.stdout).strip() or "ufw failed")
    return r.stdout

LINE = re.compile(r"^\[\s*(\d+)\]\s+(.+?)\s{2,}(ALLOW|DENY|REJECT|LIMIT)(?: IN| OUT| FWD)?\s+(.+?)(?:\s+#\s*(.*))?$")

def fw_rules():
    rules = []
    for line in ufw("status", "numbered").splitlines():
        m = LINE.match(line.strip())
        if m:
            num, to, action, frm, comment = m.groups()
            comment = (comment or "").strip()
            rules.append({"num": int(num), "to": to.strip(), "action": action,
                          "from": frm.strip(), "comment": comment,
                          "protected": comment in PROTECTED})
    return rules

def fw_add(d):
    action = d.get("action")
    if action not in ("allow", "deny"):
        raise ValueError("action must be allow or deny")
    port = int(d.get("port"))
    if not 1 <= port <= 65535:
        raise ValueError("port must be 1-65535")
    proto = d.get("proto", "tcp")
    if proto not in ("tcp", "udp"):
        raise ValueError("protocol must be tcp or udp")
    source = (d.get("source") or "any").strip()
    if source != "any":
        source = str(ipaddress.ip_network(source, strict=False))
    comment = (d.get("comment") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9 _-]{0,30}", comment):
        raise ValueError("note: letters, numbers, space, - and _ only (max 30)")
    if comment in PROTECTED:
        raise ValueError("that note is reserved")
    if action == "deny" and port in NO_DENY_PORTS:
        raise ValueError("denying port " + str(port) + " is blocked to avoid locking you out")
    args = []
    if action == "deny":
        args += ["insert", "1"]
    args += [action, "from", source, "to", "any", "port", str(port), "proto", proto]
    if comment:
        args += ["comment", comment]
    ufw(*args)

def fw_delete(d):
    num = int(d.get("num"))
    for r in fw_rules():
        if r["num"] == num:
            if r["protected"]:
                raise ValueError("protected rule")
            if r["to"] != d.get("to") or r["from"] != d.get("from"):
                raise ValueError("rules changed, refresh and try again")
            ufw("--force", "delete", str(num))
            return
    raise ValueError("rule not found")

class Portal(BaseHTTPRequestHandler):
    def reply(self, code, body, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else body.encode())

    def do_GET(self):
        try:
            if self.path == "/status":
                self.reply(200, jenkins("/job/" + JOB + "/lastBuild/api/json?tree=number,building,result"))
            elif self.path == "/log":
                text = jenkins("/job/" + JOB + "/lastBuild/consoleText").decode("utf-8", "replace")
                lines = [l for l in text.splitlines() if not re.fullmatch(r"[0-9a-f]{12}: Waiting", l)]
                self.reply(200, "\n".join(lines)[-8000:], "text/plain")
            elif self.path == "/fw":
                self.reply(200, json.dumps({"rules": fw_rules()}))
            else:
                self.reply(200, PAGE, "text/html")
        except Exception as e:
            if self.path == "/log":
                self.reply(200, "No log yet: " + str(e), "text/plain")
            else:
                self.reply(200, json.dumps({"error": str(e)}))

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(size) or b"{}")
            if self.path == "/fw/add":
                fw_add(body)
            elif self.path == "/fw/delete":
                fw_delete(body)
            else:
                target = body.get("target")
                host = body.get("ec2_host", "").strip()
                if target not in TARGETS:
                    raise ValueError("invalid target")
                if host and not re.fullmatch(r"[0-9.]{7,15}", host):
                    raise ValueError("invalid IP")
                q = urllib.parse.urlencode({"TARGET": target, "EC2_HOST": host})
                jenkins("/job/" + JOB + "/buildWithParameters?" + q, "POST")
            self.reply(200, json.dumps({"ok": True}))
        except Exception as e:
            self.reply(200, json.dumps({"ok": False, "error": str(e)}))

HTTPServer(("0.0.0.0", 9000), Portal).serve_forever()
