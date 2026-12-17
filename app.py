import os, subprocess, tempfile, urllib.parse, json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

POT = os.environ.get("POT_URL", "http://pot-provider.railway.internal:4416")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/":
            return self.send_json({"ok": True, "service": "nazzilha-engine"})


        if u.path == "/snap":
            q = urllib.parse.parse_qs(u.query); url = (q.get("url") or [""])[0]
            import urllib.request
            req = urllib.request.Request("https://snapsave.app/action.php?lang=en",
                data=urllib.parse.urlencode({"url": url}).encode(),
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36", "Referer": "https://snapsave.app/"})
            try:
                packed = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "ignore")
            except Exception as e:
                return self.send_json({"ok": False, "error": str(e)}, 502)
            js = """
const fs=require('fs'),vm=require('vm');let html='';
const stub=()=>{const o={style:{},length:0};return new Proxy(o,{get:(t,p)=>{if(p==='innerHTML')return html;if(p in t)return t[p];if(p===Symbol.toPrimitive)return()=>' ';return stub()},set:(t,p,v)=>{if(p==='innerHTML')html=v;else t[p]=v;return true},apply:()=>stub()})};
const document={write:s=>html+=s,querySelector:stub,querySelectorAll:()=>[stub()],getElementById:stub,location:{hostname:'snapsave.app'},body:stub()};
const window={location:{hostname:'snapsave.app',href:'https://snapsave.app/'},document};
try{vm.runInNewContext(fs.readFileSync(0,'utf8'),{document,console,window,$:stub,jQuery:stub,location:window.location,gtag:()=>{},dataLayer:[]})}catch(e){}
console.log(html);
"""
            r = subprocess.run(["node", "-e", js], input=packed, capture_output=True, text=True, timeout=60)
            import re
            hrefs = re.findall(r'href="(https?://[^"]+)"', r.stdout)
            links = [h.replace("&amp;", "&") for h in hrefs if "snapsave" not in h]
            if not links:
                return self.send_json({"ok": False, "error": "no links"}, 502)
            return self.send_json({"ok": True, "links": links[:6]})
        if u.path == "/meta":
            q = urllib.parse.parse_qs(u.query); url = (q.get("url") or [""])[0]
            r = subprocess.run(["yt-dlp", "--no-playlist", "--no-warnings", "-j", url], capture_output=True, text=True, timeout=120)
            try:
                d = json.loads(r.stdout.strip().splitlines()[-1])
                return self.send_json({"ok": True, "title": d.get("title") or "", "cover": d.get("thumbnail") or "", "duration": d.get("duration")})
            except Exception:
                return self.send_json({"ok": False, "error": (r.stderr or "")[-300:]}, 502)
        if u.path == "/thumb":
            q = urllib.parse.parse_qs(u.query); url = (q.get("url") or [""])[0]
            with tempfile.TemporaryDirectory() as td:
                out = os.path.join(td, "t.jpg")
                r = subprocess.run(["ffmpeg", "-y", "-ss", "1", "-i", url, "-frames:v", "1", "-vf", "scale=480:-1", out], capture_output=True, text=True, timeout=120)
                if r.returncode != 0 or not os.path.exists(out):
                    return self.send_json({"ok": False}, 502)
                body = open(out, "rb").read()
                self.send_response(200); self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path == "/info":
            q = urllib.parse.parse_qs(u.query); url = (q.get("url") or [""])[0]
            out = {}
            for client in ["tv", "web_safari", "android_vr", "mweb", "web"]:
                cmd = ["yt-dlp", "--no-playlist", "--no-warnings", "-F",
                       "--extractor-args", f"youtube:player_client={client}",
                       "--extractor-args", f"youtubepot-bgutilhttp:base_url={POT}", url]
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                out[client] = (r.stdout + r.stderr)[-1200:]
            return self.send_json(out)
        if u.path != "/dl":
            return self.send_json({"ok": False}, 404)
        q = urllib.parse.parse_qs(u.query)
        url = (q.get("url") or [""])[0]
        mode = (q.get("mode") or ["auto"])[0]
        if not url.startswith("http"):
            return self.send_json({"ok": False, "error": "bad url"}, 400)
        if mode == "audio":
            fmt, ext = "ba/b", "mp3"
            extra = ["-x", "--audio-format", "mp3"]
        else:
            h = {"1080":1080,"720":720,"480":480}.get(mode, 1080)
            fmt, ext = f"bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b", "mp4"
            extra = ["--merge-output-format", "mp4"]
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "v.%(ext)s")
            r = None; errors = []
            for client in ["android_vr", "android_vr", "android_vr", "tv", "web_safari", "mweb", "web"]:
                cmd = ["yt-dlp", "--no-playlist", "--no-warnings", "-f", fmt,
                       "--extractor-args", f"youtube:player_client={client}",
                       "--extractor-args", f"youtubepot-bgutilhttp:base_url={POT}",
                       "-o", out] + extra + [url]
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
                errors.append(client + ": " + (r.stderr or "")[-200:])
                if r.returncode == 0 and os.listdir(td):
                    break
                for f in os.listdir(td):
                    os.remove(os.path.join(td, f))
            files = [os.path.join(td, f) for f in os.listdir(td)]
            if r.returncode != 0 or not files:
                return self.send_json({"ok": False, "error": " | ".join(errors)[-1500:]}, 502)
            path = max(files, key=os.path.getsize)
            size = os.path.getsize(path)
            if size == 0:
                return self.send_json({"ok": False, "error": "empty"}, 502)
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg" if ext == "mp3" else "video/mp4")
            self.send_header("Content-Disposition", f'attachment; filename="nazzilha.{ext}"')
            self.send_header("Content-Length", str(size))
            self.end_headers()
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(262144)
                    if not chunk: break
                    self.wfile.write(chunk)
    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8000"))), H).serve_forever()
