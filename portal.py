import base64, ipaddress, json, os, re, subprocess, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer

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
:root{--bg:#eef2f7;--card:#ffffff;--ink:#1e293b;--muted:#64748b;--line:#e2e8f0;--brand:#4f46e5;--teal:#0d9488;--ok:#15803d;--bad:#b91c1c;--warn:#b45309}
*{box-sizing:border-box}
body{font-family:Segoe UI,Roboto,Arial,sans-serif;background:var(--bg);color:var(--ink);margin:0;padding:0 0 50px}
.top{background:linear-gradient(120deg,#312e81 0%,#4f46e5 45%,#0d9488 100%);color:#fff;padding:30px 20px 34px;box-shadow:0 4px 14px rgba(49,46,129,.35)}
.top .in{max-width:960px;margin:0 auto}
.top h1{margin:0;font-size:28px;letter-spacing:.3px}
.top p{margin:8px 0 0;opacity:.9;font-size:14px}
.wrap{max-width:960px;margin:0 auto;padding:0 16px}
.links{margin:18px 0 4px}
.links a{display:inline-block;margin:0 8px 8px 0;padding:7px 16px;border-radius:999px;background:#fff;border:1px solid var(--line);color:var(--brand);text-decoration:none;font-size:14px;font-weight:600;box-shadow:0 1px 2px rgba(15,23,42,.06)}
.links a:hover{background:var(--brand);color:#fff}
fieldset{background:var(--card);border:1px solid var(--line);border-top:5px solid var(--brand);border-radius:14px;margin:18px 0;padding:16px 20px 18px;box-shadow:0 2px 8px rgba(15,23,42,.07)}
fieldset:nth-of-type(1){border-top-color:#6366f1}
fieldset:nth-of-type(2){border-top-color:#0d9488}
fieldset:nth-of-type(3){border-top-color:#f59e0b}
fieldset:nth-of-type(4){border-top-color:#ef4444}
fieldset:nth-of-type(5){border-top-color:#8b5cf6}
fieldset:nth-of-type(6){border-top-color:#0ea5e9}
legend{font-weight:700;padding:0 10px;color:var(--ink);font-size:15px}
label{display:inline-block;margin:4px 14px 4px 0}
input,select{padding:7px 9px;border:1px solid #cbd5e1;border-radius:8px;font-size:14px;background:#fff;color:var(--ink)}
input:focus,select:focus{outline:2px solid #c7d2fe;border-color:var(--brand)}
button{padding:8px 18px;font-size:15px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;cursor:pointer;color:var(--ink)}
button:hover{background:#eef2ff;border-color:var(--brand)}
button.primary{background:linear-gradient(120deg,#4f46e5,#0d9488);color:#fff;border:0;padding:13px 34px;font-size:17px;font-weight:700;box-shadow:0 4px 12px rgba(79,70,229,.35)}
button.primary:hover{filter:brightness(1.1)}
button.small{padding:3px 11px;font-size:13px}
a.dl{display:inline-block;padding:4px 12px;border-radius:8px;background:#ecfeff;color:#0e7490;border:1px solid #a5f3fc;text-decoration:none;font-size:13px;font-weight:600}
a.dl:hover{background:#0e7490;color:#fff}
#status{display:inline-block;margin:14px 0;padding:9px 16px;border-radius:10px;background:#e2e8f0;font-weight:700}
#status.SUCCESS{background:#dcfce7;color:var(--ok)}
#status.FAILURE{background:#fee2e2;color:var(--bad)}
#status.RUNNING{background:#fef3c7;color:var(--warn)}
#log{background:#0b1220;color:#a7f3d0;padding:14px;height:300px;overflow:auto;white-space:pre-wrap;font-family:Consolas,monospace;font-size:12px;border-radius:12px;border:1px solid #1e293b}
table{border-collapse:collapse;width:100%;font-size:14px;margin:6px 0}
th{background:#f1f5f9;text-align:left;padding:9px 10px;border-bottom:2px solid var(--line);color:#334155}
td{padding:8px 10px;border-bottom:1px solid var(--line)}
tr:hover td{background:#f8fafc}
.badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;font-weight:700}
.r-SUCCESS{background:#dcfce7;color:#166534}
.r-FAILURE{background:#fee2e2;color:#991b1b}
.r-RUNNING{background:#fef3c7;color:#92400e}
.r-ABORTED,.r-UNKNOWN,.r-UNSTABLE{background:#e5e7eb;color:#374151}
.t-private{background:#e0e7ff;color:#3730a3}
.t-public-ec2{background:#ffedd5;color:#9a3412}
.t-public-lambda{background:#f3e8ff;color:#6b21a8}
pre{background:#0b1220;color:#e2e8f0;padding:14px;border-radius:12px;overflow:auto;font-size:13px}
#fwmsg,#awsmsg{color:var(--muted);font-size:13px;margin-top:6px}
.hint{color:var(--muted);font-size:13px;margin:4px 0 8px}
</style>
</head><body>
<div class="top"><div class="in">
<h1>Hybrid Cloud Deployment Portal</h1>
<p>One pipeline, three targets: private Kubernetes, AWS EC2 and AWS Lambda</p>
</div></div>
<div class="wrap">
<div class="links"><a id="lnkApp" target="_blank">Open private app</a><a id="lnkJk" target="_blank">Open Jenkins</a><a id="lnkEc2" target="_blank">Open EC2 app</a></div>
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
<button class="primary" onclick="deploy()">Deploy</button>
<div id="status">No deployment started yet.</div>
<div id="log">Logs will appear here.</div>
<p><a class="dl" href="/download?n=latest">Download latest log</a></p>
<fieldset><legend>Build history and log downloads</legend>
<p class="hint">Last 15 builds. Download the full log of any build, successful or failed.
Show: <select id="bfilter" onchange="renderBuilds()">
<option value="all">All builds</option><option value="SUCCESS">Successful only</option><option value="FAILURE">Failed only</option>
</select></p>
<table><thead><tr><th>Build</th><th>Result</th><th>Target</th><th>Started</th><th>Duration</th><th>Log</th></tr></thead>
<tbody id="bbody"></tbody></table>
</fieldset>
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
<fieldset><legend>4. AWS security group (public EC2)</legend>
<p>AWS only has allow rules. To block traffic, delete its rule.</p>
<table><thead><tr><th>Protocol</th><th>Port</th><th>Source</th><th>Note</th><th></th></tr></thead>
<tbody id="awsbody"></tbody></table>
<p>Add allow rule: port <input id="awsport" size="6">
<select id="awsproto"><option>tcp</option><option>udp</option></select>
from <input id="awssource" size="18" value="0.0.0.0/0">
note <input id="awscomment" size="14">
<button class="small" onclick="addAws()">Add</button></p>
<div id="awsmsg"></div>
</fieldset>
<fieldset><legend>5. Hypervisor</legend>
<table><thead><tr><th>Where</th><th>Hypervisor in use</th></tr></thead>
<tbody id="hvbody"></tbody></table>
<p>Hypervisor for a new private VM:
<select id="hvsel" onchange="showHv()">
<option value="virtualbox">Oracle VirtualBox</option>
<option value="vmware_desktop">VMware Workstation</option>
<option value="hyperv">Microsoft Hyper-V</option>
<option value="libvirt">KVM (libvirt, Linux)</option>
</select></p>
<pre id="hvguide"></pre>
</fieldset>
<script>
document.querySelectorAll('input[name=kind]').forEach(function(r){
  r.onchange = function(){
    document.getElementById("pub").style.display = (val("kind")==="public") ? "block" : "none";
  };
});
document.getElementById("lnkApp").href = "http://" + location.hostname + ":30080";
document.getElementById("lnkJk").href = "http://" + location.hostname + ":8080";
function setEc2Link(){ document.getElementById("lnkEc2").href = "http://" + document.getElementById("ip").value; }
document.getElementById("ip").onchange = setEc2Link; setEc2Link();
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
    var st = document.getElementById("status"); st.textContent = "Latest build #"+d.number+": "+s; st.className = s;
  });
  fetch("/log").then(function(r){return r.text();}).then(function(t){
    var box = document.getElementById("log");
    var atEnd = box.scrollTop + box.clientHeight >= box.scrollHeight - 20;
    box.textContent = t;
    if (atEnd) box.scrollTop = box.scrollHeight;
  });
}
var allBuilds = [];
function loadBuilds(){
  fetch("/builds").then(function(r){return r.json();}).then(function(d){
    if (d.error){ document.getElementById("bbody").textContent = "Error: " + d.error; return; }
    allBuilds = d.builds;
    renderBuilds();
  });
}
function mkBadge(text, cls){
  var s = document.createElement("span");
  s.className = "badge " + cls;
  s.textContent = text;
  return s;
}
function renderBuilds(){
  var f = document.getElementById("bfilter").value;
  var tb = document.getElementById("bbody");
  tb.textContent = "";
  allBuilds.filter(function(b){ return f === "all" || b.result === f; }).forEach(function(b){
    var tr = document.createElement("tr");
    function cell(node){ var td = document.createElement("td"); td.appendChild(node); tr.appendChild(td); }
    cell(document.createTextNode("#" + b.number));
    cell(mkBadge(b.result, "r-" + b.result));
    cell(b.target ? mkBadge(b.target, "t-" + b.target) : document.createTextNode("-"));
    cell(document.createTextNode(new Date(b.timestamp).toLocaleString()));
    cell(document.createTextNode(b.building ? "running" : b.seconds + " s"));
    var a = document.createElement("a");
    a.className = "dl"; a.textContent = "Download log";
    a.href = "/download?n=" + b.number;
    a.setAttribute("download", "");
    cell(a);
    tb.appendChild(tr);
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
function loadAws(){
  fetch("/aws").then(function(r){return r.json();}).then(function(d){
    var tb = document.getElementById("awsbody");
    tb.textContent = "";
    if (d.error){ document.getElementById("awsmsg").textContent = "Error: " + d.error; return; }
    d.rules.forEach(function(r){
      var tr = document.createElement("tr");
      [r.proto, r.port, r.source, r.comment].forEach(function(v){
        var td = document.createElement("td"); td.textContent = v; tr.appendChild(td);
      });
      var td = document.createElement("td");
      var b = document.createElement("button"); b.textContent = "Delete"; b.className = "small";
      b.onclick = function(){ awsPost("/aws/delete", r); };
      td.appendChild(b); tr.appendChild(td); tb.appendChild(tr);
    });
  });
}
function awsPost(path, body){
  fetch(path, {method:"POST", body: JSON.stringify(body)}).then(function(r){return r.json();}).then(function(d){
    document.getElementById("awsmsg").textContent = d.ok ? "Done" : "Error: " + d.error;
    loadAws();
  });
}
function addAws(){
  awsPost("/aws/add", {
    port: document.getElementById("awsport").value,
    proto: document.getElementById("awsproto").value,
    source: document.getElementById("awssource").value,
    comment: document.getElementById("awscomment").value
  });
}
function loadHv(){
  fetch("/hv?host=" + encodeURIComponent(document.getElementById("ip").value)).then(function(r){return r.json();}).then(function(d){
    var tb = document.getElementById("hvbody");
    tb.textContent = "";
    if (d.error){ tb.textContent = "Error: " + d.error; return; }
    [["Private VM (Kubernetes)", d.private], ["Public EC2 server", d.public], ["Public Lambda", d.lambda]].forEach(function(row){
      var tr = document.createElement("tr");
      row.forEach(function(v){ var td = document.createElement("td"); td.textContent = v; tr.appendChild(td); });
      tb.appendChild(tr);
    });
  });
}
function showHv(){
  var nl = String.fromCharCode(10);
  var p = document.getElementById("hvsel").value;
  document.getElementById("hvguide").textContent = [
    "git clone https://github.com/omkargitcs/hybridapp.git",
    "cd hybridapp",
    "vagrant up --provider=" + p,
    "# Vagrant builds the VM and runs bootstrap.sh (Docker, Jenkins, Kubernetes)"
  ].join(nl);
}
showHv(); loadHv(); setInterval(loadHv, 30000);
setInterval(loadAws, 15000); loadAws();
setInterval(loadBuilds, 10000); loadBuilds();
setInterval(poll, 4000); poll();
setInterval(loadFw, 10000); loadFw();
</script></div></body></html>"""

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

SG_ID = "sg-0876f2fd0fe372bda"
AWS_REGION = "ap-south-1"

def ec2():
    import boto3
    return boto3.client("ec2", region_name=AWS_REGION)

def aws_rules():
    sg = ec2().describe_security_groups(GroupIds=[SG_ID])["SecurityGroups"][0]
    rows = []
    for perm in sg["IpPermissions"]:
        lo = perm.get("FromPort")
        hi = perm.get("ToPort")
        if lo is None:
            port = "all"
        elif lo == hi:
            port = str(lo)
        else:
            port = str(lo) + "-" + str(hi)
        for r in perm.get("IpRanges", []):
            rows.append({"proto": perm["IpProtocol"], "port": port, "lo": lo, "hi": hi,
                         "source": r["CidrIp"], "kind": "v4", "comment": r.get("Description", "")})
        for r in perm.get("Ipv6Ranges", []):
            rows.append({"proto": perm["IpProtocol"], "port": port, "lo": lo, "hi": hi,
                         "source": r["CidrIpv6"], "kind": "v6", "comment": r.get("Description", "")})
    return rows

def aws_perm(proto, lo, hi, source, kind, comment=None):
    perm = {"IpProtocol": proto}
    if lo is not None:
        perm["FromPort"] = lo
        perm["ToPort"] = hi
    entry = {"CidrIp": source} if kind == "v4" else {"CidrIpv6": source}
    if comment:
        entry["Description"] = comment
    perm["IpRanges" if kind == "v4" else "Ipv6Ranges"] = [entry]
    return perm

def aws_add(d):
    port = int(d.get("port"))
    if not 1 <= port <= 65535:
        raise ValueError("port must be 1-65535")
    proto = d.get("proto", "tcp")
    if proto not in ("tcp", "udp"):
        raise ValueError("protocol must be tcp or udp")
    net = ipaddress.ip_network((d.get("source") or "").strip(), strict=False)
    kind = "v4" if net.version == 4 else "v6"
    comment = (d.get("comment") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9 _-]{0,30}", comment):
        raise ValueError("note: letters, numbers, space, - and _ only (max 30)")
    ec2().authorize_security_group_ingress(
        GroupId=SG_ID, IpPermissions=[aws_perm(proto, port, port, str(net), kind, comment)])

def aws_delete(d):
    rules = aws_rules()
    match = [r for r in rules if r["proto"] == d.get("proto") and r["lo"] == d.get("lo")
             and r["hi"] == d.get("hi") and r["source"] == d.get("source") and r["kind"] == d.get("kind")]
    if not match:
        raise ValueError("rule not found, refresh and try again")
    r = match[0]
    if r["lo"] == 22 and len([x for x in rules if x["lo"] == 22]) == 1:
        raise ValueError("this is the only SSH rule; add another one first or Jenkins cannot reach EC2")
    ec2().revoke_security_group_ingress(
        GroupId=SG_ID, IpPermissions=[aws_perm(r["proto"], r["lo"], r["hi"], r["source"], r["kind"])])

HV_NAMES = {"oracle": "Oracle VirtualBox", "vmware": "VMware", "microsoft": "Microsoft Hyper-V",
            "kvm": "KVM", "qemu": "QEMU", "xen": "Xen", "amazon": "AWS Nitro (KVM-based)",
            "none": "No hypervisor (bare metal)"}

def hv_label(code):
    code = code.strip() or "unknown"
    return HV_NAMES.get(code, code) + " [" + code + "]"

def hv_info(host):
    r = subprocess.run(["systemd-detect-virt"], capture_output=True, text=True, timeout=10)
    info = {"private": hv_label(r.stdout),
            "lambda": "AWS Firecracker microVM (managed by AWS, not detectable from here)"}
    if host and re.fullmatch(r"[0-9.]{7,15}", host):
        try:
            key = os.path.expanduser("~/omkar-key.pem")
            r = subprocess.run(["ssh", "-i", key, "-o", "ConnectTimeout=8",
                                "-o", "StrictHostKeyChecking=accept-new",
                                "ubuntu@" + host, "systemd-detect-virt"],
                               capture_output=True, text=True, timeout=20)
            info["public"] = hv_label(r.stdout) if r.stdout.strip() else "unreachable (check the SSH rule and IP)"
        except Exception as e:
            info["public"] = "unreachable: " + str(e)
    else:
        info["public"] = "enter the EC2 IP in the deploy form above"
    return info

def builds_list():
    tree = "builds[number,result,building,timestamp,duration,actions[parameters[name,value]]]{0,15}"
    raw = jenkins("/job/" + JOB + "/api/json?tree=" + urllib.parse.quote(tree, safe=""))
    out = []
    for b in json.loads(raw).get("builds", []):
        target = ""
        for act in b.get("actions", []):
            for prm in (act.get("parameters") or []):
                if prm.get("name") == "TARGET":
                    target = prm.get("value", "")
        res = "RUNNING" if b.get("building") else (b.get("result") or "UNKNOWN")
        out.append({"number": b["number"], "result": res, "building": bool(b.get("building")),
                    "target": target, "timestamp": b.get("timestamp", 0),
                    "seconds": round((b.get("duration") or 0) / 1000)})
    return out

class Portal(BaseHTTPRequestHandler):
    def send_log(self, n):
        seg = "lastBuild" if n == "latest" else str(int(n))
        info = json.loads(jenkins("/job/" + JOB + "/" + seg + "/api/json?tree=result,building,number"))
        res = "RUNNING" if info.get("building") else (info.get("result") or "UNKNOWN")
        text = jenkins("/job/" + JOB + "/" + seg + "/consoleText").decode("utf-8", "replace")
        lines = [l for l in text.splitlines() if not re.fullmatch(r"[0-9a-f]{12}: Waiting", l)]
        body = ("\n".join(lines) + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Disposition", 'attachment; filename="hybrid-deploy-build-%d-%s.log"' % (info["number"], res))
        self.end_headers()
        self.wfile.write(body)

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
            elif self.path == "/aws":
                self.reply(200, json.dumps({"rules": aws_rules()}))
            elif self.path == "/builds":
                self.reply(200, json.dumps({"builds": builds_list()}))
            elif self.path.startswith("/download"):
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                self.send_log(q.get("n", ["latest"])[0])
            elif self.path.startswith("/hv"):
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                self.reply(200, json.dumps(hv_info(q.get("host", [""])[0])))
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
            elif self.path == "/aws/add":
                aws_add(body)
            elif self.path == "/aws/delete":
                aws_delete(body)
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

ThreadingHTTPServer(("0.0.0.0", 9000), Portal).serve_forever()
