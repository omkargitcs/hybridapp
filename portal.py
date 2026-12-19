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
            elif self.path == "/aws":
                self.reply(200, json.dumps({"rules": aws_rules()}))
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
